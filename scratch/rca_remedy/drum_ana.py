import numpy as np, soundfile as sf, json, sys, librosa
from scipy.signal import butter, sosfilt
BAR=240/174; SR=44100; S0=1584; NB=40
BANDS={'kick':(40,120),'snare_body':(150,400),'crack':(1000,5000),'hats':(6000,16000),'bass':(25,150),'mids':(150,2000),'highs':(2000,16000)}
def band(y,lo,hi): return sosfilt(butter(4,[lo,min(hi,SR/2-200)],'bandpass',fs=SR,output='sos'),y)
def perbar_db(z,nb=NB):
    n=int(BAR*SR); return np.array([20*np.log10(np.sqrt(np.mean(z[int(i*BAR*SR):int((i+1)*BAR*SR)]**2))+1e-9) for i in range(nb)])
def onsets_per_bar(z,nb=NB,lo=None):
    o=librosa.onset.onset_strength(y=z,sr=SR,hop_length=256,n_fft=1024); 
    pk=librosa.util.peak_pick(o,pre_max=3,post_max=3,pre_avg=8,post_avg=8,delta=np.percentile(o,60)*0.5+1e-6,wait=4)
    t=pk*256/SR; return np.array([((t>=i*BAR)&(t<(i+1)*BAR)).sum() for i in range(nb)])
def analyse(tag,idA='04459SswOpM',idB='sObzaBqaBRQ'):
    out={}
    for k,i in (('A',idA),('B',idB)):
        y,_=sf.read(f'/workspace/mixes/scratch/rca_remedy/{tag}_{i}.wav'); y=y.mean(1)
        out[k]={b:perbar_db(band(y,*r)) for b,r in BANDS.items()}
        out[k]['ons_hats']=onsets_per_bar(band(y,6000,16000)); out[k]['ons_crack']=onsets_per_bar(band(y,1000,5000)); out[k]['all']=perbar_db(y)
    y,_=sf.read('/workspace/mixes/src2/mix12_raw.wav',start=int(S0*BAR*SR),frames=int(NB*BAR*SR)); y=y.mean(1)
    out['mix']={b:perbar_db(band(y,*r)) for b,r in BANDS.items()}; out['mix']['all']=perbar_db(y)
    out['mix']['ons_hats']=onsets_per_bar(band(y,6000,16000)); out['mix']['ons_crack']=onsets_per_bar(band(y,1000,5000))
    return out
if __name__=='__main__':
    tag=sys.argv[1]; R=analyse(tag)
    np.save(f'/workspace/mixes/scratch/rca_remedy/{tag}_ana.npy',R,allow_pickle=True)
    # A gain vs its own solo pass: bar k (1600+k) vs (1584+k) k=0..15
    print('bar | A gain dB rel solo: kick snare crack hats | A hats on/solo | B abs level hats crack snare | mix hats crack | ons hats A B mix')
    for k in range(16):
        ga=[R['A'][b][16+k]-R['A'][b][k] for b in ('kick','snare_body','crack','hats')]
        print(1600+k,' '.join(f'{g:6.1f}' for g in ga),'|',' '.join(f'{R["B"][b][16+k]:6.1f}' for b in ('hats','crack','snare_body')),'|',' '.join(f'{R["mix"][b][16+k]:6.1f}' for b in ('hats','crack')),'|',R['A']['ons_hats'][16+k],R['B']['ons_hats'][16+k],R['mix']['ons_hats'][16+k])
