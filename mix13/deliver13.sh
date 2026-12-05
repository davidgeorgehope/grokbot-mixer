#!/usr/bin/env bash
# Mix 13 audio delivery: tracklist, 128k MP3 -> Drive "DJ Mixes Archive" (previous "DJ Grok Bot - Mix 12.mp3" moved to Drive trash so only the latest stays),
# 320k master + tracklist -> iCloud "DJ Mixes" via src/sync_icloud.sh (needs space on the Mac; checked first). Idempotent markers in deliver/13/.
set -uo pipefail
. /workspace/mixes/config.env  # TRAIN_HOST (the home Mac ssh alias)
R=/workspace/mixes; D=$R/deliver/13; cd $R
TITLE="DJ Grok Bot - Mix 13"; TL=$D/mix13_tracklist.md; K128=$D/mix13-128k.mp3
python3 - <<'PY' || exit 1
import json
M=json.load(open('/workspace/mixes/src2/mix13_meta.json')); T=json.load(open('/workspace/mixes/mix13/titles.json')); B=M['bar_sec']
fmt=lambda s:f"{int(s)//60}:{int(s)%60:02d}"
order=[(M['plan'][0]['id'],0.0)]+[(t['b'],t['start_bar']*B) for t in M['trans']]
L=[f"DJ Grok Bot - Mix 13 (liquid drum & bass, {fmt(M['len_sec'])})",""]+[f"{i:02d}. {fmt(s)}  {T.get(b,b)}" for i,(b,s) in enumerate(order,1)]
open('/workspace/mixes/deliver/13/mix13_tracklist.md','w').write('\n'.join(L)+'\n'); print('\n'.join(L))
PY
[ -s $K128 ] || ffmpeg -loglevel error -y -i src2/mix13.mp3 -c:a libmp3lame -b:a 128k $K128 || exit 1
if [ ! -f $D/.drive ]; then
  timeout 1800 rclone copyto $K128 "gdrive:DJ Mixes Archive/$TITLE.mp3" || { echo "DRIVE UPLOAD FAILED"; exit 1; }
  rclone link "gdrive:DJ Mixes Archive/$TITLE.mp3" > $D/drive.link || true
  rclone copyto $TL "gdrive:DJ Mixes Archive/$TITLE - Tracklist.txt" || true
  if rclone lsf "gdrive:DJ Mixes Archive/" | grep -qx "DJ Grok Bot - Mix 12.mp3"; then
    rclone deletefile --drive-use-trash=true "gdrive:DJ Mixes Archive/DJ Grok Bot - Mix 12.mp3" && echo "previous Mix 12 mp3 moved to Drive trash"
  fi
  date -Is > $D/.drive; echo "DRIVE OK $(cat $D/drive.link)"
fi
if [ ! -f $D/.icloud ]; then
  free=$(ssh -o BatchMode=yes -o ConnectTimeout=20 "$TRAIN_HOST" "df -m ~ | awk 'NR==2{print \$4}'" 2>/dev/null || echo 0)
  if [ "${free:-0}" -lt 500 ]; then echo "ICLOUD SKIPPED: Mac free space ${free}MB (<500MB needed for the 150MB master)" > $D/icloud.state; cat $D/icloud.state
  elif HOST="$TRAIN_HOST" bash src/sync_icloud.sh src2/mix13.mp3 $TL 13 "$TITLE"; then echo "ICLOUD OK" > $D/icloud.state; date -Is > $D/.icloud
  else echo "ICLOUD FAILED (sync_icloud.sh rc!=0)" > $D/icloud.state; fi
fi
cat $D/icloud.state
exit 0
