#!/usr/bin/env python3
"""Diagnostic PNG for one gated clip: master spectrogram + per-bar level of master, outgoing deck wet vs dry, incoming deck. usage: clipdiag11.py KEY OUT.png"""
import json,os,sys,numpy as np
HERE='/workspace/mixes/src2';sys.path.insert(0,HERE);os.chdir(HERE)
import soundfile as sf,matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
import engine as E
key,out=sys.argv[1:3];n=f'blend_gate_clips/bg_{key}_c';M=json.load(open(n+'_meta.json'));t=M['trans'][0];BS=E.BS
y,sr=sf.read(n+'_master.wav');y=y.mean(1) if y.ndim>1 else y
A,B=M['decks'][0],M['decks'][1]
wa=E.render_deck(A);da=E.render_deck(dict(A,auto={}));wb=E.render_deck(B)
db=lambda z,s,e:10*np.log10(np.mean(z[int(s):int(e)]**2)+1e-12)
nb=int(M['decks'][-1]['end_bar']);bars=list(range(0,nb))
mas=[db(y,k*BS,(k+1)*BS) for k in bars if (k+1)*BS<=len(y)]
ra=[db(wa,(k-A['start_bar'])*BS,(k-A['start_bar']+1)*BS) if 0<=k-A['start_bar']<len(wa)/BS-1 else np.nan for k in bars]
rd=[db(da,(k-A['start_bar'])*BS,(k-A['start_bar']+1)*BS) if 0<=k-A['start_bar']<len(da)/BS-1 else np.nan for k in bars]
rb=[db(wb,(k-B['start_bar'])*BS,(k-B['start_bar']+1)*BS) if 0<=k-B['start_bar']<len(wb)/BS-1 else np.nan for k in bars]
fig,ax=plt.subplots(2,1,figsize=(13,8))
ax[0].specgram(y,NFFT=2048,Fs=sr,noverlap=1024,cmap='magma',vmin=-120);ax[0].set_ylim(0,12000)
for x in (t['start_bar'],t['end_bar'],t['swap_bar']):ax[0].axvline(x*BS/sr*0+x*(60/174*4),color='w',ls='--',lw=.8)
ax[0].set_title(f"{t['a']} > {t['b']}  master spectrogram (dashed: blend start, swap, end)")
ax[1].plot(bars[:len(mas)],mas,'k',lw=2,label='master');ax[1].plot(bars,ra,'r',label=f"outgoing {t['a']} (wet)");ax[1].plot(bars,rd,'r:',label='outgoing (dry, no mix moves)');ax[1].plot(bars,rb,'b',label=f"incoming {t['b']}")
for x in (t['start_bar'],t['end_bar']):ax[1].axvline(x,color='g',ls='--')
ax[1].axvline(t['swap_bar'],color='orange',ls='--');ax[1].set_xlabel('bar (clip)');ax[1].set_ylabel('dB per bar');ax[1].legend();ax[1].grid(alpha=.3)
plt.tight_layout();plt.savefig(out,dpi=80)
print('master per bar:',[round(float(v),1) for v in mas]);print('out wet:',[round(float(v),1) for v in ra if v==v]);print('out dry:',[round(float(v),1) for v in rd if v==v]);print('in:',[round(float(v),1) for v in rb if v==v])
