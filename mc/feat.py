import subprocess, numpy as np, scipy.signal as ss
SR=22050
def load(path,t0,t1):
    o=subprocess.run(['ffmpeg','-v','error','-ss',str(max(0,t0)),'-t',str(t1-max(0,t0)),'-i',path,'-ac','1','-ar',str(SR),'-f','f32le','-'],capture_output=True).stdout
    return np.frombuffer(o,np.float32)
def per_second(y):
    """1 s frames, 50% overlap-free: level dB (full / low<150 / voice 300-3400), voice ratio, syllabic modulation index, spectral flux in voice band"""
    n=len(y)//SR;f,t,S=ss.stft(y[:n*SR],SR,nperseg=1024,noverlap=512,boundary=None);P=np.abs(S)**2
    fr=SR/512  # frames/s
    def band(lo,hi):return P[(f>=lo)&(f<hi)].sum(0)
    tot=P.sum(0)+1e-12;low=band(20,150);voi=band(300,3400);hi=band(3400,10000)
    env=np.sqrt(voi);  # voice-band envelope
    out=[]
    for s in range(n):
        a,b=int(s*fr),int((s+1)*fr)
        if b>len(tot):break
        e=env[a:b]
        out.append(dict(L=10*np.log10(tot[a:b].mean()+1e-12),low=10*np.log10(low[a:b].mean()+1e-12),voi=10*np.log10(voi[a:b].mean()+1e-12),vr=float(voi[a:b].sum()/tot[a:b].sum()),hr=float(hi[a:b].sum()/tot[a:b].sum())))
    return out
def syllabic(y,lo=2,hi=8,win=4):
    """modulation index of the 300-3400 Hz envelope in lo-hi Hz over `win` s windows (speech ~4 Hz syllables, steady music lower)"""
    sos=ss.butter(4,[300,3400],'band',fs=SR,output='sos');v=ss.sosfilt(sos,y);env=np.abs(ss.hilbert(v));env=ss.decimate(env,int(SR/100),zero_phase=True) # 100 Hz
    res=[]
    for s in range(0,len(env)//100-win+1):
        e=env[s*100:(s+win)*100];e=e-e.mean();sp=np.abs(np.fft.rfft(e*np.hanning(len(e))))**2;fq=np.fft.rfftfreq(len(e),0.01)
        res.append(float(sp[(fq>=lo)&(fq<=hi)].sum()/(sp[(fq>0.5)&(fq<20)].sum()+1e-12)))
    return np.array(res)
