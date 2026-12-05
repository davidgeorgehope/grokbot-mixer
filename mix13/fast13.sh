#!/usr/bin/env bash
# Mix 13 late fast path (02:55 ET): fresh search with only the 3 real bans and >=61 min margin, gate under the live env + corrected tests;
# if the gate fails, one time-boxed repair (ends by ~03:40) + gate. On a pass: .gate_pass and hand render/tests/deliver to mix13_chain.sh.
set -uo pipefail
R=/workspace/mixes; M=$R/mix13; J=$R/jobs; S="python3 $M/status.py"
cd $R; rm -f $M/.gate_pass
$S set search running mix13-fast "fresh search (3 real bans, min 61) + gate under corrected tests"
gate(){ ( . $M/env13.sh; PFW=$(workers) python3 $M/gate13.py ); }
SEARCH_MIN=61 bash $M/search13.sh 5 || { echo "search min61 infeasible, retry min 60"; SEARCH_MIN=60 bash $M/search13.sh 5 || { $S set search failed mix13-fast "search infeasible"; exit 1; }; }
if gate; then touch $M/.gate_pass; else
  rc=$?; [ $rc = 2 ] || { $S set search failed mix13-fast "gate crash rc=$rc"; exit 1; }
  b=$(( $(date -d 'today 03:40' +%s) - $(date +%s) - 480 )); [ $b -lt 600 ] && b=600
  echo "gate failed; time-boxed repair budget ${b}s $(date -Is)"
  REPAIR_BUDGET_S=$b bash $M/repair13.sh || { $S set search failed mix13-fast "repair did not resolve - NEEDS RCA"; exit 1; }
  gate && touch $M/.gate_pass || { $S set search failed mix13-fast "gate after repair failed - NEEDS RCA"; exit 1; }
fi
echo "GATE PASS $(date -Is) - launching chain for render/tests/deliver"
bash $J/mix13_chain.sh launch
