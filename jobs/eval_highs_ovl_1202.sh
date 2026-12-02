#!/usr/bin/env bash
# 2026-12-02 issue #61: BAND_EQ_HIGHS_OVL vs live pack_v4, both engines, dev27+fresh18 (render-only, 12-02 base windows). Flag off by default.
set -uo pipefail
cd /workspace/mixes
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
W=$(( (avail - 3000) / 2500 )); [ "$W" -gt 2 ] && W=2; [ "$W" -lt 1 ] && W=1
echo "MemAvailable ${avail} MB -> PFW=$W"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 PFW=$W WORKERS=$W
[ -d /tmp/ridegate_fresh_src ] && export EXTRA_SRC=/tmp/ridegate_fresh_src
unset BAND_EQ_ADAPTIVE BAND_EQ_PACK BAND_EQ_OFF BAND_EQ_PICK BAND_EQ_NEVER_RIDE BAND_EQ_LATE_HANDOFF BAND_EQ_LEN_PACK BAND_EQ_HIGHS_OVL BAND_EQ_HIGHS_OVL_OFF JOINT_FALLBACK RIDEGATE_WIN JOINT_PICKER_OFF JOINT_V24LB_OFF BASS_ENTRY_SHIFT
E=protrans/research_1202/drum_density/eval_highs_ovl.py
nice -n 10 python3 $E smoke && nice -n 10 python3 $E all || exit 3
find /tmp/protrans_bench -maxdepth 1 -name 'hovl*' \( -name '*.wav' -o -name '*.mp3' -o -name '*.flac' -o -name '*.npy' \) -delete 2>/dev/null || true
echo ALLDONE
