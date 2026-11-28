#!/usr/bin/env bash
# Mix 11 d2: repair the 3 blends plan_mix11_d failed in the pre-render audio gate (6 beat lag 11 ms, 12 N1/planned-bar, 23 outgoing tail drop). Crate excludes Memory Lane + 3cOEsXf-ic0. No thresholds changed.
set -euo pipefail
cd /workspace/mixes/src2
. ../mix10/env10.sh
export CRATE_FILE=/workspace/mixes/mix11/crate_d2.txt PAIR_TABLE=pair_table_10r6.json NUDGE=nudge08_r9c.json BLEND_AUDIO_GATE=1
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
exec python3 -u repair.py --plan plan_mix11_d.json --out plan_mix11_d2.json --budget-s 1700 --culprit "MoYkYkoeb84>5196v8VY1LI:beat_aligned,NaY3x3GRDF4>9HglCFlxxuY:N1,q_IuTV23x7Q>5gFutO20uKA:tail"
