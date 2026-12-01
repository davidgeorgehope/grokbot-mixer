#!/usr/bin/env bash
# Repair remaining Mix 12 real gate fails (#9 tail, #16 late-in_bass).
# Starts from plan_mix12_r1_p12.json (#12 bassgap already rewindowed).
# Source env12 (pack_v4). Do not clobber plan_mix12.json.
set -euo pipefail
cd /workspace/mixes/src2
. /workspace/mixes/mix12/env12.sh
export PYTHONUNBUFFERED=1
export NUDGE=${NUDGE:-nudge08_r9c.json} BLEND_AUDIO_GATE=1
export SEESAW_BANFILE=/workspace/mixes/mix12/window_ban.json
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
export PAIR_TABLE=/workspace/mixes/src2/pair_table_12.json
export CRATE_FILE=/workspace/mixes/mix12/crate.txt
export PLAN_IN=${PLAN_IN:-/workspace/mixes/src2/plan_mix12_r1_p12.json}
export REPAIR_BUDGET_S=${REPAIR_BUDGET_S:-5400}
export REPAIR_MAX_DRY=${REPAIR_MAX_DRY:-40}
avail=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
W=$(( (avail - 3000) / 2500 )); [ "$W" -lt 1 ] && W=1; [ "$W" -gt 2 ] && W=2
export PFW=$W NPAR=$W OMP_NUM_THREADS=1
echo "PACK=$BAND_EQ_PACK PFW=$PFW NPAR=$NPAR MemAvailable=${avail}MB PLAN_IN=$PLAN_IN"
python3 -c "import os,band_eq; print('band_eq pack resolve', os.environ.get('BAND_EQ_PACK'), flush=True)"
exec python3 -u /workspace/mixes/mix12/run_repair_r1.py
