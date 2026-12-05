import json,os,sys,copy
sys.path.insert(0,'/workspace/mixes/src2');sys.path.insert(0,'/workspace/mixes/src/tests')
import finephase as F
M=json.load(open(sys.argv[1]));decks=M['decks'];trans=M['trans']
for d in decks:d.pop('blend_lock_ms',None)
for t in trans:t.pop('blend_lock',None)
os.environ['BLEND_LOCK']='1'
F.lock_decks(decks,trans)
for i,t in enumerate(trans):
  b=t.get('blend_lock',{})
  print(i,t['b'],'lock',decks[i+1].get('blend_lock_ms'),'lag',b.get('lag_ms'),'true',b.get('true_offset_ms'),b.get('true_agree'),b.get('true_n'),(b.get('why') or '')[:90],flush=True)
