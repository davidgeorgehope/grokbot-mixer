#!/usr/bin/env bash
# n1130 hill-climb: length-routed BAND_EQ (v3 pack on 16-bar blends, pack_v4+in-bass otherwise)
# vs the live default, both engines, dev27 + fresh18. Eval-only; defaults unchanged.
# Temp rendered audio is deleted after scoring.
set -uo pipefail
cd /workspace/mixes

# refuse to start if another mixer render/eval is actually live
live(){ local l=${1%.status}.log; [ -f "$l" ] && [ $(( $(date +%s) - $(stat -c %Y "$l") )) -lt 1800 ]; }
busy=""
for f in $(grep -l '^running' jobs/*.status 2>/dev/null); do
  [ "$f" = jobs/hill-climb-n1130.status ] && continue
  live "$f" && busy="$busy $f"
done
if [ -n "$busy" ] || pgrep -af 'eval_lenpack_1130|eval_never_ride|eval_v5_adaptive|nightly_hill_climb|eval_v24lb' | grep -v "hill_climb_n1130.sh\|pgrep\|runjob.sh hill-climb" >/dev/null; then
  echo "render slot busy:$busy" >&2
  exit 4
fi
echo "slot free $(date)"

avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
# ~2.5 GB per render worker on this 15 GB box (n1129-o33-joint OOM'd at higher parallelism)
W=$(( avail / 2500 ))
[ "$W" -gt 2 ] && W=2
[ "$W" -lt 1 ] && W=1
echo "MemAvailable ${avail} MB -> PFW=$W"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 PFW=$W WORKERS=$W
[ -d /tmp/ridegate_fresh_src ] && export EXTRA_SRC=/tmp/ridegate_fresh_src
unset BAND_EQ_ADAPTIVE BAND_EQ_PACK BAND_EQ_OFF BAND_EQ_PICK BAND_EQ_NEVER_RIDE BAND_EQ_LEN_PACK \
      JOINT_FALLBACK RIDEGATE_WIN JOINT_PICKER_OFF JOINT_V24LB_OFF

python3 protrans/research_1130/eval_lenpack_1130.py smoke || exit 2
python3 protrans/research_1130/eval_lenpack_1130.py all || exit 3
find /tmp/protrans_bench -maxdepth 1 \( -name 'n1130lp*' -o -name 'sx27_*' \) \( -name '*.wav' -o -name '*.mp3' -o -name '*.flac' -o -name '*.npy' \) -delete 2>/dev/null || true
echo ALLDONE
