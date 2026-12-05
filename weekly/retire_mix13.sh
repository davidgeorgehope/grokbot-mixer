#!/usr/bin/env bash
# One-shot: once the Mix 13 chain (jobs/mix13_chain.sh) has finished and nothing uses mix13/ scripts for 10 minutes, delete the Mix 13 one-off
# scripts (git history is the backup; weekly/ replaces them) and snapshot to git. Data files (crate*.txt, titles.json, bans, window_ban) stay:
# the weekly AUTO crate and title lookup read them. Remaining Mix 13 stages, if any: bash weekly/visuals.sh 13 deliver/13; bash weekly/youtube.sh 13 deliver/13
set -uo pipefail
R=/workspace/mixes; quiet=0
while :; do
  if grep -q '^running' $R/jobs/mix13-chain.status 2>/dev/null || pgrep -f "mix13/|mix13_chain" >/dev/null; then quiet=0; else quiet=$((quiet+1)); fi
  [ $quiet -ge 10 ] && break
  sleep 60
done
cd $R && rm -f mix13/*.sh mix13/*.py jobs/mix13_chain.sh jobs/mix13_chain.lock jobs/mix13_chain.launch.lock && rm -f weekly/retire_mix13.sh
echo "$(date -Is) mix13 one-off scripts deleted"; ls mix13
bash /workspace/backup_mixer_to_git.sh
