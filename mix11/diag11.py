#!/usr/bin/env python3
"""Mix 11: re-gate the failing transitions of mix11_a on their current windows (clip gate vs full-mix result)."""
import copy,json,os,sys,time
from pathlib import Path
HERE=Path('/workspace/mixes/src2'); sys.path.insert(0,str(HERE)); os.chdir(HERE)
import blend_gate as BG
GAIN=9.0; NUDGE='nudge08_r9c.json'
plan=json.load(open('plan_mix11_a.json'))
idxs=[int(x) for x in sys.argv[1].split(',')]
for i in idxs:
  lo=max(0,i-1);hi=min(len(plan),i+3)
  P=[copy.deepcopy(p) for p in plan[lo:hi]];P[0]['tech']='first'
  f=HERE/f'_bg_m11d{i}_plan.json';json.dump(P,open(f,'w'))
  t0=time.time();M=BG.dry_meta(str(f),f'm11d{i}')
  r=BG.gate_blend(M,i-lo,GAIN,NUDGE,use_cache=False,keep=False)
  print(i,plan[i]['id'],'>',plan[i+1]['id'],plan[i]['out_win'],'ok',r.get('ok'),[ (x['check'],x.get('msg','')[:150]) for x in (r.get('blend_fails') or [])],'mix_level',[x.get('check') for x in r.get('mix_level') or []],f'{time.time()-t0:.0f}s',flush=True)
  os.remove(f)
