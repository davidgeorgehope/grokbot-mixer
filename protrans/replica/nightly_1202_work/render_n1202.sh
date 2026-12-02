#!/usr/bin/env bash
# n1202 nightly render job: both engines (default ridegate, joint JOINT_PICKER=1) on tonight's NEW fresh mixes (registered
# 1:40 AM ET before eval) + the carried-over DATA_LIMITS+SECTION_EXIT arm (n1201 crashed in fresh18 joint) on new fresh and
# fresh18 joint. eval_gate = hard checks + decision error vs pro (exit/cue/overlap/swap/fade). Then injected-fault rates.
set -uo pipefail
cd /workspace/mixes/protrans/replica
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
W=$(( avail / 3000 )); [ "$W" -gt 3 ] && W=3; [ "$W" -lt 1 ] && W=1
echo "MemAvailable ${avail} MB -> WORKERS=$W  $(date)"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 WORKERS=$W
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF BAND_EQ_OFF BAND_EQ_PICK JOINT_FALLBACK RIDEGATE_WIN BASS_ENTRY_SHIFT BAND_EQ_ADAPTIVE BAND_EQ_NEVER_RIDE BAND_EQ_LATE_HANDOFF BAND_EQ_LEN_PACK JOINT_V24LB_OFF DATA_LIMITS SECTION_EXIT
WK=nightly_1202_work
# 1) new fresh, both engines (spent after this)
EXTRA_SRC=$PWD/$WK/fresh_src ONLY="$(python3 -c "import json; print(','.join(json.load(open('$WK/fresh_ids.json'))))")" \
  nice -n 5 python3 eval_gate.py 'n1202f_def={}' 'n1202f_joint={"JOINT_PICKER":1}' || exit 2
# 2) injected-fault detection / false alarm on those renders (official checks + 90 Hz lows_hole), before audio cleanup
nice -n 5 python3 $WK/hcinject_gate.py n1202f_def n1202f_joint || echo "HCINJECT FAILED rc=$?"
# 3) candidate arm DATA_LIMITS+SECTION_EXIT, both engines on new fresh (same mix, same night, scored once)
EXTRA_SRC=$PWD/$WK/fresh_src ONLY="$(python3 -c "import json; print(','.join(json.load(open('$WK/fresh_ids.json'))))")" \
  nice -n 5 python3 eval_gate.py 'n1202f_ddlsx={"DATA_LIMITS":1,"SECTION_EXIT":1}' 'n1202f_jdlsx={"JOINT_PICKER":1,"DATA_LIMITS":1,"SECTION_EXIT":1}' || echo "DLSX fresh FAILED rc=$?"
# 4) fresh18 joint: base + dlsx (finishes the crashed n1201 arm; same eval_gate scorer so swap/overlap errors exist)
EXTRA_SRC=/tmp/ridegate_fresh_src ONLY="$(python3 -c "import json; print(','.join(json.load(open('$WK/fresh18_ids.json'))))")" \
  nice -n 5 python3 eval_gate.py 'n1202u_def={}' 'n1202u_joint={"JOINT_PICKER":1}' 'n1202u_jdlsx={"JOINT_PICKER":1,"DATA_LIMITS":1,"SECTION_EXIT":1}' || echo "FRESH18 FAILED rc=$?"
find /tmp/protrans_bench -maxdepth 1 -name 'gn1202*' -type f \( -name '*.wav' -o -name '*.mp3' -o -name '*.flac' -o -name '*.npy' \) -delete
echo "audio cleaned; ALLDONE $(date)"
