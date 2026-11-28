#!/usr/bin/env python3
"""Mix 11 d2: re-render the failing blends of plan_mix11_d with keep=True so the clip audio/PNGs can be inspected."""
import copy,json,os,sys
HERE='/workspace/mixes/src2';sys.path.insert(0,HERE);os.chdir(HERE)
import blend_gate as BG
plan=json.load(open(sys.argv[1]));tag=sys.argv[2]
for i in [int(x) for x in sys.argv[3].split(',')]:
  lo=max(0,i-1);hi=min(len(plan),i+3);P=copy.deepcopy(plan[lo:hi]);P[0]['tech']='first'
  f=f'{HERE}/_bg_{tag}{i}_plan.json';json.dump(P,open(f,'w'))
  M=BG.dry_meta(f,f'{tag}{i}');r=BG.gate_blend(M,i-lo,9.0,'nudge08_r9c.json',use_cache=False,keep=True);os.remove(f)
  print(i,r['a'],r['b'],r['ok'],r['key'],[x['check'] for x in r['blend_fails']],flush=True)
