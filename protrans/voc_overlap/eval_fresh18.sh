#!/usr/bin/env bash
# Fresh18-only follow-up after voc-eval-1129's eval_gate missed official ids (sources live in src2/*.m4a).
set -euo pipefail
cd /workspace/mixes
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
export PROTRANS_SRC2=/workspace/mixes/src2_pin_n1121
export EXTRA_SRC=/workspace/mixes/src2
export WORKERS="${WORKERS:-2}"
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF
unset DATA_LIMITS_OFF JOINT_PICKER_OFF BAND_EQ BAND_EQ_OFF BAND_EQ_PICK JOINT_FALLBACK
unset RIDEGATE_WIN JOINT_LEN_DUMP VOC_LEARNED VOCPEN_LEARNED_OFF
python3 - <<'PY'
import json, os, sys, numpy as np
sys.path.insert(0,'/workspace/mixes/protrans')
import st_pin, importlib, sys as _s
_s.path.insert(0,'/workspace/mixes/protrans/replica')
st_pin.ensure_shadow()
os.environ['EXTRA_SRC']='/workspace/mixes/src2'
import eval_gate
importlib.reload(eval_gate)
fresh=[json.loads(l)['id'] for l in open('/workspace/mixes/protrans/replica/gate_ckpt/n1127f_joint_r1fix.jsonl')]
ids={r['id'] for r in eval_gate.pairs()}
miss=[i for i in fresh if i not in ids]
if miss:
    print('fresh18 still missing from pairs()', miss, file=sys.stderr); sys.exit(1)
print('fresh18 in pairs()', len(fresh), 'ok')
PY
cd /workspace/mixes/protrans/replica
FRESH_IDS="$(python3 -c 'import json; print(",".join(json.loads(l)["id"] for l in open("gate_ckpt/n1127f_joint_r1fix.jsonl")))')"
export ONLY="$FRESH_IDS"
rm -f gate_ckpt/vocf_def.jsonl gate_ckpt/vocf_learn.jsonl gate_ckpt/vocf_j.jsonl gate_ckpt/vocf_jL.jsonl
nice -n 5 python3 eval_gate.py \
  'vocf_def={}' \
  'vocf_learn={"VOC_LEARNED":1}' \
  'vocf_j={"JOINT_PICKER":1}' \
  'vocf_jL={"JOINT_PICKER":1,"VOC_LEARNED":1}'
cd /workspace/mixes
python3 protrans/voc_overlap/compare_voc.py
echo ALLDONE
