#!/usr/bin/env bash
# 08:40 ET: serial real-audio gate (two parallel gates raced on shared clip files -> 'clip loudness unreadable'), then chain. swe (60.69) first, swf (59.61) fallback.
set -uo pipefail
R=/workspace/mixes; M=$R/mix13; J=$R/jobs; cd $R/src2; . $M/env13.sh
for T in swe swf; do
  [ -s plan_mix13_$T.json ] || continue
  if PFW=$(workers) python3 $M/gateX.py $R/src2/plan_mix13_$T.json $M/gate_${T}2.json g13${T}2; then
    echo "GATE PASS $T $(date -Is)"; cp plan_mix13_$T.json plan_mix13.json; touch $M/.gate_pass
    python3 $M/status.py set search done mix13-gl "gate pass $T (55-min floor per the listener 08:34)"; cd $R && exec bash $J/mix13_chain.sh launch
  fi
done
exit 2
