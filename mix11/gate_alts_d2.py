#!/usr/bin/env python3
"""Mix 11 d3: audio-gate alternative exit/length windows of one pair of plan_mix11_d2.json (clip gate, same checks as the render). usage: gate_alts_d2.py IDX 'cand json list' [tag]"""
import copy,json,os,sys,time
HERE='/workspace/mixes/src2';sys.path.insert(0,HERE);os.chdir(HERE)
import blend_gate as BG
i=int(sys.argv[1]);CANDS=json.loads(sys.argv[2]);tag0=sys.argv[3] if len(sys.argv)>3 else 'ga'
PLAN=json.load(open(os.environ.get('GA_PLAN','plan_mix11_d3.json')));res=[]
for w in CANDS:
  P=copy.deepcopy(PLAN);P[i]['out_win']=w;lo=max(0,i-1);hi=min(len(P),i+3);L=copy.deepcopy(P[lo:hi]);L[0]['tech']='first'
  tag=f"{tag0}{i}_{w[0]}{w[1]}_{w[3]}_{w[4]}";f=f'{HERE}/_bg_{tag}_plan.json';json.dump(L,open(f,'w'))
  try:
    try:M=BG.dry_meta(f,tag)
    except Exception:  # the next pair's window depends on this one's length/cue: drop it, the full-plan gate re-checks the real neighbourhood
      json.dump(L[:-1],open(f,'w'));M=BG.dry_meta(f,tag)
    r=BG.gate_blend(M,i-lo,9.0,'nudge08_r9c.json',use_cache=True,keep=False)
    s=dict(window=w,ok=r.get('ok'),fails=sorted({x['check'] for x in r.get('blend_fails') or []}),msg=[x.get('msg','')[:120] for x in (r.get('blend_fails') or [])][:2])
  except Exception as e:s=dict(window=w,error=str(e)[:200])
  finally:
    if os.path.exists(f):os.remove(f)
  print(json.dumps(s),flush=True);res.append(s)
json.dump(res,open(f'/workspace/mixes/mix11/gate_alts_d2_{i}_{tag0}.json','w'),indent=1)
