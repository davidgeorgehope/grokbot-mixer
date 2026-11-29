#!/usr/bin/env bash
set -uo pipefail
cd /workspace/mixes/protrans/replica
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF BAND_EQ BAND_EQ_OFF BAND_EQ_PICK JOINT_FALLBACK RIDEGATE_WIN
export EXTRA_SRC=/workspace/mixes/protrans/replica/nightly_1129_work/fresh_src WORKERS=2
export ONLY="$(python3 -c 'import json; print(",".join(json.load(open("nightly_1129_work/fresh_ids.json"))))')"
rm -f gate_ckpt/n1129f_jq.jsonl
export JOINT_LEN_QUOTA=1 JOINT_LEN_MAP=/workspace/mixes/protrans/replica/nightly_1129_work/lenmap_fresh.json
nice -n 5 python3 eval_gate.py 'n1129f_jq={"JOINT_PICKER":1,"JOINT_LEN_QUOTA":1}'
echo ALLDONE
