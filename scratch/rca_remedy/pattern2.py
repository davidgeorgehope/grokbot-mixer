import numpy as np, soundfile as sf, librosa, sys
from drum_ana import band,BAR,SR,S0
HOP=128
def fold(y,lo,hi,b0,b1):
    z=band(y,lo,hi); o=librosa.onset.onset_strength(y=z,sr=SR,hop_length=HOP,n_fft=1024)
    t=np.arange(len(o))*HOP/SR; k=(t/BAR)-(b0-S0); m=(k>=0)&(k<(b1-b0))
    P=np.zeros(16)
    # peak-pick per 16th: take max strength within +-1/32 bar of each 16th, averaged over bars
    for pos in range(16):
        vals=[]
        for bar in range(b1-b0):
            c=bar+pos/16; sel=m&(abs(k-c)<1/32)
            if sel.any(): vals.append(o[sel].max())
        P[pos]=np.mean(vals) if vals else 0
    return P/(P.max()+1e-9)
def pat(tag,b0,b1,thr=0.4):
    R={}
    for deck,i in (('A','04459SswOpM'),('B','sObzaBqaBRQ')):
        y,_=sf.read(f'{tag}_{i}.wav'); y=y.mean(1)
        for nm,(lo,hi) in (('kick',(40,120)),('snare',(150,5000)),('hat',(6000,16000))):
            R[(deck,nm)]=fold(y,lo,hi,b0,b1)
    return R
def report(R,thr=0.4):
    for nm in ('kick','snare','hat'):
        a=R[('A',nm)]>=thr; b=R[('B',nm)]>=thr
        print(f'{nm:6s} A:',''.join('x' if v else '.' for v in a),' B:',''.join('x' if v else '.' for v in b),f' A hits {a.sum()} B hits {b.sum()} union {(a|b).sum()} shared {(a&b).sum()}  A-only {(a&~b).sum()} B-only {(b&~a).sum()}')
if __name__=='__main__':
    tag=sys.argv[1]
    for lab,(b0,b1) in {'A solo 1588-1599':(1588,1600),'overlap both full 1607-1612':(1607,1613)}.items():
        print(lab); report(pat(tag,b0,b1))
    # B solo: from deck B render 1617-1623 (use deck B only)
    R=pat(tag,1617,1624); print('B solo 1617-1623'); 
    for nm in ('kick','snare','hat'): print(f'{nm:6s} B:',''.join('x' if v else '.' for v in R[("B",nm)]>=0.4))
