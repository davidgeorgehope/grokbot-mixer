#!/usr/bin/env bash
# Fresh18-only rerun of the JOINT_V24LB render+hard-check eval (issue #47 / #24).
# Does not redo dev27. Off-by-default flag; does not promote the pack.
# Cleans temp audio after scoring.
set -uo pipefail
cd /workspace/mixes
ml_quiet(){ local f; f=$(ls -t jobs/*mix11ml*.status 2>/dev/null | head -1); [ -z "$f" ] && return 0; grep -q '^done' "$f" && [ $(( $(date +%s) - $(stat -c %Y "$f") )) -ge 900 ]; }
live(){ local l=${1%.status}.log; [ -f "$l" ] && [ $(( $(date +%s) - $(stat -c %Y "$l") )) -lt 1800 ]; }
busy(){ local f; for f in $(grep -l '^running' jobs/*.status 2>/dev/null); do
  case "$f" in
    jobs/eval-v24lb-fresh18-1129.status|jobs/eval-v24lb-1129.status) continue ;;
  esac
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
unset JOINT_PACK JOINT_V24LB_OFF JOINT_PICKER_OFF BAND_EQ_OFF BAND_EQ_PICK JOINT_FALLBACK RIDEGATE_WIN
# Gate: refuse to start if official fresh18 still cannot resolve (issue #47).
python3 - << 'PY' || exit 2
import os, sys
os.environ.pop('EXTRA_SRC', None)
sys.path[:0] = ['/workspace/mixes/protrans/replica']
from eval_v24lb_1129 import _fresh_recs
recs = _fresh_recs()
print(f'fresh18 recs {len(recs)} (need 18)', flush=True)
if len(recs) != 18:
    raise SystemExit(f'expected 18 official fresh recs, got {len(recs)}')
PY
python3 protrans/replica/eval_v24lb_1129.py fresh18 || exit 3
find /tmp/protrans_bench -maxdepth 1 \( -name 'v24lb*' -o -name 'sx27_*' \) \( -name '*.wav' -o -name '*.mp3' -o -name '*.flac' -o -name '*.m4a' -o -name '*.npy' \) -delete 2>/dev/null || true
echo ALLDONE
