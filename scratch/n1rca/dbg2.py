import json,os,sys
sys.path.insert(0,'/workspace/mixes/src2');sys.path.insert(0,'/workspace/mixes/src/tests')
import finephase as F,blend_diag as D,engine as E
M=json.load(open('mix9014_meta.json'));i=int(sys.argv[1])
for d in M['decks']:d.pop('blend_lock_ms',None)
s0,yA,yB=D.crop_decks(M,i);t=M['trans'][i]
bars=list(range(int(t['start_bar'])-s0,int(t['end_bar'])-s0))
pa=F.deck_beat_phase(yA,bars,E.BS,E.BEAT);pb=F.deck_beat_phase(yB,bars,E.BS,E.BEAT)
for k,a,b in zip(bars,pa,pb):print(k+s0,a,b)
lag,rep=F.measure_blend_lag(M['decks'],M['trans'],i);print(rep)
