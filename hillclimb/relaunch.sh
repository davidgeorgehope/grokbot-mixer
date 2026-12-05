#!/usr/bin/env bash
# Idempotent: restart the runner from results/state.json if it is dead or stalled (>45 min without a state write).
cd "$(dirname "$0")"; R=results
[ -f $R/DONE ] && { echo "done; nothing to relaunch"; exit 0; }
[ -f $R/PAUSE ] && { echo "paused ($(cat $R/PAUSE)); not relaunching"; exit 0; }
pid=$(cat $R/runner.pid 2>/dev/null)
if [ -n "$pid" ] && grep -q runner.py /proc/$pid/cmdline 2>/dev/null; then
  age=$(( ($(date +%s) - $(stat -c %Y $R/state.json)) / 60 ))
  if [ "$age" -lt 45 ]; then echo "runner alive (pid $pid, state ${age} min old); nothing to do"; exit 0; fi
  echo "runner stalled ${age} min; killing pid $pid"; kill -- -$(ps -o pgid= $pid | tr -d ' ') 2>/dev/null || kill $pid; sleep 3
fi
n=$(ls ../jobs/hillclimb-run2*.status 2>/dev/null | wc -l)   # run2 = fresh climb after the #80 fix (run1 archived)
name=hillclimb-run2; [ "$n" -gt 0 ] && name=hillclimb-run2-r$n
cd /workspace/mixes && setsid nohup jobs/runjob.sh $name python3 hillclimb/runner.py >/dev/null 2>&1 < /dev/null &
sleep 5; echo "relaunched as jobs/$name (pid $(cat hillclimb/$R/runner.pid 2>/dev/null))"
