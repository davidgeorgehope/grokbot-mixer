import json, os, sys, numpy as np
from scipy.signal import resample_poly
ROOT='/workspace/mixes'; sys.path.insert(0, ROOT+'/protrans/replica'); sys.path.insert(0, ROOT+'/src2')
import deckclash_1119 as D1, deckdrift_1119 as DD
print('BS',D1.BS,'HOP',D1.HOP,'SR',D1.SR)
R=np.load(ROOT+'/scratch/rca1128/raw_decks.npz'); A=R['A'].astype(np.float32); B=R['B'].astype(np.float32); s0=int(R['s0'])
eA,eB=D1.kick_env(A),D1.kick_env(B)
def direct(eA,eB,bars,lim=170.):
    out=[]
    for k in bars:
        pa,pb=DD.bar_prof(eA,k),DD.bar_prof(eB,k)
        if pa is None or pb is None or pa.std()==0 or pb.std()==0: out.append((k,np.nan,0.)); continue
        l,r=D1.xlag(pa,pb,lim); out.append((k,l,r))
    return out
ov=range(176-s0,192-s0)
d=direct(eA,eB,range(9,17)); print('ours raw kick A-vs-B per bar (mix bar, lag ms of B vs A, r):',[(int(k+s0),round(l),round(r,2)) for k,l,r in d])
# own-template per bar
soA=range(0,8); soB=range(25,38)
tA,tB=D1.fold_profile(eA,soA),D1.fold_profile(eB,soB)
pA=DD.per_bar(eA,ov,tA); pB=DD.per_bar(eB,ov,tB)
print('A vs own solo template',[(int(k+s0),None if not np.isfinite(l) else round(l),round(r,2)) for k,l,r in pA])
print('B vs own solo template',[(int(k+s0),None if not np.isfinite(l) else round(l),round(r,2)) for k,l,r in pB])
import deckclash3_1119 as D3
c=dict(n=len(A)//int(D1.BS),s=176-s0,e=192-s0,eA0=eA,eB0=eB)
bars=D3.deck_bars(c,'0'); 
for rm in (0.1,0.15,0.2): print('stat rmin',rm,D3.stat(bars,rm))
# pro (raw placed decks, no EQ)
P=np.load(ROOT+'/scratch/rca1128/pro_decks.npz'); pa=resample_poly(P['a'],2,1).astype(np.float32); pb=resample_poly(P['b'],2,1).astype(np.float32)
peA,peB=D1.kick_env(pa),D1.kick_env(pb)
# pro bars: framing BS at 174bpm from clip t=0
nb=int(len(pa)/D1.BS)
dpro=direct(peA,peB,range(26,42)); print('pro raw kick A-vs-B per bar:',[(k,round(l),round(r,2)) for k,l,r in dpro])
def summ(x):
    v=[abs(l) for k,l,r in x if np.isfinite(l) and r>=0.2]; return dict(n=len(v),median=float(np.median(v)) if v else None,p95=float(np.percentile(v,95)) if v else None,gt40=sum(1 for z in v if z>40))
print('ours',summ(d),'pro',summ(dpro))
