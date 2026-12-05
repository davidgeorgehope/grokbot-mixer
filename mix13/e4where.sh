#!/usr/bin/env bash
cd /workspace/mixes/src2; . ../mix13/env13.sh; export OMP_NUM_THREADS=1
python3 - "$@" <<'P'
import json,sys,glob,os;sys.path.insert(0,'.')
import plan_search as PS, numpy as np
fs=sorted(glob.glob('_ps_m13r59c*.json'),key=os.path.getmtime)[-2:]+['plan_mix13_r59b_cur.json']
for f in fs:
  P=json.load(open(f));r=PS.dry(P,'e4w'+os.path.basename(f)[:12])
  print(f,len(P),r.get('len_min'),'fails',[k for k,v in (r.get('tests') or {}).items() if not v],'E4runs',(r.get('pred') or {}).get('E4') if isinstance(r.get('pred'),dict) else r.get('E4'),flush=True)
  print('  keys',list(r)[:20])
P
