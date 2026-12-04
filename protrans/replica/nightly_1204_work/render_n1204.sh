#!/usr/bin/env bash
# n1204: both engines (default ridegate; joint JOINT_PICKER=1, v24lb pack) on dev27 via eval_gate (no code change since 12-02, so
# decisions should match the 12-02 measure files), then injected-fault detection incl. the RESID_SYNC 3-state clash verdict
# (eval-only, issue #63), then delete scratch audio.
set -uo pipefail
cd /workspace/mixes/protrans/replica
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
W=$(( (avail - 3500) / 2500 )); [ "$W" -gt 2 ] && W=2; [ "$W" -lt 1 ] && W=1
echo "MemAvailable ${avail} MB -> WORKERS=$W  $(date)"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 WORKERS=$W PFW=$W
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF BAND_EQ_OFF BAND_EQ_PICK JOINT_FALLBACK RIDEGATE_WIN BASS_ENTRY_SHIFT BAND_EQ_ADAPTIVE BAND_EQ_NEVER_RIDE BAND_EQ_LATE_HANDOFF BAND_EQ_LEN_PACK JOINT_V24LB_OFF DATA_LIMITS SECTION_EXIT BAND_EQ_HIGHS_OVL JOINT_LEN_QUOTA JOINT_LEN_MAP
WK=nightly_1204_work
ONLY="$(python3 -c "import json; print(','.join(json.load(open('$WK/dev27_ids.json'))))")" \
  nice -n 5 python3 eval_gate.py 'n1204d_def={}' 'n1204d_joint={"JOINT_PICKER":1}' || exit 2
nice -n 5 python3 $WK/hcinject_gate.py n1204d_def n1204d_joint || echo "HCINJECT FAILED rc=$?"
find /tmp/protrans_bench -maxdepth 1 -name 'gn1204*' -type f \( -name '*.wav' -o -name '*.mp3' -o -name '*.flac' -o -name '*.npy' \) -delete
echo "audio cleaned; ALLDONE $(date)"
