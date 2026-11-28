#!/usr/bin/env bash
# SECTION_EXIT flag eval: dev-27 then the 18-pair fresh ukf mix, vs the current default. Waits for the render slot
# (daily routine ~9 AM ET, render-mix11-d). Run: bash jobs/runjob.sh sx-eval-1128 bash <this file>
set -uo pipefail
cd /workspace/mixes
free_slot(){ ! grep -q '^running' jobs/render-mix11-d.status 2>/dev/null && ! pgrep -f "daily_round|daily_diag|run_daily" >/dev/null && [ "$(date +%H%M)" -ge "${SX_AFTER:-0940}" ]; }
while ! free_slot; do echo "waiting for render slot $(date +%T)"; sleep 90; done
echo "slot free $(date)"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF
cd protrans/replica
PFW=3 python3 measure_sx_1128.py r1
export EXTRA_SRC=/tmp/ridegate_fresh_src WORKERS=3
export ONLY="$(python3 -c 'import json; pp=json.load(open("/workspace/mixes/protrans/replica/nightly_1126_work/picker_1126_fresh.json"))["per_pair"]; print(",".join(p["id"] for p in pp))')"
rm -f gate_ckpt/n1128f_sx_r1.jsonl
python3 eval_gate.py 'n1128f_sx_r1={"SECTION_EXIT":1}'
python3 compare_sx.py
echo ALLDONE
