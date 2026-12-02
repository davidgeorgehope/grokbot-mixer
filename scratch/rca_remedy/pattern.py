import numpy as np, soundfile as sf, librosa, json, sys
from drum_ana import band,BAR,SR,S0
def hits(y,lo,hi,hop=128):
    z=band(y,lo,hi); o=librosa.onset.onset_strength(y=z,sr=SR,hop_length=hop,n_fft=1024,aggregate=np.median)
    thr=np.percentile(o,80)
    pk=librosa.util.peak_pick(o,pre_max=4,post_max=4,pre_avg=10,post_avg=10,delta=thr*0.35,wait=6)
    return pk*hop/SR, o[pk]
def sixteenth_pattern(t,b0,b1):
    # fraction of bars in [b0,b1) that have a hit at each 16th position (0..15)
    P=np.zeros(16); nb=b1-b0
    for x in t:
        k=x/BAR
        if b0<=k<b1:
            pos=int(round((k%1)*16))%16; P[pos]+=1
    return P/nb
def run(tag,b0,b1):
    out={}
    for deck,i in (('A','04459SswOpM'),('B','sObzaBqaBRQ')):
        y,_=sf.read(f'{tag}_{i}.wav'); y=y.mean(1)
        # restrict to bars b0..b1 (relative to S0)
        for nm,(lo,hi) in (('kick',(40,120)),('snare',(150,5000)),('hat',(6000,16000))):
            t,s=hits(y,lo,hi); out[(deck,nm)]=sixteenth_pattern(t-0,b0-S0,b1-S0)
    return out
if __name__=='__main__':
    tag=sys.argv[1]; b0,b1=int(sys.argv[2]),int(sys.argv[3])
    P=run(tag,b0,b1)
    for nm in ('kick','snare','hat'):
        a=P[('A',nm)]>=0.5; b=P[('B',nm)]>=0.5
        print(nm,'A pos',list(np.where(a)[0]),'B pos',list(np.where(b)[0]),'| A hits',a.sum(),'B hits',b.sum(),'union',(a|b).sum(),'shared',(a&b).sum())
