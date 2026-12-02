#!/usr/bin/env bash
# 2026-12-02 midnight research: BASS_ENTRY_SHIFT vs live default, both engines, dev27+fresh18. Flag stays off by default.
set -uo pipefail
cd /workspace/mixes
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
W=$(( avail / 3000 )); [ "$W" -gt 2 ] && W=2; [ "$W" -lt 1 ] && W=1   # ~2.5-3 GB per render worker; Mix 12 job keeps priority
echo "MemAvailable ${avail} MB -> PFW=$W"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 PFW=$W WORKERS=$W
[ -d /tmp/ridegate_fresh_src ] && export EXTRA_SRC=/tmp/ridegate_fresh_src
unset BAND_EQ_ADAPTIVE BAND_EQ_PACK BAND_EQ_OFF BAND_EQ_PICK BAND_EQ_NEVER_RIDE BAND_EQ_LATE_HANDOFF BAND_EQ_LEN_PACK JOINT_FALLBACK RIDEGATE_WIN JOINT_PICKER_OFF JOINT_V24LB_OFF BASS_ENTRY_SHIFT
MODE=${1:-all}
if [ "$MODE" = smoke ]; then nice -n 10 python3 protrans/research_1202/eval_bass_entry.py smoke || exit 3
else nice -n 10 python3 protrans/research_1202/eval_bass_entry.py smoke && nice -n 10 python3 protrans/research_1202/eval_bass_entry.py all || exit 3; fi
find /tmp/protrans_bench -maxdepth 1 \( -name 'bentry*' -o -name 'sx27_*' \) \( -name '*.wav' -o -name '*.mp3' -o -name '*.flac' -o -name '*.npy' \) -delete 2>/dev/null || true
echo ALLDONE
