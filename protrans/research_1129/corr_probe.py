"""Probe (2026-11-29 research): per-bar Pearson correlation between the two decks in rendered blends, per band.
If |rho| ~ 0 everywhere, a signal-matched (correlation-aware) crossfade law has nothing to fix."""
import sys,os,json,glob,numpy as np
os.chdir('/workspace/mixes/src2');sys.path.insert(0,'.')
import engine as E
from scipy.signal import butter,sosfiltfilt
metas=sorted(glob.glob(sys.argv[1]))[:int(sys.argv[2]) if len(sys.argv)>2 else 12]
out=[]
for mp in metas:
  m=json.load(open(mp));dA,dB=m['decks'][0],m['decks'][1];t=m['trans'][0]
  ya=E.render_deck(dA);yb=E.render_deck(dB)
  s,e=int(t['start_bar']),int(np.ceil(t['end_bar']))
  rows=[]
  for b in range(s,e):
    ia=int(round((b-dA['start_bar'])*E.BS));ib=int(round((b-dB['start_bar'])*E.BS));L=int(E.BS)
    if ia<0 or ib<0 or ia+L>len(ya) or ib+L>len(yb):continue
    a=ya[ia:ia+L].mean(1);c=yb[ib:ib+L].mean(1)
    r={}
    for nm,sos in (('all',None),('low',butter(4,150,'low',fs=E.SR,output='sos')),('mid',butter(4,[150,2000],'band',fs=E.SR,output='sos')),('high',butter(4,2000,'high',fs=E.SR,output='sos'))):
      x,y=(a,c) if sos is None else (sosfiltfilt(sos,a),sosfiltfilt(sos,c))
      if np.std(x)<1e-5 or np.std(y)<1e-5:r[nm]=None;continue
      r[nm]=float(np.corrcoef(x,y)[0,1])
      # power error of the sum vs incoherent prediction (dB)
      r[nm+'_err']=float(10*np.log10(np.mean((x+y)**2)/(np.mean(x**2)+np.mean(y**2))))
    rows.append(dict(bar=b,**r))
  out.append(dict(meta=os.path.basename(mp),rows=rows))
  def q(k):
    v=[x[k] for x in rows if x.get(k) is not None];return (round(float(np.median(v)),3),round(float(np.percentile(v,95)),3),round(float(np.max(v)),3)) if v else None
  print(os.path.basename(mp)[:40],'n',len(rows),'rho low',q('low'),'all',q('all'),'err_low',q('low_err'),'err_all',q('all_err'),flush=True)
json.dump(out,open('/workspace/mixes/protrans/research_1129/corr_probe.json','w'))
