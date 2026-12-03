#!/usr/bin/env bash
# 2026-12-03 research: LOWS_STAB (energy-stability window re-pick, separate script, off by default) dev27 default + joint
set -uo pipefail
cd /workspace/mixes
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
W=$(( (avail - 3000) / 2500 )); [ "$W" -gt 2 ] && W=2; [ "$W" -lt 1 ] && W=1
echo "MemAvailable ${avail} MB -> PFW=$W"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 PFW=$W WORKERS=$W
[ -d /tmp/ridegate_fresh_src ] && export EXTRA_SRC=/tmp/ridegate_fresh_src
unset BAND_EQ_ADAPTIVE BAND_EQ_PACK BAND_EQ_OFF BAND_EQ_PICK BAND_EQ_NEVER_RIDE BAND_EQ_LATE_HANDOFF BAND_EQ_LEN_PACK BAND_EQ_HIGHS_OVL RIDEGATE_WIN JOINT_PICKER_OFF JOINT_V24LB_OFF BASS_ENTRY_SHIFT
nice -n 10 python3 protrans/research_1203/lows_stab.py d || exit 3
nice -n 10 python3 protrans/research_1203/lows_stab.py j || exit 4
find /tmp/protrans_bench -maxdepth 1 -name 'lst_*' -delete 2>/dev/null || true
echo ALLDONE
