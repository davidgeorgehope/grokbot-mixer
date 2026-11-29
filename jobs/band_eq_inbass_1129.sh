#!/usr/bin/env bash
# BAND_EQ v4 + incoming-bass-timed cut eval (2026-11-29): dev27+fresh18, 16+32 bars, default+joint.
set -uo pipefail
cd /workspace/mixes
ml_quiet(){ local f; f=$(ls -t jobs/*mix11ml*.status 2>/dev/null | head -1); [ -z "$f" ] && return 0; grep -q '^done' "$f" && [ $(( $(date +%s) - $(stat -c %Y "$f") )) -ge 900 ]; }
live(){ local l=${1%.status}.log; [ -f "$l" ] && [ $(( $(date +%s) - $(stat -c %Y "$l") )) -lt 1800 ]; }
busy(){ local f; for f in $(grep -l '^running' jobs/*.status 2>/dev/null); do [ "$f" = jobs/band-eq-inbass-1129.status ] && continue; live "$f" && echo -n "$f "; done; }
free_slot(){ ml_quiet || return 1; [ -z "$(busy)" ] && ! pgrep -f "daily_round|daily_diag|run_daily" >/dev/null; }
while ! free_slot; do echo "waiting for render slot $(date +%T) (busy: $(busy); mix11ml quiet: $(ml_quiet && echo yes || echo no))"; sleep 90; done
echo "slot free $(date)"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 PFW=2 WORKERS=2
export EXTRA_SRC=/tmp/ridegate_fresh_src
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF BAND_EQ BAND_EQ_OFF BAND_EQ_PICK JOINT_FALLBACK RIDEGATE_WIN
# smoke one pair at 16 and 32 before burning the slot
python3 protrans/replica/band_eq/eval_inbass_1129.py smoke || exit 2
python3 protrans/replica/band_eq/eval_inbass_1129.py all || exit 3
# paired dev comparisons (reuse existing off / old v4)
python3 protrans/replica/band_eq/paired.py sx_b0 d16v4ib
python3 protrans/replica/band_eq/paired.py sx_j0b j16v4ib
python3 protrans/replica/band_eq/paired.py z32off z32v4ib
python3 protrans/replica/band_eq/paired.py z32v4 z32v4ib
python3 protrans/replica/band_eq/paired.py z32joff z32j4ib
echo ALLDONE
