#!/usr/bin/env bash
cd /workspace/mixes/src2; . ../mix13/env13.sh; export OMP_NUM_THREADS=1 CRATE_FILE=/workspace/mixes/mix13/crate_ok.txt SEESAW_BANFILE=/workspace/mixes/mix13/window_ban.json
python3 - <<'P'
import json,sys,glob,os;sys.path.insert(0,'.')
import plan_search as PS
for f in [sorted(glob.glob(g),key=os.path.getmtime)[-1] for g in ('_ps_swa*.json','_ps_swd*.json')]:
  P=json.load(open(f));r=PS.dry(P,'e4x'+f[4:9])
  t=0;print(f,r.get('len_min'),'E4',r.get('E4'),flush=True)
P
