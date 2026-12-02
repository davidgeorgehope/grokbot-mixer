import json,os,sys,subprocess
sys.path.insert(0,'/workspace/mixes/src2'); os.chdir('/workspace/mixes/src2')
os.environ['NUDGE']='nudge08_r9c.json'
import numpy as np, soundfile as sf
import blend_gate as BG
M=json.load(open(sys.argv[1] if len(sys.argv)>1 else 'mix12_meta.json')); tag=sys.argv[2] if len(sys.argv)>2 else 'ship'
i=[k for k,t in enumerate(M['trans']) if t['a']=='04459SswOpM' and t['b']=='sObzaBqaBRQ'][0]
s0,s1=BG.clip_bounds(M,i); dk=BG.crop_decks(M,s0,s1)
import engine
from engine import BS,SR
n=int(round((s1-s0)*BS))
out={}
for d,_ in dk:
    y=engine.render_deck(d); o=int(round((d['start_bar']-s0)*BS)); m=max(0,min(len(y),n-o)); z=np.zeros((n,2),np.float32)
    if o<0: y=y[-o:]; m=min(len(y),n); o=0
    z[o:o+m]=y[:m]; out[d['id']]=z
    sf.write(f'/workspace/mixes/scratch/rca_remedy/{tag}_{d["id"]}.wav',z,SR,subtype='FLOAT')
print('i',i,'s0',s0,'s1',s1,'decks',list(out),'SR',SR,'BS',BS)
json.dump(dict(i=i,s0=s0,s1=s1),open(f'/workspace/mixes/scratch/rca_remedy/{tag}_info.json','w'))
