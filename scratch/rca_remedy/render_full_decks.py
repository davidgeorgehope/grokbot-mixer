import json,os,sys
sys.path.insert(0,'/workspace/mixes/src2'); os.chdir('/workspace/mixes/src2')
os.environ['NUDGE']='nudge08_r9c.json'
import numpy as np, soundfile as sf
import engine
from engine import BS,SR
M=json.load(open(sys.argv[1])); tag=sys.argv[2]; s0,s1=1584,1624; n=int(round((s1-s0)*BS))
for d in M['decks']:
    if d['id'] in ('04459SswOpM','sObzaBqaBRQ') and d['end_bar']>s0 and d['start_bar']<s1 and abs(d['start_bar']-(1440 if d['id']=='04459SswOpM' else 1600))<1:
        y=engine.render_deck(d); o0=int(round((s0-d['start_bar'])*BS)); z=np.zeros((n,2),np.float32)
        if o0>=0: seg=y[o0:o0+n]; z[:len(seg)]=seg
        else: seg=y[:n+o0]; z[-o0:-o0+len(seg)]=seg
        sf.write(f'/workspace/mixes/scratch/rca_remedy/{tag}_{d["id"]}.wav',z,SR,subtype='FLOAT'); print(d['id'],len(y)/BS)
