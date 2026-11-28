import json, os, sys, numpy as np
ROOT='/workspace/mixes'; sys.path.insert(0, ROOT+'/src2')
import blend_diag as BD
P=np.load(ROOT+'/scratch/rca1128/pro_decks.npz'); sr=int(P['sr']); a=P['a']; b=P['b']
BEAT=60/174; BAR=4*BEAT
# stereo-ize for function (uses .mean(1))
A=np.stack([a,a],1); B=np.stack([b,b],1)
bs=BAR*sr
def rms(y,t0,t1): return 10*np.log10(np.mean(y[int(t0*sr):int(t1*sr)]**2)+1e-12)
n=int(len(a)/bs)
da=[rms(a,k*BAR,(k+1)*BAR) for k in range(n)]; db=[rms(b,k*BAR,(k+1)*BAR) for k in range(n)]
for k in range(n): print(k,round(k*BAR,1),round(da[k]),round(db[k]))
ref=max(da)-0  # crude
bl=[k for k in range(n-2) if da[k]>max(da)-20 and db[k]>max(db)-20 and da[k]>-60 and db[k]>-60]
print('pro bars both audible',bl)
for w in (1,2,4):
    o=BD.bar_offsets(A,B,bl,bs,BEAT,hop=64,sr=sr,win_bars=w); print('pro win',w,np.round(o).tolist())
