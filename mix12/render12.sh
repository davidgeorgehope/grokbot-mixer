#!/usr/bin/env bash
# Mix 12 default-engine render: live flags from env12.sh (FADE=tail, BAND_EQ default on).
# usage (via runjob, only when the eval/render slot is free):
#   bash jobs/runjob.sh render-mix12 bash mix12/render12.sh [plan_mix12.json]
set -uo pipefail
export PYTHONUNBUFFERED=1
PLAN=${1:-plan_mix12.json}; NAME=mix12
cd /workspace/mixes/src2
. /workspace/mixes/mix12/env12.sh
export NUDGE=${NUDGE:-nudge08_r9c.json} BLEND_AUDIO_GATE=1 MIX_NAME=$NAME
export GATE_ALIGN_GUARD_MS=${GATE_ALIGN_GUARD_MS:-0}
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
if [ "${SKIP_DRY_GATE:-0}" = 1 ]; then
  echo "=== SKIP_DRY_GATE=1: render + release QA (no clip pre-gate) ==="
else
  echo "=== audio-gate every blend of $PLAN ==="
  python3 - "$PLAN" <<'PY' || { echo "GATE FAILED — fix the listed blends before rendering"; exit 2; }
import sys,os,json
sys.path.insert(0,'/workspace/mixes/src2')
import blend_gate as BG
ok,R=BG.gate_dry_plan(json.load(open(sys.argv[1])),9.0,jobs=int(__import__('os').environ.get('PFW') or __import__('os').environ.get('NPAR') or 1),tag='m12')
for i,r in sorted(R.items()):
    print(i,r['a'],'>',r['b'],'PASS' if r['ok'] else 'FAIL',[f['check'] for f in r.get('blend_fails') or []],[f['check'] for f in r.get('mix_level') or []],flush=True)
sys.exit(0 if ok else 1)
PY
fi
bash /workspace/mixes/mix10/render10.sh "$PLAN" $NAME $NAME.mp3 9.0; rc=$?
# render10.sh sources env10.sh and would clobber Mix 12 env — re-source env12 after it returns
. /workspace/mixes/mix12/env12.sh
if [ $rc = 0 ]; then echo "RENDER PASS gain 9.0"; exit 0; fi
python3 - <<'PY'
import json,re,sys
from pathlib import Path
g=json.load(open('guard_mix12/guardrails.json')) if Path('guard_mix12/guardrails.json').exists() else {}
fails=[f.get('check') for f in g.get('failures') or []]
log=Path('guard_mix12/pytest.log').read_text() if Path('guard_mix12/pytest.log').exists() else ''
py=re.findall(r'^FAILED .*::(\w+)',log,re.M)
print('guardrail fails',fails,'pytest fails',py)
sys.exit(0 if set(fails)<={'P1'} and set(py)<={'test_true_peak','test_guardrails_zero_failures'} and (fails or py) else 3)
PY
[ $? = 0 ] || { echo "RENDER FAILED with non-peak faults — not remastering"; exit 1; }
bash ../src/master.sh ${NAME}_raw.wav $NAME.mp3 8.5 ${NAME}_master.wav || exit 1
python3 ../src/guardrails.py --name $NAME --mp3 $NAME.mp3 --nudge $NUDGE --png 2>&1 | grep -vE "Warning|m=np"; G=${PIPESTATUS[0]}
MIX_NAME=$NAME MIX_MP3=$NAME.mp3 MIX_WAV=/workspace/mixes/src2/${NAME}_master.wav python3 -m pytest -q -p no:cacheprovider ../src/tests ../src/build_qa > guard_$NAME/pytest.log 2>&1; P=$?
tail -8 guard_$NAME/pytest.log; echo "RESULT remaster8.5 guardrails=$G pytest=$P"
[ $G = 0 ] && [ $P = 0 ] && exit 0
exit 1
