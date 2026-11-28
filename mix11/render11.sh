#!/usr/bin/env bash
# Mix 11: plan_mix11_a.json (search dry ALL OK). Render at gain 9.0; remaster 8.5 only if true peak is the last fail.
set -uo pipefail
export PYTHONUNBUFFERED=1
cd /workspace/mixes/src2
. /workspace/mixes/mix10/env10.sh
export CRATE_FILE=/workspace/mixes/mix10/crate_r5.txt PAIR_TABLE=pair_table_10r6.json
export NUDGE="${NUDGE:-nudge08_r9c.json}" BLEND_AUDIO_GATE=1
export PYTHONPATH="/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa"
bash /workspace/mixes/mix10/render10.sh plan_mix11_a.json mix11_a mix11_a.mp3 9.0
rc=$?; echo "render rc=$rc"
exit $rc
