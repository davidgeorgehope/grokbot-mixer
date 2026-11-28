#!/usr/bin/env python3
"""Cut labelled clips + diagnostic PNGs for pro-triggered harness fails. usage: clip_diag.py   (reads the CLIPS table)"""
import subprocess, numpy as np, soundfile as sf, librosa, librosa.display, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt, re, json
OUT='/workspace/mixes/deliver/he_1128'
CLIPS=[('A','set_e8c0',1975,2045,(1987.2,2030.9),'E4 long lull: 32 bars >6 dB under the set median'),
 ('B','set_794a',272,312,(289.6,292.1),'E1 energy hole: 3 s loudness 7.7 dB under the 30 s median'),
 ('C','set_a183',1135,1195,(1148.97,1189.1),'energy_drop 19 dB at 19:09 then E4 lull 28 bars'),
 ('D','set_7d1c',4050,4095,(4071,4072),'N1 level step +9.2 dB at the listed entry'),
 ('E','set_06fe',2695,2735,(2718.6,2735),'abrupt_cut/E1/E4: the source goes to digital silence at 45:18 for about 2 minutes'),
 ('F','set_200e',4298,4338,(4315.8,4318.0),'E1 hole 15 dB + E2 near-silence'),
 ('G','set_c05e',2240,2290,(2260,2261),'N1 level step 6.9 dB at the listed entry')]
for lab,sid,t0,t1,(e0,e1),why in CLIPS:
    W=f'/workspace/mixes/he/blind/{sid}.wav'
    subprocess.run(['ffmpeg','-v','error','-y','-ss',str(t0),'-t',str(t1-t0),'-i',W,'-map_metadata','-1','-b:a','192k',f'{OUT}/clip_{lab}.mp3'],check=True)
    y,sr=sf.read(W,start=int(max(0,t0-60)*44100),stop=int((t1+60)*44100),always_2d=True);ym=y.mean(1).astype(np.float32);off=max(0,t0-60)
    o=subprocess.run(['ffmpeg','-nostats','-v','info','-ss',str(off),'-t',str(len(ym)/44100),'-i',W,'-af','ebur128','-f','null','-'],capture_output=True,text=True).stderr
    L=np.array([(float(x),float(s)) for x,s in re.findall(r't:\s*([\d.]+)\s+TARGET.*?S:\s*(-?[\d.]+|-inf)',o.replace('-inf','-120'))])
    fig,ax=plt.subplots(3,1,figsize=(12,8),sharex=True)
    ax[0].plot(L[:,0]+off,np.maximum(L[:,1],-60),lw=1);ax[0].set_ylabel('short-term LUFS (floor -60)')
    S=librosa.amplitude_to_db(np.abs(librosa.stft(librosa.resample(ym,orig_sr=44100,target_sr=22050),n_fft=2048,hop_length=1024)),ref=np.max)
    ax[1].imshow(S[:400],origin='lower',aspect='auto',cmap='magma',vmin=-80,extent=[off,off+len(ym)/44100,0,400*11025/1024]);ax[1].set_ylabel('Hz')
    on=librosa.onset.onset_strength(y=librosa.resample(ym,orig_sr=44100,target_sr=22050),sr=22050,hop_length=512);tt=librosa.times_like(on,sr=22050,hop_length=512)+off
    ax[2].plot(tt,np.convolve(on,np.ones(43)/43,'same'),lw=1);ax[2].set_ylabel('onset density (1 s avg)')
    for a in ax:
        a.axvspan(e0,e1,color='red',alpha=.18);a.axvline(t0,color='k',ls=':');a.axvline(t1,color='k',ls=':')
    ax[1].set_ylim(0,4300)
    ax[0].set_title(f'Clip {lab}: {why}  (red = harness event; dotted = clip cut)');ax[2].set_xlabel('seconds into blind set (clip is between dotted lines)')
    plt.tight_layout();plt.savefig(f'{OUT}/diag_{lab}.png',dpi=90);plt.close()
    print(lab,'ok',flush=True)
