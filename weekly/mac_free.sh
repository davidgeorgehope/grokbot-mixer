#!/usr/bin/env bash
# Free MB on the Mac's data volume. Exit 3 (and no number) when the Mac is unreachable: an ssh failure is NOT "0 MB free".
# (Mix 13: `ssh ... || echo 0` turned a dead box network link (box replaced) into "Mac free space 0MB" and skipped iCloud.)
. /workspace/mixes/config.env
v=$(ssh -o BatchMode=yes -o ConnectTimeout=20 "$TRAIN_HOST" "df -m /System/Volumes/Data | awk 'NR==2{print \$4}'" 2>/dev/null) || { echo "mac_free: ssh $TRAIN_HOST failed" >&2; exit 3; }
[[ "$v" =~ ^[0-9]+$ ]] || { echo "mac_free: unparseable df output '$v'" >&2; exit 3; }
echo "$v"
