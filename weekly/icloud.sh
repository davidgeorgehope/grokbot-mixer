#!/usr/bin/env bash
# usage: icloud.sh <N> <deliver_dir>  - 320k master + tracklist to iCloud "DJ Mixes" on the Mac. Unreachable Mac = exit 3 (retried), never "0 MB".
set -uo pipefail
N=$1 D=$2; R=/workspace/mixes; cd $R; . config.env
[ -f $D/.icloud ] && { echo "already in iCloud"; exit 0; }
free=$(bash weekly/mac_free.sh) || { echo "ICLOUD PENDING: Mac unreachable" | tee $D/icloud.state; exit 3; }
[ "$free" -ge 500 ] || { echo "ICLOUD BLOCKED: Mac data volume has ${free}MB free (<500MB)" | tee $D/icloud.state; exit 4; }
HOST="$TRAIN_HOST" bash src/sync_icloud.sh src2/mix$N.mp3 $D/mix${N}_tracklist.md $N "DJ Grok Bot - Mix $N" || { echo "ICLOUD FAILED (sync_icloud.sh)" | tee $D/icloud.state; exit 1; }
echo "ICLOUD OK $(date -Is)" | tee $D/icloud.state; date -Is > $D/.icloud
