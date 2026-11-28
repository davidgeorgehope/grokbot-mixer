"""Pro exit-shape rates from corpus_v2 features (no hand thresholds except named section definitions).
For every accepted pro transition: where did the outgoing track's blend START relative to ITS OWN sections,
and how long was the overlap. Output: rates used to weight the section-exit planner option."""
import json, glob, os, collections, numpy as np
F='/workspace/mixes/protrans/corpus_v2/features/*.json'
rows=[]
for p in glob.glob(F):
    d=json.load(open(p))
    if d.get('error') or not d.get('pro_decision') or not (d.get('track_a') or {}).get('sections'): continue
    rows.append(d)
print('pairs with sections',len(rows))
out=[]
for d in rows:
    s=d['track_a']['sections']; pd=d['pro_decision']; n=s['n_bars']; ex=pd['outgoing_exit_bar']
    if ex is None: continue
    drops=s.get('drops') or []
    ov=d.get('overlap_bars'); lo=(d.get('real_blend') or {}).get('longest_overlap_bars')
    bd=s.get('breakdown'); outro=s.get('outro_start') or n; nd=len(drops)
    # exit start vs structure
    in_last_drop = bool(drops) and ex>=drops[-1][0]-1
    pre_bd = nd>=2 and bd is not None and ex < bd+1 and ex>=drops[0][0]+8   # leaves inside drop 1, a breakdown + 2nd drop still unplayed
    in_bd = nd>=2 and bd is not None and bd<=ex<drops[1][0]
    out.append(dict(id=d['id'],dj=d['dj'],n=n,ex=ex,frac=ex/n,to_outro=outro-ex,nd=nd,bd=bd,drop2=drops[1][0] if nd>=2 else None,
        pre_bd=pre_bd,in_bd=in_bd,in_last_drop=in_last_drop,sect=pd.get('outgoing_section'),ov=ov,lo=lo,
        into_sec=pd.get('outgoing_bars_into_section')))
import pandas as pd_
df=pd_.DataFrame(out)
df.to_json('pro_exit_rows.json',orient='records')
two=df[df.nd>=2]
res=dict(n_pairs=len(df),n_two_drop=len(two),
  pre_breakdown_rate_among_2drop=float(two.pre_bd.mean()),
  pre_breakdown_rate_all=float(df.pre_bd.mean()),
  in_breakdown_rate_among_2drop=float(two.in_bd.mean()),
  exit_frac_quantiles=df.frac.quantile([.05,.1,.25,.5,.75,.9]).round(3).to_dict(),
  to_outro_quantiles=df.to_outro.quantile([.05,.1,.25,.5,.75]).round(1).to_dict(),
  exit_before_half=float((df.frac<0.5).mean()),
  by_sect=df.sect.value_counts(normalize=True).round(3).to_dict(),
  overlap_quantiles=df.ov.dropna().quantile([.05,.1,.25,.5,.75,.9]).round(1).to_dict(),
  longest_overlap_quantiles=df.lo.dropna().quantile([.05,.1,.25,.5,.75,.9]).round(1).to_dict())
for thr in (2,4,8): res[f'cut_rate_longest_overlap_lt_{thr}']=float((df.lo.dropna()<thr).mean())
# by dj (do pros differ?)
res['pre_bd_by_dj']={k:round(float(v),3) for k,v in two.groupby('dj').pre_bd.mean().items() if (two.dj==k).sum()>=15}
json.dump(res,open('pro_exit_rates.json','w'),indent=1); print(json.dumps(res,indent=1))
