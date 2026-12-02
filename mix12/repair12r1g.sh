#!/usr/bin/env bash
# Mix 12 r1g: same as r1f, but FORCE_AUDIO_IF_SHORT=1 so a short rewindow cannot
# count as all_ok without the lag/N1 audio gate. Never <60, never drop
# Listen/Lilies/Together, never late bass, never v5. la,96,80,48,16 is banned
# (proven N1 lag=-30 / planned-bar miss). If r1e.json is accepted, official v4
# gate via after_r1b.py, which may launch render-mix12e.
set -euo pipefail
cd /workspace/mixes
if pgrep -f 'mix12/run_repair_r1.*\.py' >/dev/null; then
  echo "another run_repair_r1 is still running — refuse to start a second copy"
  pgrep -af 'mix12/run_repair_r1' || true
  exit 3
fi
. /workspace/mixes/mix12/env12.sh
export PYTHONUNBUFFERED=1 NUDGE=${NUDGE:-nudge08_r9c.json} BLEND_AUDIO_GATE=1
export SEESAW_BANFILE=/workspace/mixes/mix12/window_ban.json
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
export PAIR_TABLE=/workspace/mixes/src2/pair_table_12.json
export CRATE_FILE=/workspace/mixes/mix12/crate.txt
export GATE_ALIGN_GUARD_MS=0
export PLAN_IN=${PLAN_IN:-/workspace/mixes/src2/plan_mix12_r1_p16.json}
export PLAN_OUT=${PLAN_OUT:-/workspace/mixes/src2/plan_mix12_r1e.json}
export REPAIR_BUDGET_S=${REPAIR_BUDGET_S:-5400}
export REPAIR_MAX_DRY=${REPAIR_MAX_DRY:-30}
export REPAIR_TAG=${REPAIR_TAG:-m12r1g}
export FORCE_AUDIO_IF_SHORT=1
export OMP_NUM_THREADS=1
avail=$(( $(awk '/MemAvailable:/ {print $2}' /proc/meminfo) / 1024 ))
W=$(( (avail - 3000) / 2500 ))
if [ "$W" -lt 1 ]; then W=1; elif [ "$W" -gt 2 ]; then W=2; fi
export PFW=$W NPAR=$W
echo "r1g start $(date -Is) MemAvailable=${avail}MB PFW=$W PACK=$BAND_EQ_PACK FORCE_AUDIO_IF_SHORT=1"
python3 -u /workspace/mixes/mix12/run_repair_r1g.py
rc=$?
echo "run_repair_r1g rc=$rc $(date -Is)"
if [ "$rc" -eq 0 ] && [ -f "$PLAN_OUT" ]; then
  export BASE_PLAN=$PLAN_OUT
  export RENDER_JOB=${RENDER_JOB:-render-mix12e}
  echo "accepted $PLAN_OUT; official gate via after_r1b.py BASE_PLAN=$BASE_PLAN"
  python3 -u /workspace/mixes/mix12/after_r1b.py
  rc=$?
  echo "after_r1b.py rc=$rc $(date -Is)"
fi
exit $rc
