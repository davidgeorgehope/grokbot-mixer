#!/usr/bin/env bash
# Mix 13 twin-turntable visual (GROOVE_DIVE=1). Mac (TRAIN_HOST) by default per the listener 11-28; Runpod only when the Mac lacks disk (<15 GB free).
set -euo pipefail
. /workspace/mixes/config.env  # TRAIN_HOST (the home Mac ssh alias)
export META=/workspace/mixes/src2/mix13_meta.json MIX=/workspace/mixes/deliver/13/mix13-128k.mp3 MASTER=/workspace/mixes/src2/mix13_master.wav
export TRACKLIST=/workspace/mixes/deliver/13/mix13_tracklist.md OUT=/workspace/mixes/visuals/dj-mix-13-visuals-1080p30.mp4 GROOVE_DIVE=1 SKIP_AUDIO_MUX=1
export CKPT_DIR=/workspace/tt_viz_ckpt/mix13
free=$(ssh -o BatchMode=yes -o ConnectTimeout=20 "$TRAIN_HOST" "df -m ~ | awk 'NR==2{print \$4}'" 2>/dev/null || echo 0)
echo "Mac free ${free}MB"
if [ "${TURNTABLE_RENDER:-}" != runpod ] && [ "${free:-0}" -ge 15000 ]; then exec bash /workspace/mixes/visuals/code/turntable_viz/train_host_render.sh; fi
echo "Mac lacks disk (or TURNTABLE_RENDER=runpod): Runpod path"
export GPU_CANDIDATES=${GPU_CANDIDATES:-NVIDIA L4|NVIDIA GeForce RTX 4090|NVIDIA RTX A5000|NVIDIA RTX A4000|NVIDIA GeForce RTX 3090|NVIDIA L40S|NVIDIA A40}
export CLOUD_CANDIDATES=${CLOUD_CANDIDATES:-SECURE|COMMUNITY} MAX_RATE_USD=${MAX_RATE_USD:-0.90}
export FAILED_GPU_FILE=/tmp/tt_failed_gpus_$$; : > "$FAILED_GPU_FILE"; trap 'rm -f "$FAILED_GPU_FILE"' EXIT
t0=$(date +%s); sf=0
while true; do
  rc=0; bash /workspace/mixes/visuals/code/turntable_viz/runpod_render.sh || rc=$?
  [ "$rc" = 0 ] && break
  if [ "$rc" = 76 ] && [ $sf -lt 3 ]; then sf=$((sf+1)); GPU_CANDIDATES=$(python3 -c "import sys; bad={l.strip() for l in open(sys.argv[2]) if l.strip()}; print('|'.join(g for g in sys.argv[1].split('|') if g not in bad))" "$GPU_CANDIDATES" "$FAILED_GPU_FILE"); export GPU_CANDIDATES; [ -n "$GPU_CANDIDATES" ] || exit 76; continue; fi
  if [ "$rc" = 75 ] && [ $(( $(date +%s) - t0 )) -le 3000 ]; then sleep 600; continue; fi
  exit "$rc"
done
d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT"); a=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MIX"); echo "video $d audio $a"
python3 -c "import sys; assert abs(float(sys.argv[1])-float(sys.argv[2]))<=3" "$d" "$a"
