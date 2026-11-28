import json, os, sys, numpy as np
ROOT='/workspace/mixes'; sys.path.insert(0, ROOT+'/protrans'); sys.path.insert(0, ROOT+'/src2'); sys.path.insert(0, ROOT+'/src/eval')
import paths, run_admitted_tune as T
import score as S, control_curves as CC
import blend_diag as BD
pid='joe_syntax_hospital__09'
rec={r['id']:r for r in T.load_recs()}[pid]
sa=os.path.join(paths.LIB,rec['a']['yt']+'.m4a'); sb=os.path.join(paths.LIB,rec['b']['yt']+'.m4a')
D=np.load(ROOT+'/scratch/rca1128/decks.npz'); A=D['A'].astype(np.float32); B=D['B'].astype(np.float32); BS=float(D['BS']); BEAT=float(D['BEAT']); BAR=float(D['BAR']); s0=float(D['s0'])
print('BS',BS,'BEAT',BEAT,'BAR',BAR,'bpm',60/BEAT,'s0',s0,'start',D['start'],'end',D['end'],'dur',len(A)/44100)
# ours
nb=int(round(len(A)/BS))
def band(y,k0,k1): 
    m=y.mean(1); return 10*np.log10(np.mean(m[int(k0*BS):int(k1*BS)]**2)+1e-12)
allA=[band(A,k,k+1) for k in range(nb)]; allB=[band(B,k,k+1) for k in range(nb)]
ref=max(np.median(allA[:8]),np.median(allB[-8:]))
bl=[k for k in range(int(D['start']-s0),int(D['end']-s0)) if allA[k]>ref-20 and allB[k]>ref-20]
print('ours bars both audible',[int(k+s0) for k in bl])
for w in (1,2,4):
    o=BD.bar_offsets(A,B,bl,BS,BEAT,win_bars=w); print('ours win',w,np.round(o).tolist())
np.save(ROOT+'/scratch/rca1128/ours_offs.npy',BD.bar_offsets(A,B,bl,BS,BEAT))
# pro decks
y=S._load(rec['pro_clip']); Fm,em=CC.bandpow(y),S._fine_env(y); placed=[]
for p in (sa,sb):
    ln=S._deck_line(y,Fm,em,p); print('line',{k:ln[k] for k in ln if not hasattr(ln[k],'__len__')}); ys=S._load(S._stretched_source(p)); ts=(np.arange(len(y))/S.SR-ln['a'])/ln['s']
    placed.append(np.interp(ts*S.SR,np.arange(len(ys)),ys,left=0,right=0).astype(np.float32))
print('S.SR',S.SR,len(y)/S.SR)
np.savez_compressed(ROOT+'/scratch/rca1128/pro_decks.npz',a=placed[0],b=placed[1],sr=S.SR)
