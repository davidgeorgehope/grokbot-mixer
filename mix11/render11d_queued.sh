#!/usr/bin/env bash
# Queue Mix 11 plan d behind the ~9 AM ET daily blind-test render, then run render11d.sh.
# Goes when: it is past 09:00 and no daily-1128* job is running and daily/log.jsonl was touched after 09:00 (daily finished),
# or at the hard cap 09:35 ET regardless.
cd /workspace/mixes
cap=$(date -d "today 09:35" +%s); start=$(date -d "today 09:00" +%s)
while :; do
  now=$(date +%s)
  if [ $now -ge $cap ]; then echo "cap reached $(date +%T), starting"; break; fi
  if [ $now -ge $start ]; then
    if ls jobs/daily-1128*.status >/dev/null 2>&1 && grep -q '^running' jobs/daily-1128*.status 2>/dev/null; then :
    elif [ "$(stat -c %Y daily/log.jsonl)" -ge $start ] && ! pgrep -f "mix_simple.py|daily_" >/dev/null; then echo "daily finished $(date +%T), starting"; break; fi
  fi
  echo "waiting for daily $(date +%T)"; sleep 60
done
exec bash mix11/render11d.sh "$@"
