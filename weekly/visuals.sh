#!/usr/bin/env bash
# usage: visuals.sh <N> <deliver_dir>  - twin-turntable video (GROOVE_DIVE=1) on the Mac by default (the listener 11-28); Runpod only when the Mac data
# volume has <15 GB free. An unreachable Mac fails this stage loudly (exit 3) instead of silently taking the Runpod path.
set -euo pipefail
N=$1 D=$2; . /workspace/mixes/config.env
export META=/workspace/mixes/src2/mix${N}_meta.json MIX=$D/mix$N-128k.mp3 MASTER=/workspace/mixes/src2/mix${N}_master.wav
export TRACKLIST=$D/mix${N}_tracklist.md OUT=/workspace/mixes/visuals/dj-mix-$N-visuals-1080p30.mp4 GROOVE_DIVE=1 SKIP_AUDIO_MUX=1
export CKPT_DIR=/workspace/tt_viz_ckpt/mix$N
free=$(bash /workspace/mixes/weekly/mac_free.sh) || { echo "Mac unreachable - visuals stage fails (retried by the driver/watchdog)"; exit 3; }
echo "Mac free ${free}MB"
if [ "${TURNTABLE_RENDER:-}" != runpod ] && [ "$free" -ge 15000 ]; then bash /workspace/mixes/visuals/code/turntable_viz/train_host_render.sh
else
  echo "Mac data volume <15 GB free (or TURNTABLE_RENDER=runpod): Runpod path"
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
fi
d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT"); a=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MIX"); echo "video $d audio $a"
python3 -c "import sys; assert abs(float(sys.argv[1])-float(sys.argv[2]))<=3" "$d" "$a"
