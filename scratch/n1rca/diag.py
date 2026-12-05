import json,os,sys,numpy as np
sys.path.insert(0,'/workspace/mixes/src2');sys.path.insert(0,'/workspace/mixes/src/tests')
import blend_diag as D,engine
import deckpair as P
SR=engine.SR;BS=engine.BS;BAR=engine.BAR;BEAT=60/174;S16=BEAT/4
M=json.load(open(sys.argv[1]))
for i in map(int,sys.argv[2].split(',')):
  t=M['trans'][i];s0,yA,yB=D.crop_decks(M,i)
  print('blend',i,t['a'],'->',t['b'],'start',t['start_bar'],'end',t['end_bar'],'lock',M['decks'][i+1].get('blend_lock_ms'))
  for k in range(int(t['start_bar'])-s0-2,int(t['end_bar'])-s0+2):
    r=[]
    for y in (yA,yB):
      seg=y[int(k*BS):int((k+2)*BS)].mean(1)
      lv=20*np.log10(np.sqrt(np.mean(seg**2))+1e-9)
      p=P.beat_phase(P.snare_env(seg),per=S16,nb=2) if lv>-45 else None
      r.append((round(lv,0),None if p is None else round(p,1)))
    print(' bar',k+s0,'A',r[0],'B',r[1])
