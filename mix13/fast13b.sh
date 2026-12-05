#!/usr/bin/env bash
# Mix 13 incremental repair loop (03:30 ET). Each round: gate plan_mix13.json under the live env + corrected tests; pass -> .gate_pass + chain launch
# (render/tests/deliver). Fail -> repair13.sh; a partial repair's plan (resolved blends passed the clip gate, >=60 min enforced by MIN_LEN) is adopted so
# progress is kept, and the next round repairs only what is left. Hard stop 05:00 ET (render+tests+deliver ~60 min -> audio by ~06:15).
set -uo pipefail
R=/workspace/mixes; M=$R/mix13; J=$R/jobs; S="python3 $M/status.py"; cd $R; rm -f $M/.gate_pass
gate(){ ( . $M/env13.sh; PFW=$(workers) python3 $M/gate13.py ); }
len(){ python3 -c "
import json,sys;sys.path.insert(0,'$R/src2');d=json.load(open('$R/src2/plan_mix13_rep.json'));print(len(d))"; }
for rnd in 1 2 3 4; do
  $S set search running mix13-fast "incremental repair round $rnd"
  echo "=== round $rnd gate $(date -Is)"
  if gate; then touch $M/.gate_pass; echo "GATE PASS $(date -Is) - launching chain"; bash $J/mix13_chain.sh launch; exit 0; fi
  [ $? = 2 ] || { $S set search failed mix13-fast "gate crash"; exit 1; }
  left=$(( $(date -d 'today 05:00' +%s) - $(date +%s) - 480 )); [ $left -lt 300 ] && { $S set search failed mix13-fast "05:00 hard stop - no passing plan"; echo "HARD STOP $(date -Is)"; exit 1; }
  b=$left; [ $b -gt 1800 ] && b=1800
  echo "=== round $rnd repair budget ${b}s $(date -Is)"
  REPAIR_BUDGET_S=$b bash $M/repair13.sh; rc=$?
  if [ $rc != 0 ] && [ -s $R/src2/plan_mix13_rep.json ] && [ $R/src2/plan_mix13_rep.json -nt $R/src2/plan_mix13_prerepair.json ]; then
    echo "partial repair: adopting plan_mix13_rep.json ($(len) tracks) for the next round"; cp $R/src2/plan_mix13_rep.json $R/src2/plan_mix13.json
  fi
done
$S set search failed mix13-fast "4 incremental rounds without a pass"; exit 1
