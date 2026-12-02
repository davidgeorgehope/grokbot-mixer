#!/usr/bin/env bash
# Mix 12 r1i: resume of r1h (see run_repair_r1i.py), re-exit #7 Deeper > Sweet Lies from the accepted plan_mix12_r1e.json (written to plan_mix12_r1i.json only).
# r1e's Deeper exit ['n',144,None,16,16] is banned in mix12/window_ban.json. Same env as r1g: FORCE_AUDIO_IF_SHORT=1,
# GATE_ALIGN_GUARD_MS=0, BLEND_AUDIO_GATE=1, SEESAW_BANFILE, pack_v4 (never v5, SECTION_EXIT off). Never <60.
# If r1i.json is accepted: official v4 gate ONLY (mix12/gate_only_r1i.py). No render is launched from here.
# Launch: setsid nohup bash jobs/runjob.sh mix12-r1i bash mix12/repair12r1i.sh </dev/null >/dev/null 2>&1 &
set -uo pipefail
cd /workspace/mixes
others=$(pgrep -af 'mix12/(run_repair_r1.*\.py|render12\.sh|remaster12.*\.sh|after_r1b\.py|gate_only_r1i\.py)|runjob\.sh (render-mix12|remaster-mix12|mix12-r1[a-h])' | grep -v "pgrep" || true)
if [ -n "$others" ]; then
  echo "another mix12 repair/render/remaster/runjob is alive — refuse to start"
  echo "$others"
  exit 3
fi
. /workspace/mixes/mix12/env12.sh
export PYTHONUNBUFFERED=1 NUDGE=${NUDGE:-nudge08_r9c.json} BLEND_AUDIO_GATE=1
export SEESAW_BANFILE=/workspace/mixes/mix12/window_ban.json
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
export PAIR_TABLE=/workspace/mixes/src2/pair_table_12.json
export CRATE_FILE=/workspace/mixes/mix12/crate.txt
export GATE_ALIGN_GUARD_MS=0
export PLAN_IN=/workspace/mixes/src2/plan_mix12_r1e.json
export PLAN_OUT=/workspace/mixes/src2/plan_mix12_r1i.json
export REPAIR_BUDGET_S=${REPAIR_BUDGET_S:-14400}
export REPAIR_MAX_DRY=${REPAIR_MAX_DRY:-50}
export REPAIR_TAG=${REPAIR_TAG:-m12r1i}
export FORCE_AUDIO_IF_SHORT=1
export OMP_NUM_THREADS=1
avail=$(( $(awk '/MemAvailable:/ {print $2}' /proc/meminfo) / 1024 ))
W=$(( (avail - 3000) / 2500 ))
if [ "$W" -lt 1 ]; then W=1; elif [ "$W" -gt 2 ]; then W=2; fi
export PFW=$W NPAR=$W
echo "r1i start $(date -Is) MemAvailable=${avail}MB PFW=$W PACK=$BAND_EQ_PACK FORCE_AUDIO_IF_SHORT=1 SECTION_EXIT=${SECTION_EXIT:-unset}"
python3 -u /workspace/mixes/mix12/run_repair_r1i.py
rc=$?
echo "run_repair_r1i rc=$rc $(date -Is)"
if [ "$rc" -eq 0 ] && [ -f "$PLAN_OUT" ]; then
  export BASE_PLAN=$PLAN_OUT
  echo "accepted $PLAN_OUT; official v4 gate ONLY (no render)"
  python3 -u /workspace/mixes/mix12/gate_only_r1i.py
  rc=$?
  echo "gate_only_r1i rc=$rc $(date -Is)"
fi
exit $rc
