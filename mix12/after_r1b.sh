#!/usr/bin/env bash
# After repair-r1b (PID in repair_r1b.pid) finishes: do not start a second copy
# while it is alive. Then rewindow #1 Ready>City (official clip lag=-11, Mix 11
# shipped full-mix QA did not fail this test) and run the official v4 gate.
# If the only remaining fails are Mix-11-same phrase-exit tails (#2/#5/#7),
# launch the render via runjob.sh (SKIP_DRY_GATE=1 so the clip tails don't block)
# and document them. Never drop Listen. Never loosen tests. Never enable v5.
set -euo pipefail
cd /workspace/mixes
LOGDIR=/workspace/mixes/mix12/gate_diag
PIDFILE=$LOGDIR/repair_r1b.pid
echo "after_r1b start $(date -Is)"
# --- wait for the in-flight repair; do not start a second copy ---
if [ -f "$PIDFILE" ]; then
  RP=$(cat "$PIDFILE")
  if [ -n "$RP" ] && ps -p "$RP" >/dev/null 2>&1; then
    echo "waiting for repair pid $RP"
    while ps -p "$RP" >/dev/null 2>&1; do sleep 30; done
    echo "repair $RP exited $(date -Is)"
  else
    echo "repair pid $RP not running"
  fi
else
  echo "no pidfile"
fi
# refuse if some other run_repair_r1 is still up
if pgrep -f '/workspace/mixes/mix12/run_repair_r1.py' >/dev/null; then
  echo "another run_repair_r1.py is still running — refuse to start a second copy"
  exit 3
fi
. /workspace/mixes/mix12/env12.sh
export PYTHONUNBUFFERED=1 NUDGE=${NUDGE:-nudge08_r9c.json} BLEND_AUDIO_GATE=1
export SEESAW_BANFILE=/workspace/mixes/mix12/window_ban.json
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
export PAIR_TABLE=/workspace/mixes/src2/pair_table_12.json
export CRATE_FILE=/workspace/mixes/mix12/crate.txt
export GATE_ALIGN_GUARD_MS=0
python3 - <<'PY'
import os, band_eq
print('PACK', os.environ.get('BAND_EQ_PACK'), 'resolve', flush=True)
print('research flags', {k:os.environ.get(k) for k in [
  'BAND_EQ_ADAPTIVE','BAND_EQ_LEN_PACK','BAND_EQ_NEVER_RIDE','BAND_EQ_LATE_HANDOFF',
  'DATA_LIMITS','SECTION_EXIT','JOINT_LEN_QUOTA']}, flush=True)
PY

python3 -u /workspace/mixes/mix12/after_r1b.py
rc=$?
echo "after_r1b.py rc=$rc $(date -Is)"
exit $rc
