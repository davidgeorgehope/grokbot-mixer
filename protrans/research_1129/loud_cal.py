"""2026-11-29 research: do pros gain-stage tracks by integrated loudness (what our engine does: every track -16 LUFS
integrated) or by the loudness of the loud sections? For each pro blend with both sources on disk (quarantined mixes
excluded), compare the pro's relative deck gain (incoming p90 minus outgoing p90 NNLS level, corpus_v2 rise_tail.all)
with what each normalisation predicts. Lower residual spread = closer to what the pros do. Read-only."""
import json,glob,os,sys,numpy as np,soundfile as sf,subprocess
from multiprocessing import Pool
P='/workspace/mixes/protrans';os.chdir(P)
QUAR={'0yIOFIW4Eow','imZjEt78YXs','lDm7CmhTPzE','Lm2VlTogWvY'}
def src(y):
  for p in (f'corpus_v2/feat_lib/{y}.m4a',f'lib/{y}.m4a',f'../src2/st/{y}.wav'):
    if os.path.exists(p): return p
def load(p):
  if p.endswith('.wav'):
    y,sr=sf.read(p,dtype='float32',always_2d=True);return y,sr
  raw=subprocess.run(['ffmpeg','-v','error','-i',p,'-ac','2','-ar','44100','-f','f32le','-'],capture_output=True,check=True).stdout
  return np.frombuffer(raw,np.float32).reshape(-1,2).copy(),44100
def kw(y,sr):
  import pyloudnorm as pyln
  m=pyln.Meter(sr);x=y.copy()
  for f in m._filters.values(): x=f.apply_filter(x)
  return m,x
def measure(yt):
  try:
    import pyloudnorm as pyln
    y,sr=load(src(yt));m,x=kw(y,sr)
    integ=float(m.integrated_loudness(y))
    # short-term (3 s window, 1 s hop) loudness from the K-weighted signal
    W,H=3*sr,sr;st=[]
    for i in range(0,len(x)-W,H):
      z=np.mean(np.sum(x[i:i+W]**2,axis=0));st.append(-0.691+10*np.log10(z+1e-12))
    st=np.array(st);g=st[st>-40]
    # momentary 400 ms
    W2,H2=int(0.4*sr),int(0.1*sr);mo=np.array([-0.691+10*np.log10(np.mean(np.sum(x[i:i+W2]**2,axis=0))+1e-12) for i in range(0,len(x)-W2,H2)])
    return yt,dict(integ=integ,st_p50=float(np.percentile(g,50)),st_p75=float(np.percentile(g,75)),st_p90=float(np.percentile(g,90)),st_p95=float(np.percentile(g,95)),
                   st_max=float(g.max()),mo_p95=float(np.percentile(mo[mo>-40],95)),rms_p90=float(np.percentile(20*np.log10(np.sqrt(np.mean(y.reshape(-1,y.shape[1])[:len(y)//sr*sr].reshape(-1,sr,y.shape[1])**2,axis=(1,2)))+1e-9),90)),src=src(yt))
  except Exception as e: return yt,dict(error=str(e)[:200])
if __name__=='__main__':
  rows=[]
  for f in sorted(glob.glob('corpus_v2/features/*.json')):
    d=json.load(open(f))
    if d.get('error') or not d.get('rise_tail') or d.get('video_id') in QUAR: continue
    a,b=d['track_a']['yt'],d['track_b']['yt']
    if src(a) and src(b): rows.append(dict(id=d['id'],dj=d['dj'],mix=d['mix_id'],a=a,b=b,rt=d['rise_tail']['all'],
                                           za=d['cue'].get('locate_a',{}).get('z'),zb=d['cue'].get('locate_b',{}).get('z')))
  ids=sorted({r[k] for r in rows for k in 'ab'});print('blends',len(rows),'tracks',len(ids),flush=True)
  cache='research_1129/loud_tracks.json';L=json.load(open(cache)) if os.path.exists(cache) else {}
  todo=[y for y in ids if y not in L]
  with Pool(int(os.environ.get('W',5))) as p:
    for yt,v in p.imap_unordered(measure,todo):L[yt]=v
  json.dump(L,open(cache,'w'),indent=0)
  keys=['integ','st_p50','st_p75','st_p90','st_p95','st_max','mo_p95','rms_p90']
  ok=[r for r in rows if 'error' not in L[r['a']] and 'error' not in L[r['b']] and r['rt'].get('in_p90') is not None]
  dp=np.array([r['rt']['in_p90']-r['rt']['out_p90'] for r in ok]);djs=np.array([r['dj'] for r in ok])
  print('n',len(ok),'DJs',len(set(djs)));res={}
  def boot(v,grp,f,n=2000,seed=1129):
    rng=np.random.default_rng(seed);G=sorted(set(grp));idx={g:np.where(grp==g)[0] for g in G};out=[]
    for _ in range(n):
      s=np.concatenate([idx[g] for g in rng.choice(G,len(G))]);out.append(f(v[s]))
    return [round(float(np.percentile(out,2.5)),2),round(float(np.percentile(out,97.5)),2)]
  mad=lambda r:float(np.median(np.abs(r-np.median(r))))
  for k in ['none']+keys:
    pred=np.zeros(len(ok)) if k=='none' else np.array([L[r['a']][k]-L[r['b']][k] for r in ok])
    r=dp-pred
    slope=float(np.polyfit(pred,dp,1)[0]) if k!='none' else None
    res[k]=dict(sd=round(float(np.std(r)),2),mad=round(mad(r),2),mae_c=round(float(np.mean(np.abs(r-np.median(r)))),2),bias=round(float(np.median(r)),2),slope=None if slope is None else round(slope,2),
                sd_ci=boot(r,djs,np.std))
    print(k,res[k],flush=True)
  # paired: integrated vs each section measure, per-blend |residual - median| difference, DJ-grouped CI
  base=dp-np.array([L[r['a']]['integ']-L[r['b']]['integ'] for r in ok]);eb=np.abs(base-np.median(base))
  for k in keys[1:]:
    rr=dp-np.array([L[r['a']][k]-L[r['b']][k] for r in ok]);ek=np.abs(rr-np.median(rr))
    res[k]['paired_abs_err_minus_integ']=round(float(np.mean(ek-eb)),3);res[k]['paired_ci']=boot(ek-eb,djs,np.mean)
    print('paired',k,res[k]['paired_abs_err_minus_integ'],res[k]['paired_ci'])
  json.dump(dict(n=len(ok),djs=sorted(set(djs.tolist())),res=res,rows=[dict(id=r['id'],dj=r['dj'],dp=float(x)) for r,x in zip(ok,dp)]),open('research_1129/loud_cal.json','w'),indent=1)
