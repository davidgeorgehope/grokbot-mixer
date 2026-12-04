#!/usr/bin/env bash
# n1204 arm 3: joint + style length head (JOINT_LEN_QUOTA hook, map = lenhead style_tf OOF bucket) on dev27.
set -uo pipefail
cd /workspace/mixes/protrans/replica
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
W=$(( (avail - 3500) / 2500 )); [ "$W" -gt 2 ] && W=2; [ "$W" -lt 1 ] && W=1
echo "MemAvailable ${avail} MB -> WORKERS=$W  $(date)"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 WORKERS=$W PFW=$W
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF BAND_EQ_OFF BAND_EQ_PICK JOINT_FALLBACK RIDEGATE_WIN BASS_ENTRY_SHIFT BAND_EQ_ADAPTIVE BAND_EQ_NEVER_RIDE BAND_EQ_LATE_HANDOFF BAND_EQ_LEN_PACK JOINT_V24LB_OFF DATA_LIMITS SECTION_EXIT BAND_EQ_HIGHS_OVL JOINT_LEN_QUOTA JOINT_LEN_MAP
WK=nightly_1204_work
ONLY="$(python3 -c "import json; print(','.join(json.load(open('$WK/dev27_ids.json'))))")" \
  nice -n 5 python3 eval_gate.py 'ns1204_jsty={"JOINT_PICKER":1,"JOINT_LEN_QUOTA":1,"JOINT_LEN_MAP":"/workspace/mixes/protrans/replica/nightly_1204_work/lenmap_dev27_style.json"}' || exit 2
nice -n 5 python3 $WK/hcinject_gate.py ns1204_jsty || echo "HCINJECT FAILED rc=$?"
find /tmp/protrans_bench -maxdepth 1 -name 'gns1204*' -type f \( -name '*.wav' -o -name '*.mp3' -o -name '*.flac' -o -name '*.npy' \) -delete
echo "audio cleaned; ALLDONE $(date)"
