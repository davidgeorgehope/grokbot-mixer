#!/usr/bin/env bash
# Finish the fresh-18 arms that the box OOM killed (dl-eval-1128 pool died at 10:2x ET): j1 (6 left), j2, then the SECTION_EXIT-only arm.
# One worker, lowest priority, so the Mix 11 repair keeps the box. eval_gate resumes from gate_ckpt (done ids skipped).
set -uo pipefail
cd /workspace/mixes/protrans/replica
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 EXTRA_SRC=/tmp/ridegate_fresh_src WORKERS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF
export ONLY="$(python3 -c 'import json; pp=json.load(open("/workspace/mixes/protrans/replica/nightly_1126_work/picker_1126_fresh.json"))["per_pair"]; print(",".join(p["id"] for p in pp))')"
nice -n 19 python3 eval_gate.py 'n1128f_j1={"JOINT_PICKER":1,"SECTION_EXIT":1}' 'n1128f_j2={"JOINT_PICKER":1,"SECTION_EXIT":1,"DATA_LIMITS":1}' 'n1128f_sx_r1={"SECTION_EXIT":1}'
echo FRESHDONE
