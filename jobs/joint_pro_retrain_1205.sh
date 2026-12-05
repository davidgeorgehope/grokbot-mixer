#!/usr/bin/env bash
# 2026-12-05: retrain the joint picker pack WITHOUT listener verdicts (pro rows only), v24lb recipe, 3 seed bases.
set -euo pipefail
cd /workspace/mixes/protrans/replica
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
W=$(( (avail - 3000) / 700 )); [ "$W" -gt 4 ] && W=4; [ "$W" -lt 1 ] && W=1
echo "MemAvailable ${avail} MB -> JOINT_WORKERS=$W"
export JOINT_WORKERS=$W JOINT_THREADS=1 OMP_NUM_THREADS=1 PYTHONUNBUFFERED=1
export JOINT_LEN_BAL=1 JOINT_DJ_BAL=1 JOINT_LEAVES=7 JOINT_MCS=100 JOINT_NEST=150 JOINT_L2=5 JOINT_LEN_W=4 JOINT_K=32
[ -f joint_work_pro/meta.json ] || python3 joint_picker.py strip joint_work_v24 joint_work_pro
for sb in 20261127 20261205 20261305; do
  [ -f joint_work_pro/models_s$sb/m31.txt.gz ] && { echo "seed base $sb done"; continue; }
  JOINT_SEED_BASE=$sb JOINT_TAG=_s$sb python3 joint_picker.py train joint_work_pro
done
echo ALLDONE
