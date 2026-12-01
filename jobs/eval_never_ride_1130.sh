#!/usr/bin/env bash
# 2026-11-30 midnight research: BAND_EQ_NEVER_RIDE vs live default, both engines, dev27+fresh18. Flag stays off by default.
set -uo pipefail
cd /workspace/mixes
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
W=$(( avail / 2500 )); [ "$W" -gt 3 ] && W=3; [ "$W" -lt 1 ] && W=1   # ~2.5 GB per render worker
echo "MemAvailable ${avail} MB -> PFW=$W"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 PFW=$W WORKERS=$W
[ -d /tmp/ridegate_fresh_src ] && export EXTRA_SRC=/tmp/ridegate_fresh_src
unset BAND_EQ_ADAPTIVE BAND_EQ_PACK BAND_EQ_OFF BAND_EQ_PICK BAND_EQ_NEVER_RIDE JOINT_FALLBACK RIDEGATE_WIN JOINT_PICKER_OFF JOINT_V24LB_OFF
python3 protrans/research_1130/eval_never_ride.py ${1:-all} || exit 3
find /tmp/protrans_bench -maxdepth 1 \( -name 'nride*' -o -name 'sx27_*' \) \( -name '*.wav' -o -name '*.mp3' -o -name '*.flac' -o -name '*.npy' \) -delete 2>/dev/null || true
echo ALLDONE
