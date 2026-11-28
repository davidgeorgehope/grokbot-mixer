#!/usr/bin/env bash
# 8-bar overuse fix, arm 1: render-verify chain on top of the no-fallback joint picker (vf = JOINT_PICKER + JOINT_VERIFY).
# nice 19, 2 workers (mix 11 has the render slot's priority); dev-27 then fresh 18.
cd /workspace/mixes/protrans/replica
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF JOINT_FALLBACK JOINT_VERIFY_OFF
ARM_DELTA='{"JOINT_PICKER":1,"JOINT_VERIFY":1}' PFW=2 nice -n 19 python3 measure_sx_1128.py vf
export EXTRA_SRC=/tmp/ridegate_fresh_src WORKERS=2
export ONLY="$(python3 -c 'import json; pp=json.load(open("/workspace/mixes/protrans/replica/nightly_1126_work/picker_1126_fresh.json"))["per_pair"]; print(",".join(p["id"] for p in pp))')"
rm -f gate_ckpt/n1128f_vf.jsonl
nice -n 19 python3 eval_gate.py 'n1128f_vf={"JOINT_PICKER":1,"JOINT_VERIFY":1}'
