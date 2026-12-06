#!/usr/bin/env bash
# DJ-49 hourly watch (one command for the routine): climb runner, post-climb port job, Mix 14 driver. Idempotent; prints one status block.
cd /workspace/mixes
echo "== $(date '+%a %H:%M %Z')"
echo "-- climb (hillclimb-run3*):  $(timeout 45 bash hillclimb/relaunch.sh 2>&1 | tail -1)"
echo "   $(tail -1 $(ls -t jobs/hillclimb-run3*.log 2>/dev/null | head -1) 2>/dev/null | cut -c1-200)"
echo "-- post-climb (hc2-post):     $(timeout 45 bash hillclimb_post/relaunch.sh 2>&1 | tail -1)"
echo "   $(tail -1 jobs/hc2-post.log 2>/dev/null | cut -c1-200)"
python3 weekly/wk.py ensure >/dev/null 2>&1; python3 weekly/wk.py watchdog >/dev/null 2>&1
echo "-- Mix 14 (weekly14 driver; wk.py daemon watchdog):"
python3 weekly/wk.py status 14 2>&1 | head -12
