#!/usr/bin/env bash
# usage: deliver.sh <N> <deliver_dir> <titles.json>  - tracklist + 128k MP3 to Drive "DJ Mixes Archive" (previous mix's MP3 to Drive trash so only the
# latest stays, as Mix 12/13 did). Idempotent via <deliver_dir>/.drive. iCloud is its own stage (icloud.sh) so a Mac outage never blocks the Drive link.
# DRIVE_DIR overrides the folder and disables the trash step (sim runs: wk.py sets "DJ Listen/weekly-dryrun"); DRIVE_TITLE overrides the file title.
set -uo pipefail
N=$1 D=$2 TI=$3; R=/workspace/mixes; cd $R
DIR=${DRIVE_DIR:-DJ Mixes Archive}; TITLE="${DRIVE_TITLE:-DJ Grok Bot - Mix $N}"; export DRIVE_TITLE="$TITLE"; TL=$D/mix${N}_tracklist.md; K128=$D/mix$N-128k.mp3
python3 - "$N" "$D" "$TI" <<'PY' || exit 1
import json,sys
N,D,TI=sys.argv[1:4];M=json.load(open(f'/workspace/mixes/src2/mix{N}_meta.json'));T=json.load(open(TI));B=M['bar_sec']
fmt=lambda s:f"{int(s)//60}:{int(s)%60:02d}"
order=[(M['plan'][0]['id'],0.0)]+[(t['b'],t['start_bar']*B) for t in M['trans']]
import os;L=[f"{os.environ['DRIVE_TITLE']} (liquid drum & bass, {fmt(M['len_sec'])})",""]+[f"{i:02d}. {fmt(s)}  {T.get(b,b)}" for i,(b,s) in enumerate(order,1)]
open(f'{D}/mix{N}_tracklist.md','w').write('\n'.join(L)+'\n');print('\n'.join(L))
PY
[ -s $K128 ] || ffmpeg -loglevel error -y -i src2/mix$N.mp3 -c:a libmp3lame -b:a 128k $K128 || exit 1
if [ ! -f $D/.drive ]; then
  timeout 1800 rclone copyto $K128 "gdrive:$DIR/$TITLE.mp3" || { echo "DRIVE UPLOAD FAILED"; exit 1; }
  rclone link "gdrive:$DIR/$TITLE.mp3" > $D/drive.link || { echo "DRIVE LINK FAILED"; exit 1; }
  rclone copyto $TL "gdrive:$DIR/$TITLE - Tracklist.txt" || echo "WARN tracklist upload failed"
  P="DJ Grok Bot - Mix $((N-1)).mp3"
  if [ -z "${DRIVE_DIR:-}" ] && rclone lsf "gdrive:DJ Mixes Archive/" | grep -qxF "$P"; then rclone deletefile --drive-use-trash=true "gdrive:DJ Mixes Archive/$P" && echo "previous $P moved to Drive trash"; fi
  date -Is > $D/.drive
fi
echo "DRIVE OK $(cat $D/drive.link)"
