#!/usr/bin/env bash
# Official VOC_LEARNED eval: current rules vs VOC_LEARNED=1, both engines, dev27 + fresh18.
# Workers sized for the 15 GB box (2). Run via: jobs/runjob.sh voc-eval-1129 bash protrans/voc_overlap/eval_after_fill.sh
set -euo pipefail
cd /workspace/mixes
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF
unset DATA_LIMITS_OFF JOINT_PICKER_OFF BAND_EQ BAND_EQ_OFF BAND_EQ_PICK JOINT_FALLBACK
unset RIDEGATE_WIN JOINT_LEN_DUMP VOC_LEARNED VOCPEN_LEARNED_OFF

python3 - <<'PY'
import json, os, sys, numpy as np
MIX='/workspace/mixes'
sys.path.insert(0, os.path.join(MIX,'protrans'))
import st_pin
shadow = st_pin.ensure_shadow()
cov=json.load(open(os.path.join(MIX,'protrans/results/voc_overlap_fill_coverage.json')))
yts=sorted({r['a'] for r in cov['rows']}|{r['b'] for r in cov['rows']})
st=os.path.join(shadow,'st')
missing=[]
for yt in yts:
    p=os.path.join(st, yt+'.json')
    if not os.path.exists(p):
        missing.append((yt,'nojson')); continue
    v=(json.load(open(p)).get('bar') or {}).get('voc')
    if not v or float(np.ptp(np.array(v,float)))==0:
        missing.append((yt,'novoc'))
if missing:
    print('shadow voc incomplete', missing[:8], 'n', len(missing), file=sys.stderr); sys.exit(1)
print(f'shadow {shadow} voc {len(yts)-len(missing)}/{len(yts)} ok')
PY
export PROTRANS_SRC2=/workspace/mixes/src2_pin_n1121
export PFW="${PFW:-2}"
export WORKERS="${WORKERS:-2}"

cd /workspace/mixes/protrans/replica
echo "=== dev27 default baseline ==="
BASE_ARM=1 ARM_DELTA='{}' nice -n 5 python3 measure_sx_n29.py vocbase
echo "=== dev27 default VOC_LEARNED ==="
ARM_DELTA='{"VOC_LEARNED":1}' nice -n 5 python3 measure_sx_n29.py voclearn
echo "=== dev27 joint baseline ==="
ARM_DELTA='{"JOINT_PICKER":1}' nice -n 5 python3 measure_sx_n29.py vocbasej
echo "=== dev27 joint VOC_LEARNED ==="
ARM_DELTA='{"JOINT_PICKER":1,"VOC_LEARNED":1}' nice -n 5 python3 measure_sx_n29.py voclearnj

echo "=== fresh18 both engines ==="
# Official fresh18 sources live in src2/*.m4a; eval_gate.pairs() does not search src2 unless EXTRA_SRC is set (yt-dj-crate #47).
export EXTRA_SRC="${EXTRA_SRC:-/workspace/mixes/src2}"
FRESH_IDS="$(python3 -c 'import json; print(",".join(json.loads(l)["id"] for l in open("/workspace/mixes/protrans/replica/gate_ckpt/n1127f_joint_r1fix.jsonl")))')"
export ONLY="$FRESH_IDS"
python3 - <<'PY'
import json, os, sys, importlib
sys.path.insert(0,'/workspace/mixes/protrans/replica')
os.environ.setdefault('EXTRA_SRC','/workspace/mixes/src2')
import eval_gate
importlib.reload(eval_gate)
fresh=[json.loads(l)['id'] for l in open('/workspace/mixes/protrans/replica/gate_ckpt/n1127f_joint_r1fix.jsonl')]
ids={r['id'] for r in eval_gate.pairs()}
miss=[i for i in fresh if i not in ids]
if miss:
    print('fresh18 missing from eval_gate.pairs(); set EXTRA_SRC (see yt-dj-crate #47):', miss, file=sys.stderr)
    sys.exit(1)
print('fresh18 in pairs()', len(fresh), 'ok')
PY
rm -f gate_ckpt/vocf_def.jsonl gate_ckpt/vocf_learn.jsonl gate_ckpt/vocf_j.jsonl gate_ckpt/vocf_jL.jsonl
nice -n 5 python3 eval_gate.py \
  'vocf_def={}' \
  'vocf_learn={"VOC_LEARNED":1}' \
  'vocf_j={"JOINT_PICKER":1}' \
  'vocf_jL={"JOINT_PICKER":1,"VOC_LEARNED":1}'

cd /workspace/mixes
python3 protrans/voc_overlap/compare_voc.py
echo ALLDONE
