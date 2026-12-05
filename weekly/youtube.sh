#!/usr/bin/env bash
# usage: youtube.sh <N> <deliver_dir>  - public upload "DJ Grok Bot – Mix NN | Liquid Drum & Bass", oembed confirm. Idempotent via youtube.link.
set -euo pipefail
N=$1 D=$2; cd /workspace/mixes
[ -s $D/youtube.link ] && { echo "already uploaded $(cat $D/youtube.link)"; exit 0; }
V=visuals/dj-mix-$N-visuals-1080p30.mp4; TL=$D/mix${N}_tracklist.md
[ -s "$V" ] || { echo "video missing"; exit 2; }
{ echo "Liquid drum & bass mix, 174 BPM, mixed by DJ Grok Bot. Tracklist:"; echo; grep -E '^[0-9]+\. ' "$TL"; } > $D/yt_desc.txt
OUT=$(python3 src/yt_upload.py "$V" --title "DJ Grok Bot – Mix $N | Liquid Drum & Bass" --description "$(cat $D/yt_desc.txt)" --tags 'drum and bass,liquid dnb,dj mix,liquid drum and bass' --privacy public 2>&1 | tee $D/yt_upload.log | grep '^uploaded:')
ID=$(echo "$OUT" | awk '{print $2}'); [ -n "$ID" ] || { echo "upload failed"; exit 1; }
curl -s "https://www.youtube.com/oembed?url=https://youtu.be/$ID&format=json" | python3 -c "import sys,json;d=json.load(sys.stdin);print('oembed ok:',d['title'])"
echo "https://youtu.be/$ID" > $D/youtube.link; echo "YOUTUBE https://youtu.be/$ID"
rm -f "$V"
