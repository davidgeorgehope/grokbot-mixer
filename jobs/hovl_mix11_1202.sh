#!/usr/bin/env bash
set -uo pipefail
source /workspace/mixes/mix12/env12.sh
export NUDGE=nudge08_r9c.json BLEND_AUDIO_GATE=1 GATE_ALIGN_GUARD_MS=0 PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset BAND_EQ_HIGHS_OVL
nice -n 10 python3 /workspace/mixes/scratch/hovl_mix11/mix11_eval.py
