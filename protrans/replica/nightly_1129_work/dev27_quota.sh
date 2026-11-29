#!/usr/bin/env bash
set -uo pipefail
cd /workspace/mixes/protrans/replica
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF BAND_EQ BAND_EQ_OFF BAND_EQ_PICK JOINT_FALLBACK JOINT_LEN_DUMP
export JOINT_LEN_QUOTA=1 JOINT_LEN_MAP=/workspace/mixes/protrans/replica/nightly_1129_work/lenmap_dev27.json
ARM_DELTA='{"JOINT_PICKER":1,"JOINT_LEN_QUOTA":1}' PFW=3 nice -n 5 python3 measure_sx_n29.py n29jq
echo ALLDONE
