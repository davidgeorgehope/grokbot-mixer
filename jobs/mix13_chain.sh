#!/usr/bin/env bash
# Mix 13 resumable driver. Safe to relaunch any time (the hourly watch does):
#   bash /workspace/mixes/jobs/mix13_chain.sh launch   -> if no chain is alive, starts `runjob.sh mix13-chain ... run` detached (webhook on finish/failure)
#   bash /workspace/mixes/jobs/mix13_chain.sh run      -> (internal) runs every stage not yet done in deliver/13/STATUS.json
# Stages: tracklist fetch search(search13 + real-audio gate13, re-search with failing pairs banned, max 4 rounds) render tests deliver_audio backup visuals youtube.
# A stage that has failed twice is not retried blindly: the chain stops with NEEDS RCA (standing rule). Audio never waits on visuals/YouTube.
set -uo pipefail
R=/workspace/mixes; M=$R/mix13; J=$R/jobs; S="python3 $M/status.py"
mode=${1:-launch}
if [ "$mode" = launch ]; then
  # 2026-12-05: the fast path (mix13/fast13.sh, job mix13-fast) owns search+gate; it launches the chain itself after .gate_pass
  if cat $J/mix13-fast.status $J/mix13-fast2.status $J/mix13-rep60.status $J/mix13-r59a.status $J/mix13-r59b.status $J/mix13-r59c.status $J/mix13-swc.status $J/mix13-swa.status $J/mix13-swb.status $J/mix13-swd.status $J/mix13-swe.status $J/mix13-swf.status $J/mix13-gl.status 2>/dev/null | grep -q "^running" && [ ! -f $M/.gate_pass ]; then echo "mix13-fast is running search/gate - not launching (it launches the chain on gate pass)"; exit 0; fi
  exec 8>$J/mix13_chain.launch.lock; flock -n 8 || { echo "another launch in progress"; exit 0; }
  if ! flock -n $J/mix13_chain.lock true; then echo "mix13 chain already running ($(cat $J/mix13-chain.status 2>/dev/null))"; exit 0; fi
  if python3 -c "import json,sys;d=json.load(open('$R/deliver/13/STATUS.json'));sys.exit(0 if all(v['state'] in('done','skipped') for v in d['stages'].values()) else 1)" 2>/dev/null; then echo "mix13 all stages done"; exit 0; fi
  cd $R; setsid nohup bash $J/runjob.sh mix13-chain bash $J/mix13_chain.sh run </dev/null >/dev/null 2>&1 &
  sleep 5; echo "launched mix13 chain: $(cat $J/mix13-chain.status 2>/dev/null)"; exit 0
