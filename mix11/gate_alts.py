#!/usr/bin/env python3
"""Mix 11: gate alternative windows for one failing pair of plan_mix11_a.json. usage: gate_alts.py A B 'cand json list'"""
import copy,json,os,sys,time
from pathlib import Path
HERE=Path('/workspace/mixes/src2');sys.path.insert(0,str(HERE));os.chdir(HERE)
import blend_gate as BG
A,B=sys.argv[1:3];CANDS=json.loads(sys.argv[3])
PLAN=json.load(open(HERE/'plan_mix11_a.json'))
ids=[p['id'] for p in PLAN];i=[k for k in range(len(ids)-1) if ids[k]==A and ids[k+1]==B][0]
i+=0  # plan index of incoming-is-i+1; out_win lives on the outgoing step? see plan: out_win on step i for blend i->i+1
out=Path(f'/workspace/mixes/mix11/gate_alts_{A[:5]}.json');res=[]
for w in CANDS:
  P=copy.deepcopy(PLAN);P[i]['out_win']=w
  lo=max(0,i-1);hi=min(len(P),i+3);L=copy.deepcopy(P[lo:hi]);L[0]['tech']='first'
  tag=f"m11_{A[:4]}_{w[0]}{w[1]}_{w[3]}_{w[4]}";f=HERE/f'_bg_{tag}_plan.json';json.dump(L,open(f,'w'))
  try:
    M=BG.dry_meta(str(f),tag);r=BG.gate_blend(M,i-lo,9.0,'nudge08_r9c.json',use_cache=True,keep=False)
    s=dict(window=w,ok=r.get('ok'),fails=sorted({x['check'] for x in r.get('blend_fails') or []}),msg=[x.get('msg','')[:160] for x in (r.get('blend_fails') or [])][:2])
  except BaseException as e: s=dict(window=w,ok=False,error=f'{type(e).__name__}: {e}'[:300])
  finally:
    try:os.remove(f)
    except FileNotFoundError:pass
  print(s,flush=True);res.append(s);json.dump(res,open(out,'w'),indent=1)
