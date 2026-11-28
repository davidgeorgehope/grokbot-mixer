#!/usr/bin/env bash
set -euo pipefail
export META=/workspace/mixes/src2/mix11_d_meta.json
export MIX=/workspace/mixes/deliver/11/dj-mix-11-128k.mp3
export MASTER=${MASTER:-/workspace/mixes/src2/mix11_d_master.wav}
export TRACKLIST=/workspace/mixes/deliver/11/dj-mix-11-tracklist.md
export OUT=${OUT:-/workspace/mixes/visuals/dj-mix-11-visuals-1080p30.mp4}
export GROOVE_DIVE=1
export SKIP_AUDIO_MUX=1
# Finished segments are copied here as they complete; a retry resumes from them.
export CKPT_DIR=${CKPT_DIR:-/workspace/tt_viz_ckpt/mix11}
# Default: render leftover (and future full) visuals on the home training Mac
# (TRAIN_HOST in config.env). Set TURNTABLE_RENDER=runpod only to rent a GPU.
if [ "${TURNTABLE_RENDER:-host}" != runpod ]; then
  exec bash /workspace/mixes/visuals/code/turntable_viz/train_host_render.sh
fi
# --- rented-GPU path (opt-in) ---
export GPU_CANDIDATES=${GPU_CANDIDATES:-NVIDIA L4|NVIDIA GeForce RTX 4090|NVIDIA RTX A5000|NVIDIA RTX A4000|NVIDIA GeForce RTX 3090|NVIDIA L40S|NVIDIA A40}
export CLOUD_CANDIDATES=${CLOUD_CANDIDATES:-SECURE|COMMUNITY}
export MAX_RATE_USD=${MAX_RATE_USD:-0.90}
export RESUME_POD=${RESUME_POD:-}
CAPACITY_RETRY_SEC=${CAPACITY_RETRY_SEC:-600}
CAPACITY_WAIT_SEC=${CAPACITY_WAIT_SEC:-3600}
SETUP_RETRIES=${SETUP_RETRIES:-3}
export FAILED_GPU_FILE=/tmp/tt_failed_gpus_$$
: > "$FAILED_GPU_FILE"; trap 'rm -f "$FAILED_GPU_FILE"' EXIT
t_first=$(date +%s); try=1; setup_fails=0
while true; do
  rc=0
  bash /workspace/mixes/visuals/code/turntable_viz/runpod_render.sh || rc=$?
  [ "$rc" = 0 ] && break
  if [ "$rc" = 76 ] && [ "$setup_fails" -lt "$SETUP_RETRIES" ]; then
    setup_fails=$((setup_fails + 1))
    GPU_CANDIDATES=$(python3 -c "import sys; bad={l.strip() for l in open(sys.argv[2]) if l.strip()}; keep=[g for g in sys.argv[1].split('|') if g not in bad]; print('|'.join(keep))" "$GPU_CANDIDATES" "$FAILED_GPU_FILE")
    export GPU_CANDIDATES
    [ -n "$GPU_CANDIDATES" ] || { echo "[turntable_mix11] every GPU type failed pod setup"; exit 76; }
    echo "[turntable_mix11] pod setup failed ($setup_fails/$SETUP_RETRIES); next GPUs: $GPU_CANDIDATES"
    continue
  fi
  if [ "$rc" = 75 ] && [ $(( $(date +%s) - t_first + CAPACITY_RETRY_SEC )) -le "$CAPACITY_WAIT_SEC" ]; then
    echo "[turntable_mix11] no GPU capacity on try $try; retrying in ${CAPACITY_RETRY_SEC}s ($(date))"
    sleep "$CAPACITY_RETRY_SEC"; try=$((try + 1)); continue
  fi
  exit "$rc"
done
ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT"
ffprobe -v error -show_entries format=duration -of csv=p=0 "$MIX"
