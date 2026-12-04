#!/usr/bin/env python3
"""Pro rate of mid-vocal-phrase events, same definitions as audit.py, on corpus_v2 blends with cached demucs bar stems (/workspace/scratch/v1pro, n=50)."""
import json,glob,os,sys,numpy as np
sys.path.insert(0,'/workspace/mixes/protrans/replica');import eval_gate as EG
from audit import active_series,mid,phrase_info
W='/workspace/scratch/v1pro';VG=0.3;REL=12
acc={}
for l in open('/workspace/mixes/protrans/corpus_v2/accepted.jsonl'):
    r=json.loads(l);acc[r['id']]=r
rows=[]
for pa in sorted(glob.glob(f'{W}/*_a.json')):
    fid=os.path.basename(pa)[:-7]
    if not os.path.exists(f'{W}/{fid}_b.json') or fid not in acc: continue
    f=json.load(open(f'/workspace/mixes/protrans/corpus_v2/features/{fid}.json'));dl=f['deck_levels'];s,_,_=EG.entry_from_curves(dl['all']['a'],dl['all']['b']);cue=f['cue'];n=dl['n_bars']
    A=json.load(open(pa));B=json.load(open(f'{W}/{fid}_b.json'))
    actA=active_series(A['bars']);actB=active_series(B['bars'])
    ga=np.maximum(dl['mids']['a'],dl['highs']['a']);gb=np.maximum(dl['mids']['b'],dl['highs']['b'])
    audA=[10**(x/20)>VG for x in ga];audB=[10**(x/20)>VG for x in gb]
    ka=lambda i:int(round(cue['outgoing_bar']+i-s))-A['k0'];kb=lambda i:int(round(cue['incoming_bar']+i-s))-B['k0']
    s=int(s);r=dict(id=fid,dj=f['dj'])
    # exit: first bar after entry where outgoing falls inaudible (needs it audible before)
    ex=next((i for i in range(s+1,n) if audA[i-1] and not audA[i]),None)
    r['exit']=None
    if ex is not None and 0<=ka(ex)<len(actA):
        r['exit']=dict(i=ex-s,mid=mid(actA,ka(ex)))
    # incoming drops inside window
    sec_p=f"/workspace/mixes/src2/st/{acc[fid]['b']['yt']}.sections.json"
    r['drops']=[]
    if os.path.exists(sec_p):
        drops=[d[0] for d in json.load(open(sec_p)).get('drops',[])]
        for i in range(max(s-4,0),n):
            k=kb(i)+B['k0']
            if k in drops and 0<=kb(i)<len(actB):
                r['drops'].append(dict(i=i-s,b_mid=mid(actB,kb(i)),out_vocal_audible=bool(audA[i] and 0<=ka(i)<len(actA) and actA[ka(i)]),b_aud=audB[i]))
    rows.append(r)
ex=[r['exit']['mid'] for r in rows if r['exit']];dr=[d for r in rows for d in r['drops']]
out=dict(n_blends=len(rows),exit_n=len(ex),exit_mid_rate=float(np.mean(ex)) if ex else None,
 drop_n=len(dr),drop_out_vocal_audible_rate=float(np.mean([d['out_vocal_audible'] for d in dr])) if dr else None,
 drop_b_mid_phrase_rate=float(np.mean([d['b_mid'] for d in dr])) if dr else None,
 drop_audible_n=sum(d['b_aud'] for d in dr),
 drop_audible_out_vocal=float(np.mean([d['out_vocal_audible'] for d in dr if d['b_aud']])) if any(d['b_aud'] for d in dr) else None,rows=rows)
json.dump(out,open("pro_rate.json","w"),indent=1,default=lambda o:o.item() if hasattr(o,"item") else str(o));print({k:v for k,v in out.items() if k!='rows'})
