#!/usr/bin/env bash
# official-33: joint (resume the OOM-interrupted n29oj_1129) then joint+quota, 3 workers each, sequential
set -uo pipefail
cd /workspace/mixes/src2
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset JOINT_LEN_QUOTA JOINT_LEN_MAP JOINT_LEN_DUMP JOINT_FALLBACK JOINT_PICKER_OFF BAND_EQ RIDEGATE_WIN
while pgrep -f picks_dump_o33.py >/dev/null; do sleep 15; done
R=/workspace/mixes/protrans/replica
python3 $R/joint_len_quota.py assign $R/nightly_1129_work/lendump_o33.jsonl $R/nightly_1129_work/mixmap_o33.json $R/nightly_1129_work/lenmap_o33.json || exit 3
nice -n 5 python3 $R/nightly_1129_work/eval_cohort_w.py n29oj_1129 /tmp/rules_n29oj.json 3
JOINT_LEN_QUOTA=1 JOINT_LEN_MAP=$R/nightly_1129_work/lenmap_o33.json nice -n 5 python3 $R/nightly_1129_work/eval_cohort_w.py n29oq_1129 /tmp/rules_n29oq.json 3
echo ALLDONE
