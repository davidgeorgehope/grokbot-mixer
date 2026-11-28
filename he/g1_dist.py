#!/usr/bin/env python3
"""Full per-window distributions for G1 (abs dev from the set's own median phase, adjacent-window jump) so a pro p95 can be read off."""
import os,sys,json,numpy as np
sid=sys.argv[1];W=f'/workspace/mixes/he/blind/{sid}.wav';os.environ.update(MIX_NAME=sid,MIX_WAV=W,MIX_MP3=W)
sys.path.insert(0,'/workspace/mixes/src/tests');import checks as C,deckpair as P
T=174.0;BEAT=60/T;BAR=4*BEAT;FR=22050/64;S16=BEAT/4
on,_=C.onset();dur=len(C.audio())/44100;nb=int(dur/BAR)-2;ph=[]
for b in range(0,nb,2):ph.append(P.beat_phase(on[int(b*BAR*FR):int((b+2)*BAR*FR)],fr=FR,per=S16,nb=2))
ok=[p for p in ph if p is not None];ref=float(np.median(ok));dev=[];jmp=[];prev=None
for p in ph:
  if p is None:prev=None;continue
  dev.append(abs(((p-ref+S16*500)%(S16*1000))-S16*500))
  if prev is not None:jmp.append(min(abs(p-prev),S16*1000-abs(p-prev)))
  prev=p
# 8-bar test_global_grid_no_drift distribution
ref2=C.ref_phase();gd=[abs(((p-ref2+43)%86.2)-43) for b in range(0,len(C.bar_rms())-4,8) if (p:=C.phase_ms(b)) is not None]
json.dump(dict(sid=sid,n=len(ph),beatless=len(ph)-len(ok),dev=dev,jump=jmp,grid8=gd),open(f'/workspace/mixes/he/g1_{sid}.json','w'))
print(sid,len(dev),np.percentile(dev,95),np.percentile(jmp,95),np.percentile(gd,95))
