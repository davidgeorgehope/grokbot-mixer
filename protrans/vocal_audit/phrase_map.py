#!/usr/bin/env python3
"""Sub-bar Demucs vocal map (htdemucs two-stems) for pro blends (corpus_v2, the 50 with cached bar stems in /workspace/scratch/v1pro)
and Mix 12 blends. Output maps/<fid>_<side>.json = {yt,k0,k1,res,env_db}: vocal-stem energy (dB) per 1/RES bar on the st grid
(src2/st/<yt>.json downs), source bars k0..k1. Run: phrase_map.py [jobs]  (sequential; W from caller)."""
import json,os,sys,glob,subprocess,numpy as np,soundfile as sf,shutil
sys.path.insert(0,'/workspace/mixes/protrans/replica'); import eval_gate as EG
ST='/workspace/mixes/src2/st';OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'maps');RES=8
os.makedirs(OUT,exist_ok=True)
def crops():
    J=[]
    for pa in sorted(glob.glob('/workspace/scratch/v1pro/*_a.json')):
        fid=os.path.basename(pa)[:-7]
        if not os.path.exists(f'/workspace/scratch/v1pro/{fid}_b.json'):continue
        f=json.load(open(f'/workspace/mixes/protrans/corpus_v2/features/{fid}.json'))
        for side in 'ab':
            c=json.load(open(f'/workspace/scratch/v1pro/{fid}_{side}.json'))
            J.append((fid,side,f[f'track_{side}']['yt'],c['k0'],c['k0']+len(c['bars'])-1))
    m=json.load(open('/workspace/mixes/src2/mix12_meta.json'));D={d['id']:d for d in m['decks']}
    for i,t in enumerate(m['trans']):
        for side,d in (('a',D[t['a']]),('b',D[t['b']])):
            ks=[d['full_map'][j][0] for j in range(len(d['full_map'])) if t['start_bar']-8<=d['start_bar']+j<=t['end_bar']+8]
            J.append((f'mix12_{i+1:02d}',side,d['id'],max(0,min(ks)-4),max(ks)+4))
    return J
def work(fid,side,yt,k0,k1):
    o=f'{OUT}/{fid}_{side}.json'
    if os.path.exists(o):return
    g=json.load(open(f'{ST}/{yt}.json'));downs=np.array(g['downs'],float)
    if len(downs)<2:return
    per=np.median(np.diff(downs));ext=np.concatenate([downs,downs[-1]+per*np.arange(1,40)])
    k1=min(k1,len(ext)-2);y,sr=sf.read(f'{ST}/{yt}.wav');t0=ext[k0];t1=min(ext[k1+1],len(y)/sr)
    d=f'{OUT}/w_{fid}_{side}';os.makedirs(d,exist_ok=True);sf.write(f'{d}/c.wav',y[int(t0*sr):int(t1*sr)],sr)
    subprocess.run(['python3','-m','demucs','-n','htdemucs','--two-stems','vocals','-d','cpu','-j','1','-o',d,f'{d}/c.wav'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
    v,_=sf.read(f'{d}/htdemucs/c/vocals.wav');e=(v.mean(1) if v.ndim>1 else v)**2;env=[]
    for k in range(k0,k1+1):
        for s in range(RES):
            a=ext[k]+(ext[k+1]-ext[k])*s/RES;b=ext[k]+(ext[k+1]-ext[k])*(s+1)/RES
            i0,i1=int((a-t0)*sr),int((b-t0)*sr);seg=e[i0:i1]
            env.append(float(10*np.log10(seg.mean()+1e-10)) if len(seg) else -100.0)
    json.dump(dict(yt=yt,k0=k0,k1=k1,res=RES,env_db=env),open(o,'w'));shutil.rmtree(d)
if __name__=='__main__':
    J=crops();print(len(J),'crops',flush=True)
    for j in J:
        try:work(*j);print('ok',j[0],j[1],flush=True)
        except Exception as ex:print('FAIL',j,repr(ex),flush=True);raise
