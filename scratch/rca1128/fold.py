import json, os, sys, numpy as np
ROOT='/workspace/mixes'; sys.path.insert(0, ROOT+'/src2')
import blend_diag as BD
D=np.load(ROOT+'/scratch/rca1128/decks.npz'); A=D['A'].astype(np.float32); B=D['B'].astype(np.float32); BS=float(D['BS']); s0=float(D['s0']); BEAT=float(D['BEAT']); BAR=float(D['BAR'])
P=np.load(ROOT+'/scratch/rca1128/pro_decks.npz'); sr=int(P['sr']); pa=P['a']; pb=P['b']
NB=96
def fold(y,sr_,bs,bars,lo,hi,nb=NB,hop=64):
    m=y if y.ndim==1 else y.mean(1)
    e=BD._flux(m,lo,hi,hop=hop,sr=sr_); fr=sr_/hop; acc=np.zeros(nb)
    for k in bars:
        idx=((k*bs/sr_+np.arange(nb)*bs/sr_/nb)*fr).astype(int)
        if idx[-1]+3>=len(e): continue
        acc+=np.array([e[max(0,i-1):i+2].max() for i in idx])
    return acc/(acc.max()+1e-12)
def circ(a,b):
    # lag (in bins) to shift b to best match a ; positive = b is late
    c=np.array([np.dot(a,np.roll(b,-j)) for j in range(len(a))])/ (np.linalg.norm(a)*np.linalg.norm(b)+1e-12)
    return c
def report(name,fa,fb,bs_s):
    c=circ(fa,fb); j=int(np.argmax(c)); 
    # lag modulo beat (NB/4 bins)
    q=NB//4; cb=np.array([c[i::q].sum() for i in range(q)]) # not used
    lag_ms=((j+NB//2)%NB-NB//2)*BAR*1000/NB
    print(f'{name}: best circ lag {lag_ms:+.0f} ms (r={c[j]:.2f}); r at 0 lag {c[0]:.2f}; best within +-40ms r={max(c[(np.arange(NB)+NB//2)%NB-NB//2 == k].max() for k in range(-3,4)):.2f}')
    return c
for lo,hi,nm in ((30,150,'kick'),(150,1500,'snare/mid'),(1500,6000,'hats')):
    print('==',nm)
    for lab,(bars) in (('ours bars 17-21 (B half-time)',range(9,14)),('ours bars 22-25',range(14,18)),('ours all 9',range(9,18)),):
        pass
# ours: bar index k in cropped = mix bar - s0 ; blend 176..192 => k 8..24 ; overlap-audible 177..185 -> k 9..17
for lo,hi,nm in ((30,150,'kick'),(150,1500,'mid'),(1500,6000,'hat')):
    print('== ours',nm)
    for lab,bars in (('mix bars 177-180',range(9,13)),('181-185',range(13,18)),('all 177-185',range(9,18))):
        fa=fold(A,44100,BS,bars,lo,hi); fb=fold(B,44100,BS,bars,lo,hi); report(lab,fa,fb,BS)
bsp=BAR*sr
print('== PRO stable overlap')
for lo,hi,nm in ((30,150,'kick'),(150,1500,'mid'),(1500,6000,'hat')):
    for lab,bars in (('pro bars 26-33',range(26,34)),('pro bars 34-41',range(34,42))):
        fa=fold(pa,sr,bsp,bars,lo,hi); fb=fold(pb,sr,bsp,bars,lo,hi); report(f'{nm} {lab}',fa,fb,bsp)
