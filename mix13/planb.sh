#!/usr/bin/env bash
# Mix 13 plan B (06:37 ET): runs alongside mix13-fast's repair and never touches plan_mix13.json or .gate_pass.
# Crate minus grid-suspect tracks (Together 3f-X, In The Night -n50, Around Me luB7) plus bans on the s6 gate fails. Output: src2/plan_mix13_s7.json and mix13/gate_s7.json.
set -uo pipefail
M=/workspace/mixes/mix13
export CRATE_FILE=$M/crate_ok_b.txt BANS_FILE=bans_b.txt NO_CP=1
SEARCH_MIN=61 bash $M/search13p.sh 7 || { echo "planb min61 infeasible, retry 60"; SEARCH_MIN=60 bash $M/search13p.sh 7 || { echo "planb search infeasible"; exit 1; }; }
( . $M/env13.sh; PFW=$(workers) python3 $M/gateX.py /workspace/mixes/src2/plan_mix13_s7.json $M/gate_s7.json planb7 )
