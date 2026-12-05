#!/usr/bin/env bash
# usage (via run_env.sh): tests.sh <N> <deliver_dir>  -> <deliver_dir>/qa_result.json. exit 0 clean / 1 fails (the driver decides: back to the ladder, or ship loudly)
set -uo pipefail
N=$1 D=$2; cd /workspace/mixes/src2
[ "${WK_ENV:-}" = live-v1 ] || { echo "tests: live env not loaded"; exit 2; }
NAME=mix$N; mkdir -p guard_$NAME
python3 ../src/guardrails.py --name $NAME --mp3 $NAME.mp3 --nudge $NUDGE --png 2>&1 | grep -vE "Warning|m=np"; G=${PIPESTATUS[0]}
MIX_NAME=$NAME MIX_MP3=$NAME.mp3 MIX_WAV=/workspace/mixes/src2/${NAME}_master.wav python3 -m pytest -q -p no:cacheprovider ../src/tests ../src/build_qa > guard_$NAME/pytest.log 2>&1; P=$?
tail -25 guard_$NAME/pytest.log
python3 cue_report.py ${NAME}_meta.json --json guard_$NAME/pro_likeness.json || true
python3 /workspace/mixes/weekly/qa_result.py "$NAME" "$G" "$P" "$D/qa_result.json"
