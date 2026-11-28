#!/usr/bin/env bash
# Mix 11 d3: plan_mix11_d2 still fails q_IuTV23x7Q>5gFutO20uKA (outgoing tail drop). Repair with (early exit before a breakdown, usage-capped at the pro rate). No thresholds changed.
set -euo pipefail
cd /workspace/mixes/src2
. ../mix10/env10.sh
export CRATE_FILE=/workspace/mixes/mix11/crate_d2.txt PAIR_TABLE=pair_table_10r6.json NUDGE=nudge08_r9c.json BLEND_AUDIO_GATE=1
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
exec python3 -u repair.py --plan plan_mix11_d3.json --out plan_mix11_d4.json --budget-s 1500 --tag rp4 --culprit "MoYkYkoeb84>5196v8VY1LI:beat_aligned,NaY3x3GRDF4>9HglCFlxxuY:bassgap"
