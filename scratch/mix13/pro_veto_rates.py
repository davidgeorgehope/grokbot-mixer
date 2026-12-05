import json,glob,sys,os
sys.path.insert(0,'/workspace/mixes/protrans'); import pro_exclusions
ex=pro_exclusions.excluded_ids(force=True)
def sec_at(S,bar):
    for p in S.get('phases') or []:
        if p['start']<=bar<p['end']: return p['name']
    return None
n=nh=nl=0; holes=[]; rows=[]
for f in glob.glob('corpus_v2/features/*.json'):
    d=json.load(open(f))
    if d['id'] in ex or d.get('error'): continue
    pd=d.get('pro_decision') or {}; A=d['track_a']['sections']; B=d['track_b']['sections']
    if pd.get('outgoing_exit_bar') is None or d.get('overlap_bars') is None: continue
    bba=A.get('bass_by_section') or {}; bbb=B.get('bass_by_section') or {}
    s=sec_at(A,pd['outgoing_exit_bar']); 
    if not s or 'drop' not in bba or s not in bba: continue
    n+=1
    hole=bba['drop']['bass']-bba[s]['bass']
    insec=sec_at(B,pd['incoming_cue_bar']); already = insec=='drop'
    if hole>=7 and not already: nh+=1
    X=d['overlap_bars']; at=(B['drop1'] if B.get('drop1') is not None else 1e9)-pd['incoming_cue_bar']
    if (not already) and 0<=at<=X+2 and at>=X-2: nl+=1
    holes.append(hole); rows.append((d['id'],s,round(hole,1),insec))
print('pros',n,'open_lows_hole fires',nh,f'{nh/n:.0%}','late_in_bass fires',nl,f'{nl/n:.0%}')
import collections;print(collections.Counter(r[1] for r in rows).most_common())
print('hole>=7 by outgoing section',collections.Counter(r[1] for r in rows if r[2]>=7 and r[3]!='drop').most_common())
import numpy as np
na=[r[2] for r in rows if r[3]!='drop']
print('not-already pros',len(na),'hole p50 %.1f p90 %.1f p95 %.1f p99 %.1f'%tuple(np.percentile(na,[50,90,95,99])))
