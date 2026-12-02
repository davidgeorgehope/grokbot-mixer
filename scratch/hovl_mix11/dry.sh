#!/usr/bin/env bash
# dry metas of the Mix 11 v4 plan with BAND_EQ_HIGHS_OVL off/on (no audio render of the full mix)
set -uo pipefail
source /workspace/mixes/mix12/env12.sh
export NUDGE=nudge08_r9c.json BLEND_AUDIO_GATE=1 GATE_ALIGN_GUARD_MS=0 PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
cd /workspace/mixes/src2
unset BAND_EQ_HIGHS_OVL; python3 mix_simple.py --plan /workspace/mixes/scratch/hovl_mix11/plan_mix11v4.json --out _bg_m11hovl_off --dry > /workspace/mixes/scratch/hovl_mix11/dry_off.log 2>&1 &
BAND_EQ_HIGHS_OVL=1 python3 mix_simple.py --plan /workspace/mixes/scratch/hovl_mix11/plan_mix11v4.json --out _bg_m11hovl_on --dry > /workspace/mixes/scratch/hovl_mix11/dry_on.log 2>&1
wait
