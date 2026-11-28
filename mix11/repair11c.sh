#!/usr/bin/env bash
# Mix 11 repair round 2: plan_b (L1 + 2 beat-lag fixes done) still holds the Memory Lane > Lilies blend, now flagged by the fixed entry_cliff proxy.
set -euo pipefail
cd /workspace/mixes/src2
. ../mix10/env10.sh
export CRATE_FILE=/workspace/mixes/mix10/crate_r5.txt PAIR_TABLE=pair_table_10r6.json NUDGE=nudge08_r9c.json BLEND_AUDIO_GATE=1
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
exec python3 -u repair.py --plan plan_mix11_b.json --out plan_mix11_c.json --budget-s 1200 --culprit "cb2sbJ-ii-I>j9AuFRpLk7U:entry_cliff"
