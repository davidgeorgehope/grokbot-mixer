#!/usr/bin/env bash
# Candidate BAND_EQ pack_v5_adaptive vs live pack_v4+in-bass, both engines, dev27+fresh18.
# Flag stays off by default. Cleans temp audio after scoring.
set -uo pipefail
cd /workspace/mixes
ml_quiet(){ local f; f=$(ls -t jobs/*mix11ml*.status 2>/dev/null | head -1); [ -z "$f" ] && return 0; grep -q '^done' "$f" && [ $(( $(date +%s) - $(stat -c %Y "$f") )) -ge 900 ]; }
live(){ local l=${1%.status}.log; [ -f "$l" ] && [ $(( $(date +%s) - $(stat -c %Y "$l") )) -lt 1800 ]; }
busy(){ local f; for f in $(grep -l '^running' jobs/*.status 2>/dev/null); do
  [ "$f" = jobs/eval-beq-v5a-1129.status ] && continue
  live "$f" && echo -n "$f "
done; }
free_slot(){ ml_quiet || return 1; [ -z "$(busy)" ] && ! pgrep -f "daily_round|daily_diag|run_daily" >/dev/null; }
while ! free_slot; do echo "waiting for render slot $(date +%T) (busy: $(busy))"; sleep 90; done
echo "slot free $(date)"
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
# ~2.5 GB per render worker on this 15 GB box
W=$(( avail / 2500 ))
[ "$W" -gt 2 ] && W=2
[ "$W" -lt 1 ] && W=1
echo "MemAvailable ${avail} MB -> PFW=$W"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 PFW=$W WORKERS=$W
[ -d /tmp/ridegate_fresh_src ] && export EXTRA_SRC=/tmp/ridegate_fresh_src
unset BAND_EQ_ADAPTIVE BAND_EQ_PACK BAND_EQ_OFF BAND_EQ_PICK JOINT_FALLBACK RIDEGATE_WIN JOINT_PICKER_OFF JOINT_V24LB_OFF
python3 protrans/replica/band_eq/eval_v5_adaptive_1129.py smoke || exit 2
python3 protrans/replica/band_eq/eval_v5_adaptive_1129.py all || exit 3
find /tmp/protrans_bench -maxdepth 1 \( -name 'beqv5a*' -o -name 'sx27_*' \) \( -name '*.wav' -o -name '*.mp3' -o -name '*.flac' -o -name '*.m4a' -o -name '*.npy' \) -delete 2>/dev/null || true
echo ALLDONE
