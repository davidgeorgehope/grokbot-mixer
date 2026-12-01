#!/usr/bin/env bash
# Repair real Mix 12 gate fails only. Source env12 (pack_v4). Do not clobber plan_mix12.json.
set -euo pipefail
cd /workspace/mixes/src2
. /workspace/mixes/mix12/env12.sh
export PYTHONUNBUFFERED=1
export NUDGE=${NUDGE:-nudge08_r9c.json} BLEND_AUDIO_GATE=1
export SEESAW_BANFILE=/workspace/mixes/mix12/window_ban.json
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
export PAIR_TABLE=/workspace/mixes/src2/pair_table_12.json
export CRATE_FILE=/workspace/mixes/mix12/crate.txt
# RAM-sized workers (same formula as the render job)
avail=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
W=$(( (avail - 3000) / 2500 )); [ "$W" -lt 1 ] && W=1; [ "$W" -gt 2 ] && W=2
export PFW=$W NPAR=$W OMP_NUM_THREADS=1
echo "PACK=$BAND_EQ_PACK PFW=$PFW NPAR=$NPAR MemAvailable=${avail}MB"
python3 -c "import os,band_eq; print('band_eq pack resolve', os.environ.get('BAND_EQ_PACK'), flush=True)"
exec python3 -u /workspace/mixes/mix12/run_repair_r1.py
