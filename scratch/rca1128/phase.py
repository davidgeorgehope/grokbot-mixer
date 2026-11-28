import numpy as np, librosa, scipy.signal as sg, json, sys
SR=22050
def load(p): 
    y,_=librosa.load(p,sr=SR,mono=True); return y
def kickenv(y):
    sos=sg.butter(4,[40,130],'bandpass',fs=SR,output='sos'); k=sg.sosfiltfilt(sos,y)
    hop=128; e=librosa.onset.onset_strength(S=np.abs(librosa.stft(k,n_fft=1024,hop_length=hop))**1,sr=SR,hop_length=hop)
    sos2=sg.butter(4,[1500,6000],'bandpass',fs=SR,output='sos'); s=sg.sosfiltfilt(sos2,y)
    es=librosa.onset.onset_strength(S=np.abs(librosa.stft(s,n_fft=1024,hop_length=hop)),sr=SR,hop_length=hop)
    return e,es,SR/hop
def phase(e,fps,T,t0,t1):
    # comb phase: sum of env folded at period T (beats) ; return phase (frac of beat) of max, and strength
    i0,i1=int(t0*fps),int(t1*fps); x=e[i0:i1]; t=(np.arange(i0,i1))/fps
    nb=48; ph=((t%T)/T*nb).astype(int); f=np.bincount(ph,weights=x,minlength=nb)/np.maximum(np.bincount(ph,minlength=nb),1)
    j=np.argmax(f); return j/nb, (f.max()-np.median(f))/(f.std()+1e-9), f
if __name__=='__main__':
    for L in 'AB':
        y=load(f'../../deliver/protrans/daily_2026-11-28_{L}.mp3'); e,es,fps=kickenv(y)
        tg=librosa.feature.tempo(onset_envelope=e,sr=SR,hop_length=128,start_bpm=174,std_bpm=3)[0]
        print(L,len(y)/SR,'tempo',tg)
