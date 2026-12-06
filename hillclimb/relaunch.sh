#!/usr/bin/env bash
# Idempotent: restart the runner from results/state.json if it is dead or stalled. Stall = no live worker (local or remote) AND no runner
# heartbeat for STALL_MIN monotonic minutes, where STALL_MIN = max(90, per-seed budget + 30) read from budget.json. CLOCK_MONOTONIC is used
# on both sides (runner.beat() writes it): the box wall clock steps by tens of minutes and used to fake stalls (2026-12-06).
cd "$(dirname "$0")"; R=results
[ -f $R/DONE ] && { echo "done; nothing to relaunch"; exit 0; }
[ -f $R/PAUSE ] && { echo "paused ($(cat $R/PAUSE)); not relaunching"; exit 0; }
pid=$(cat $R/runner.pid 2>/dev/null)
if [ -n "$pid" ] && grep -q runner.py /proc/$pid/cmdline 2>/dev/null; then
  if pgrep -f 'worker.py .*/hillclimb/results/cands/' >/dev/null 2>&1 || pgrep -f 'hc/mixes/hillclimb && timeout' >/dev/null 2>&1; then
    echo "runner alive (pid $pid, workers running); nothing to do"; exit 0
  fi
  read -r age stall < <(python3 - <<'PY'
import json, time
b = json.load(open('budget.json')); r = b.get('rungs'); budget = max(r) if r else b['seed_budget_min']
stall = max(90, budget + 30)
try:
    h = json.load(open('results/heartbeat')); boot = open('/proc/sys/kernel/random/boot_id').read().strip()
    age = (time.monotonic() - h['mono']) / 60 if h.get('boot') == boot else 10 ** 6
except Exception:
    age = 10 ** 6
print(int(age), stall)
PY
)
  if [ "$age" -lt "$stall" ]; then echo "runner alive (pid $pid, heartbeat ${age} min old < ${stall}); nothing to do"; exit 0; fi
  echo "runner stalled: no worker, heartbeat ${age} min (> ${stall}); killing pid $pid"; kill -- -$(ps -o pgid= $pid | tr -d ' ') 2>/dev/null || kill $pid; sleep 3
fi
n=$(ls ../jobs/hillclimb-run3*.status 2>/dev/null | wc -l)   # run3 = restart t830u (60-min monotonic budget, promoted two-tower start)
name=hillclimb-run3; [ "$n" -gt 0 ] && name=hillclimb-run3-r$n
# setsid -f always forks so this script is not the climb's parent and cannot wait on it.
# Plain `setsid ... &` leaves runjob as a child; bash then blocks in wait and hangs the hourly watch.
cd /workspace/mixes || exit 1
setsid -f nohup jobs/runjob.sh "$name" python3 hillclimb/runner.py >/dev/null 2>&1 < /dev/null
sleep 5
echo "relaunched as jobs/$name (pid $(cat hillclimb/$R/runner.pid 2>/dev/null))"
