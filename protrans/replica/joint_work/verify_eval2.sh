#!/usr/bin/env bash
# 8-bar overuse fix, arms 2-3 (after joint-verify-eval-1128): lbv = length-balanced retrain + render-verify, lbpv = + refit length price.
# nice 19, 2 workers; waits for the vf arm so it never runs two eval renders at once.
cd /workspace/mixes
while grep -q '^running' jobs/joint-verify-eval-1128.status; do sleep 60; done
cd protrans/replica
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF JOINT_FALLBACK JOINT_VERIFY_OFF
ONLYIDS="$(python3 -c 'import json; pp=json.load(open("/workspace/mixes/protrans/replica/nightly_1126_work/picker_1126_fresh.json"))["per_pair"]; print(",".join(p["id"] for p in pp))')"
for arm in "lbv joint_pack_lb0" "lbpv joint_pack_lb"; do
  set -- $arm; tag=$1; pk=/workspace/mixes/protrans/replica/$2
  JOINT_PACK=$pk ARM_DELTA='{"JOINT_PICKER":1,"JOINT_VERIFY":1}' PFW=2 nice -n 19 python3 measure_sx_1128.py $tag
  rm -f gate_ckpt/n1128f_$tag.jsonl
  JOINT_PACK=$pk EXTRA_SRC=/tmp/ridegate_fresh_src WORKERS=2 ONLY="$ONLYIDS" nice -n 19 python3 eval_gate.py "n1128f_$tag={\"JOINT_PICKER\":1,\"JOINT_VERIFY\":1}"
done
python3 joint_work/verify_summary.py
