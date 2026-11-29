#!/usr/bin/env bash
set -uo pipefail; cd /workspace/mixes
ml_quiet(){ local f; f=$(ls -t jobs/*mix11ml*.status 2>/dev/null | head -1); [ -z "$f" ] && return 0; grep -q '^done' "$f" && [ $(( $(date +%s) - $(stat -c %Y "$f") )) -ge 900 ]; }
live(){ local l=${1%.status}.log; [ -f "$l" ] && [ $(( $(date +%s) - $(stat -c %Y "$l") )) -lt 1800 ]; }   # 'running' with a log touched in 30 min (box restores leave stale 'running')
busy(){ local f; for f in $(grep -l '^running' jobs/*.status); do [ "$f" = jobs/band-eq-v4-1129.status ] && continue; live "$f" && echo -n "$f "; done; }
free_slot(){ ml_quiet || return 1; [ -z "$(busy)" ] && ! pgrep -f "daily_round|daily_diag|run_daily" >/dev/null; }
while ! free_slot; do echo "waiting for render slot $(date +%T) (busy: $(busy); mix11ml quiet: $(ml_quiet && echo yes || echo no))"; sleep 90; done
echo "slot free $(date)"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 PFW=3
unset BAND_EQ BAND_EQ_OFF BAND_EQ_PICK RIDEGATE_WIN
python3 protrans/replica/band_eq/x32_arm.py z32off z32v3 z32v4 && echo ALLDONE
