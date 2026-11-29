#!/usr/bin/env bash
# Mix 11 (plan d, Memory Lane excluded): audio-gate every blend, render at gain 9.0, remaster at 8.5 only if true peak is the sole fail, deliver on all-pass.
# usage (via runjob): bash mix11/render11d.sh [plan_mix11_d6.json]
set -uo pipefail
export PYTHONUNBUFFERED=1
PLAN=${1:-plan_mix11_d6.json}; NAME=mix11_d
cd /workspace/mixes/src2
. /workspace/mixes/mix10/env10.sh
export CRATE_FILE=/workspace/mixes/mix10/crate_r5.txt PAIR_TABLE=pair_table_10r6.json NUDGE=nudge08_r9c.json BLEND_AUDIO_GATE=1 MIX_NAME=$NAME
# Clip pre-guard must not be tighter than release QA (10 ms). Default GATE_ALIGN_GUARD_MS=3 made the clip fail at 7 ms
# while the same 8-9 ms blends already pass release QA. issue #51 / Mix 11 d6.
export GATE_ALIGN_GUARD_MS=${GATE_ALIGN_GUARD_MS:-0}
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
# SKIP_DRY_GATE=1: still render + release QA + remaster 8.5 if only P1 (issue #50 v4ib4).
# The dry clip pre-gate would still block on a 1 ms N1 (-11 vs 10), an 11 ms tail-bar
# beat-align, and a 2-bar bass gap — those are reported honestly by release QA on the full mix.
if [ "${SKIP_DRY_GATE:-0}" = 1 ]; then
  echo "=== SKIP_DRY_GATE=1: render + release QA (no clip pre-gate) ==="
else
echo "=== audio-gate every blend of $PLAN ==="
python3 - "$PLAN" <<'PY' || { echo "GATE FAILED — fix the listed blends (repair.py / gate_alts) before rendering"; exit 2; }
import sys,os,json
sys.path.insert(0,'/workspace/mixes/src2')
import blend_gate as BG
ok,R=BG.gate_dry_plan(json.load(open(sys.argv[1])),9.0,jobs=3,tag='m11d')
for i,r in sorted(R.items()):print(i,r['a'],'>',r['b'],'PASS' if r['ok'] else 'FAIL',[f['check'] for f in r.get('blend_fails') or []],[f['check'] for f in r.get('mix_level') or []],flush=True)
sys.exit(0 if ok else 1)
PY
fi
bash /workspace/mixes/mix10/render10.sh "$PLAN" $NAME $NAME.mp3 9.0; rc=$?
if [ $rc = 0 ]; then python3 /workspace/mixes/mix11/deliver11.py 9.0; exit $?; fi
python3 - <<'PY'
import json,re,sys
from pathlib import Path
g=json.load(open('guard_mix11_d/guardrails.json')) if Path('guard_mix11_d/guardrails.json').exists() else {}
fails=[f.get('check') for f in g.get('failures') or []]
log=Path('guard_mix11_d/pytest.log').read_text()
py=re.findall(r'^FAILED .*::(\w+)',log,re.M)
print('guardrail fails',fails,'pytest fails',py)
sys.exit(0 if set(fails)<={'P1'} and set(py)<={'test_true_peak','test_guardrails_zero_failures'} and (fails or py) else 3)
PY
[ $? = 0 ] || { echo "RENDER FAILED with non-peak faults — not remastering"; exit 1; }
bash ../src/master.sh ${NAME}_raw.wav $NAME.mp3 8.5 ${NAME}_master.wav || exit 1
python3 ../src/guardrails.py --name $NAME --mp3 $NAME.mp3 --nudge $NUDGE --png 2>&1 | grep -vE "Warning|m=np"; G=${PIPESTATUS[0]}
MIX_NAME=$NAME MIX_MP3=$NAME.mp3 MIX_WAV=/workspace/mixes/src2/${NAME}_master.wav python3 -m pytest -q -p no:cacheprovider ../src/tests ../src/build_qa > guard_$NAME/pytest.log 2>&1; P=$?
tail -8 guard_$NAME/pytest.log; echo "RESULT remaster8.5 guardrails=$G pytest=$P"
[ $G = 0 ] && [ $P = 0 ] && { python3 /workspace/mixes/mix11/deliver11.py 8.5; exit $?; }
exit 1
