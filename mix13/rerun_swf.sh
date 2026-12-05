#!/usr/bin/env bash
set -uo pipefail
R=/workspace/mixes; M=$R/mix13; J=$R/jobs; cd $R/src2; . $M/env13.sh
export CRATE_FILE=$M/crate_ok.txt SEESAW_BANFILE=$M/window_ban.json OMP_NUM_THREADS=1
PFW=$(workers) python3 $M/gateX.py $R/src2/plan_mix13_swf.json $M/gate_swf.json g13swf2 || exit 2
cp plan_mix13_swf.json plan_mix13.json; touch $M/.gate_pass; cd $R && bash $J/mix13_chain.sh launch
