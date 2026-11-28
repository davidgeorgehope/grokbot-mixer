#!/usr/bin/env bash
# Mix 11 YouTube: public upload of the turntable video with the tracklist in the description, then an oembed check. Run after jobs/turntable-mix11 is done.
set -euo pipefail
cd /workspace/mixes
V=visuals/dj-mix-11-visuals-1080p30.mp4; TL=deliver/11/dj-mix-11-tracklist.md
[ -s "$V" ] || { echo "video missing"; exit 2; }
python3 - <<'PY'
d=int(round(float(__import__('subprocess').check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0','visuals/dj-mix-11-visuals-1080p30.mp4']).decode())))
a=int(round(float(__import__('subprocess').check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0','deliver/11/dj-mix-11-128k.mp3']).decode())))
assert abs(d-a)<=3,(d,a);print('video/audio duration ok',d,a)
PY
grep -E '^ *[0-9]+\. ' "$TL" | sed 's/ *\[[0-9]*[AB]\]//' > /tmp/yt_desc11.txt
{ echo "Liquid drum & bass mix, 174 BPM. Tracklist:"; echo; cat /tmp/yt_desc11.txt; } > /tmp/yt_desc11_full.txt
OUT=$(python3 src/yt_upload.py "$V" --title 'DJ Grok Bot – Mix 11 | Liquid Drum & Bass' --description "$(cat /tmp/yt_desc11_full.txt)" --tags 'drum and bass,liquid dnb,dj mix,liquid drum and bass' --privacy public 2>&1 | tee /tmp/yt_upload11.log | grep '^uploaded:')
ID=$(echo "$OUT" | awk '{print $2}')
curl -s "https://www.youtube.com/oembed?url=https://youtu.be/$ID&format=json" | python3 -c "import sys,json;d=json.load(sys.stdin);print('oembed ok:',d['title'])"
echo "YOUTUBE https://youtu.be/$ID"
