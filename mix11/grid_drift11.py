#!/usr/bin/env python3
"""Mix 11: per-bar onset offset of a source track against the rigid 174 BPM grid the engine reads, plus the same after a linear tempo fit. usage: grid_drift11.py ID... (PNG: deliver/mix11_d2/grid_<id>.png)"""
import os,sys,json,numpy as np
sys.path[:0]=['/workspace/mixes/src2','/workspace/mixes/src/tests','/workspace/mixes/src/build_qa'];os.chdir('/workspace/mixes/src2')
os.environ.setdefault('MIX_SRC','/workspace/mixes/src2');os.environ.setdefault('MIX_NAME','x')
import checks as C,matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
fr=22050/64;BAR=C.BAR
out={}
for tid in sys.argv[1:]:
  so,d0=C.src_onset(tid);so=so/(so.max()+1e-9);nb=int((len(so)/fr-d0)/BAR)-1;offs=[];ok=[]
  for k in range(nb):
    best=None;sc={}
    for lag in range(-40,41):
      s=0
      for q in range(8):  # 8th-note comb inside the bar
        t=d0+k*BAR+q*BAR/8+lag/1000;i=int(round(t*fr))
        if 1<=i<len(so)-1:s+=so[i-1:i+2].max()
      sc[lag]=s
    L=max(sc,key=sc.get);offs.append(L);ok.append(sc[L]>0.35*8)
  offs=np.array(offs,float);ok=np.array(ok);x=np.arange(nb)
  m=ok;p=np.polyfit(x[m],offs[m],1);res=offs-np.polyval(p,x)
  # rolling 2-bar median of the raw offset
  out[tid]=dict(bars=nb,slope_ms_per_bar=round(float(p[0]),3),raw_p95=round(float(np.percentile(np.abs(offs[m]),95)),1),fit_p95=round(float(np.percentile(np.abs(res[m]),95)),1),
    raw_16_48=[int(v) for v in offs[16:48]],fit_16_48=[round(float(v),1) for v in res[16:48]])
  fig,ax=plt.subplots(figsize=(12,4));ax.plot(x[m],offs[m],'.',label='onset offset vs rigid 174 grid (ms)');ax.plot(x,np.polyval(p,x),'r',label=f'linear tempo fit ({p[0]:.3f} ms/bar)');ax.axhline(10,color='k',ls=':');ax.axhline(-10,color='k',ls=':')
  ax.axvspan(16,48,color='y',alpha=.15);ax.set_title(f'{tid}: per-bar drum-onset offset from the engine grid (dotted = +/-10 ms gate)');ax.legend();ax.set_xlabel('source bar');ax.set_ylabel('ms')
  plt.tight_layout();plt.savefig(f'/workspace/mixes/deliver/mix11_d2/grid_{tid}.png',dpi=80)
json.dump(out,open('/workspace/mixes/mix11/grid_drift11.json','w'),indent=1)
for t,v in out.items():print(t,{k:v[k] for k in('bars','slope_ms_per_bar','raw_p95','fit_p95')});print(' raw 16-48',v['raw_16_48']);print(' fit 16-48',v['fit_16_48'])
