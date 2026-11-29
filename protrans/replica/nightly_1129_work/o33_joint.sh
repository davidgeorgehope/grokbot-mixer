#!/usr/bin/env bash
set -uo pipefail
cd /workspace/mixes/src2
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset JOINT_LEN_QUOTA JOINT_LEN_MAP JOINT_LEN_DUMP JOINT_FALLBACK JOINT_PICKER_OFF BAND_EQ RIDEGATE_WIN
nice -n 5 python3 ../protrans/eval_cohort.py n29oj_1129 /tmp/rules_n29oj.json
echo ALLDONE
