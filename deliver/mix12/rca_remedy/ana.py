import numpy as np, soundfile as sf, librosa, json
from scipy.signal import butter, sosfilt
BAR=240/174
def load(path,t0,t1):
    info=sf.info(path); sr=info.samplerate
    y,_=sf.read(path,start=int(t0*sr),frames=int((t1-t0)*sr),always_2d=True)
    return y.mean(1),sr
def bands(y,sr):
    out={}
    for n,(lo,hi) in {'sub/bass<150':(20,150),'low-mid 150-500':(150,500),'mid 500-4k':(500,4000),'high>4k':(4000,16000)}.items():
        sos=butter(4,[lo,min(hi,sr/2-100)],'bandpass',fs=sr,output='sos'); out[n]=sosfilt(sos,y)
    return out
def perbar(y,sr,nb,sub=1):
    n=int(BAR*sr/sub); r=[]
    for i in range(nb*sub):
        s=y[int(i*n):int((i+1)*n)]
        r.append(20*np.log10(np.sqrt(np.mean(s**2))+1e-9) if len(s) else -99)
    return r
