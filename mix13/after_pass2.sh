#!/usr/bin/env bash
# One-shot (Mix 13, issue #66). Waits for the running chain to exit. If it stopped with search failed (repair pass 2 or its gate failed),
# applies the staged tail-test fix (src/patches/tail_shy/apply.sh), allows ONE more repair pass under the corrected test (new check code =
# new state, not a blind retry), sizes the repair budget so the render can start by ~03:30 ET, and relaunches via mix13_chain.sh launch (runjob, setsid nohup).
# If the chain finished search fine, does nothing (fix stays staged for promotion after Mix 13).
R=/workspace/mixes; M=$R/mix13; J=$R/jobs; S="python3 $M/status.py"; LOG=$J/mix13-after-pass2.log
exec >>$LOG 2>&1; echo "=== waiter start $(date -Is)"
while ! flock -n $J/mix13_chain.lock true; do sleep 60; done
st=$($S get search); echo "chain exited $(date -Is), search=$st"
[ "$st" = failed ] || { echo "search not failed - nothing to do"; exit 0; }
bash $R/src/patches/tail_shy/apply.sh apply || { echo "apply refused - NOT relaunching"; $S note after_pass2 "tail fix apply refused $(date -Is)"; exit 1; }
now=$(date +%s); dl=$(date -d 'today 03:15' +%s); [ $dl -lt $now ] && dl=$((now+900))
b=$(( dl-now-600 )); [ $b -gt 3600 ] && b=3600; [ $b -lt 900 ] && b=900
echo 1 > $M/repair_round.txt; rm -f $M/.gate_pass
$S note after_pass2 "pass 2 failed; applied tail fix #66 (TAIL_SHY_LEGACY=1 rolls back); one more repair pass budget ${b}s; relaunch $(date -Is)"
$S set search running mix13-search "re-gate under tail fix #66 then repair pass 2b"
cd $R && REPAIR_BUDGET_S=$b bash $J/mix13_chain.sh launch
echo "relaunched budget=$b $(date -Is)"