fi
exec 9>$J/mix13_chain.lock; flock -n 9 || { echo "chain already running"; exit 0; }
cd $R; $S init
echo "=== mix13 chain run $(date -Is) MemAvailable=$(( $(awk '/MemAvailable:/ {print $2}' /proc/meminfo)/1024 ))MB"
attempts() { python3 -c "import json;d=json.load(open('$R/deliver/13/STATUS.json'));print(d['notes'].get('attempts_$1','0'))"; }
stage() {  # stage <name> <job> <cmd...>  -> 0 done / 1 failed
  local st=$1 job=$2; shift 2
  [ "$($S get $st)" = done ] && { echo "[$st] already done"; return 0; }
  local a; a=$(attempts $st); if [ "$a" -ge 2 ] && [ "$($S get $st)" = failed ]; then echo "[$st] failed $a times: NEEDS RCA, not retrying blindly"; $S set $st failed "$job" "failed $a times - NEEDS RCA (no blind retry)"; return 1; fi
  $S note attempts_$st $((a+1)); $S set $st running "$job"
  echo "running $(date -Is)" > $J/$job.status; echo "[$st] start $(date -Is) job=$job"
  "$@" > $J/$job.log 2>&1; local rc=$?
  if [ $rc = 0 ]; then echo "done rc=0 $(date -Is)" > $J/$job.status; $S set $st done "$job"; echo "[$st] done $(date -Is)"; return 0; fi
  echo "failed rc=$rc $(date -Is)" > $J/$job.status; $S set $st failed "$job" "rc=$rc see jobs/$job.log"; echo "[$st] FAILED rc=$rc"; tail -20 $J/$job.log; return 1
}
fail() { echo "CHAIN STOP: $*"; $S note chain_stop "$* $(date -Is)"; exit 1; }
[ "$($S get tracklist)" = done ] || $S set tracklist done "" "crate mix13/crate.txt (47 tracks); final order is picked by the search stage"
stage fetch mix13-fetch bash $M/fetch13.sh || fail fetch
# search + real-audio gate, re-search with gate-failing pairs banned
if [ "$($S get search)" != done ]; then
  $S set search running mix13-search
  rnd=$(cat $M/round.txt 2>/dev/null || echo 0)
  while :; do
    if [ -f $M/.gate_pass ] && [ -s $R/src2/plan_mix13.json ]; then break; fi
    # once a plan has been through search, repair its gate-failed blends in place (Mix 12 method) instead of more blind re-search rounds
    if [ $rnd -ge 4 ] && [ -s $M/last_gate.json ] && [ -s $R/src2/plan_mix13.json ]; then
      rp=$(cat $M/repair_round.txt 2>/dev/null || echo 0); rp=$((rp+1))
      [ $rp -gt 2 ] && { $S set search failed mix13-repair "search rounds + 2 repair passes failed - NEEDS RCA (mix13/last_gate.json)"; fail "repair exhausted"; }
      # re-gate the current plan first (check/env changes since the last gate, e.g. GATE_ALIGN_GUARD_MS=0): only blends that still fail are repaired
      pg=mix13-gate-pre$((rp)); echo "running $(date -Is)" > $J/$pg.status; echo "[search] re-gate before repair pass $rp $(date -Is)"
      ( . $M/env13.sh; PFW=$(workers) python3 $M/gate13.py ) > $J/$pg.log 2>&1; prc=$?
      if [ $prc = 0 ]; then echo "done rc=0 $(date -Is)" > $J/$pg.status; touch $M/.gate_pass; break; fi
      echo "failed rc=$prc $(date -Is)" > $J/$pg.status; tail -3 $J/$pg.log
      [ $prc = 2 ] || { $S set search failed $pg "gate crashed rc=$prc"; fail "gate crash"; }
      echo $rp > $M/repair_round.txt; job=mix13-repair-$rp
      echo "running $(date -Is)" > $J/$job.status; $S set search running $job "repairing gate-failed blends (pass $rp)"; echo "[search] repair pass $rp $(date -Is)"
      if bash $M/repair13.sh > $J/$job.log 2>&1; then echo "done rc=0 $(date -Is)" > $J/$job.status; else echo "failed rc=1 $(date -Is)" > $J/$job.status; tail -20 $J/$job.log; $S set search failed $job "repair pass $rp did not resolve every culprit - NEEDS RCA"; fail "repair failed"; fi
      gj=mix13-gate-rep$rp; echo "running $(date -Is)" > $J/$gj.status
      ( . $M/env13.sh; PFW=$(workers) python3 $M/gate13.py ) > $J/$gj.log 2>&1; grc=$?
      if [ $grc = 0 ]; then echo "done rc=0 $(date -Is)" > $J/$gj.status; touch $M/.gate_pass; break; fi
      echo "failed rc=$grc $(date -Is)" > $J/$gj.status; tail -5 $J/$gj.log; continue
    fi
    rnd=$((rnd+1)); [ $rnd -gt 4 ] && { $S set search failed mix13-search "4 search+gate rounds failed - NEEDS RCA (see mix13/bans.txt)"; fail "search rounds exhausted"; }
    echo $rnd > $M/round.txt; job=mix13-search-r$rnd
    echo "running $(date -Is)" > $J/$job.status; echo "[search] round $rnd $(date -Is)"
    if ! bash $M/search13.sh $rnd > $J/$job.log 2>&1; then echo "failed rc=1 $(date -Is)" > $J/$job.status; $S set search failed $job "search infeasible round $rnd - NEEDS RCA"; tail -30 $J/$job.log; fail "search infeasible"; fi
    echo "done rc=0 $(date -Is)" > $J/$job.status
    gj=mix13-gate-r$rnd; echo "running $(date -Is)" > $J/$gj.status
    ( . $M/env13.sh; PFW=$(workers) python3 $M/gate13.py ) > $J/$gj.log 2>&1; grc=$?
    if [ $grc = 0 ]; then echo "done rc=0 $(date -Is)" > $J/$gj.status; touch $M/.gate_pass; break; fi
    echo "failed rc=$grc $(date -Is)" > $J/$gj.status; tail -5 $J/$gj.log
    [ $grc = 2 ] || { $S set search failed $gj "gate crashed rc=$grc"; fail "gate crash"; }
    $S set search running $gj "round $rnd gate failed; banned pairs, re-searching"
  done
  $S set search done mix13-search-r$rnd "plan src2/plan_mix13.json, round $rnd, gate pass"
fi
stage render mix13-render bash $M/render13.sh || fail render
stage tests mix13-tests bash $M/tests13.sh || fail "tests (guardrails/pytest) - see deliver/13/qa_result.json"
qa=$(python3 -c "import json;d=json.load(open('$R/deliver/13/qa_result.json'));print(d['known_nonmix'])"); [ "$qa" != "[]" ] && $S note known_nonmix_failure "joint_v24lb token test $qa failed - known non-mix failure, not exempted in code, noted here"
stage deliver_audio mix13-deliver bash $M/deliver13.sh || fail deliver_audio
$S note icloud "$(cat $R/deliver/13/icloud.state 2>/dev/null)"; $S note drive_link "$(cat $R/deliver/13/drive.link 2>/dev/null)"
rc=0
stage backup mix13-backup bash /workspace/backup_mixer_to_git.sh || rc=1
stage visuals mix13-visuals bash $M/visuals13.sh || rc=1
[ "$($S get visuals)" = done ] && { stage youtube mix13-youtube bash $M/youtube13.sh || rc=1; }
# scratch cleanup (sources/plans/meta/guard data stay; big wavs go)
# (not cleanup_after_build.sh: it deletes every st/*.wav while the nightly/research jobs may be using them)
[ "$($S get deliver_audio)" = done ] && rm -f $R/src2/mix13_raw.wav
[ "$($S get visuals)" = done ] && rm -f $R/src2/mix13_master.wav
echo "=== mix13 chain end $(date -Is) rc=$rc"; $S show | python3 -c "import json,sys;d=json.load(sys.stdin);print({k:v['state'] for k,v in d['stages'].items()},d['notes'])"
exit $rc
