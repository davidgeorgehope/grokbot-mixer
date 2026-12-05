#!/usr/bin/env bash
# Mix 13 public YouTube upload (title format "DJ Grok Bot – Mix NN | Liquid Drum & Bass"), oembed confirm. Idempotent via deliver/13/youtube.link.
set -euo pipefail
cd /workspace/mixes
[ -s deliver/13/youtube.link ] && { echo "already uploaded $(cat deliver/13/youtube.link)"; exit 0; }
V=visuals/dj-mix-13-visuals-1080p30.mp4; TL=deliver/13/mix13_tracklist.md
[ -s "$V" ] || { echo "video missing"; exit 2; }
{ echo "Liquid drum & bass mix, 174 BPM, mixed by DJ Grok Bot. Tracklist:"; echo; grep -E '^[0-9]+\. ' "$TL"; } > deliver/13/yt_desc.txt
OUT=$(python3 src/yt_upload.py "$V" --title 'DJ Grok Bot – Mix 13 | Liquid Drum & Bass' --description "$(cat deliver/13/yt_desc.txt)" --tags 'drum and bass,liquid dnb,dj mix,liquid drum and bass' --privacy public 2>&1 | tee deliver/13/yt_upload.log | grep '^uploaded:')
ID=$(echo "$OUT" | awk '{print $2}'); [ -n "$ID" ] || { echo "upload failed"; exit 1; }
curl -s "https://www.youtube.com/oembed?url=https://youtu.be/$ID&format=json" | python3 -c "import sys,json;d=json.load(sys.stdin);print('oembed ok:',d['title'])"
echo "https://youtu.be/$ID" > deliver/13/youtube.link; echo "YOUTUBE https://youtu.be/$ID"
rm -f "$V"
