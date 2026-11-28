#!/usr/bin/env bash
# Mix 11 repair round 3: Memory Lane's own mid-track breakdown (bars 128-144) cannot be blended over nor exposed solo
# (RCA: N1 -7.2 dB at e=160; E4/drums_only for every other exit). Re-pick the slot (Memory Lane out) around plan_b.
set -euo pipefail
cd /workspace/mixes/src2
. ../mix10/env10.sh
export CRATE_FILE=/workspace/mixes/mix10/crate_r5.txt PAIR_TABLE=pair_table_10r6.json NUDGE=nudge08_r9c.json BLEND_AUDIO_GATE=1
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
exec python3 -u repair.py --plan plan_mix11_b.json --out plan_mix11_c.json --budget-s 1500 --culprit "N4mzOUMNsuI>cb2sbJ-ii-I:entry_cliff,cb2sbJ-ii-I>j9AuFRpLk7U:entry_cliff"
