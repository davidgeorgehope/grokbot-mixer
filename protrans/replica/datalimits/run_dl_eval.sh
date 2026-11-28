#!/usr/bin/env bash
# Arms (dev-27 + 18-pair fresh ukf), queued after sx-eval-1128 on the same slot rules (after 09:40 ET, no daily routine, render-mix11-d not running):
#   default engine : sxdl = SECTION_EXIT+DATA_LIMITS   (default and sx arms come from baselines / sx-eval-1128)
#   joint picker   : j0 = JOINT_PICKER, j1 = +SECTION_EXIT, j2 = +SECTION_EXIT+DATA_LIMITS
# Then compare_dl.py (per-engine ship-it numbers, usage vs pro for every arm).
set -uo pipefail
cd /workspace/mixes
free_slot(){ ! grep -q '^running' jobs/sx-eval-1128.status 2>/dev/null && ! grep -q '^running' jobs/render-mix11-d.status 2>/dev/null && ! pgrep -f "daily_round|daily_diag|run_daily" >/dev/null && [ "$(date +%H%M)" -ge "${DL_AFTER:-0940}" ]; }
while ! free_slot; do echo "waiting for slot (sx-eval-1128 first) $(date +%T)"; sleep 90; done
echo "slot free $(date)"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF
cd protrans/replica
ARM_DELTA='{"SECTION_EXIT":1,"DATA_LIMITS":1}' PFW=3 python3 measure_sx_1128.py dl1
ARM_DELTA='{"JOINT_PICKER":1}' PFW=3 python3 measure_sx_1128.py j0
ARM_DELTA='{"JOINT_PICKER":1,"SECTION_EXIT":1}' PFW=3 python3 measure_sx_1128.py j1
ARM_DELTA='{"JOINT_PICKER":1,"SECTION_EXIT":1,"DATA_LIMITS":1}' PFW=3 python3 measure_sx_1128.py j2
export EXTRA_SRC=/tmp/ridegate_fresh_src WORKERS=3
export ONLY="$(python3 -c 'import json; pp=json.load(open("/workspace/mixes/protrans/replica/nightly_1126_work/picker_1126_fresh.json"))["per_pair"]; print(",".join(p["id"] for p in pp))')"
rm -f gate_ckpt/n1128f_dl1.jsonl gate_ckpt/n1128f_j0.jsonl gate_ckpt/n1128f_j1.jsonl gate_ckpt/n1128f_j2.jsonl
python3 eval_gate.py 'n1128f_dl1={"SECTION_EXIT":1,"DATA_LIMITS":1}' 'n1128f_j0={"JOINT_PICKER":1}' 'n1128f_j1={"JOINT_PICKER":1,"SECTION_EXIT":1}' 'n1128f_j2={"JOINT_PICKER":1,"SECTION_EXIT":1,"DATA_LIMITS":1}'
python3 compare_dl.py
echo ALLDONE
