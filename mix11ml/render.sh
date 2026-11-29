#!/usr/bin/env bash
# Mix 11 ML (joint picker plan): render gain 9.0 (same master chain/target as d6), remaster 8.5 only if true peak is the sole fail, deliver on all-pass.
# usage (via runjob): bash mix11ml/render.sh
set -uo pipefail
cd /workspace/mixes/src2; . ../mix11ml/env.sh
PLAN=plan_mix11_ml.json; NAME=mix11_ml; export MIX_NAME=$NAME DELIVER_TAG=ml
G=${GAIN:-8.5}   # 2026-11-28: master at 8.5 from the start (9.0 gave -0.8 dBTP true peak twice); same chain, one render
bash /workspace/mixes/mix10/render10.sh "$PLAN" $NAME $NAME.mp3 $G; rc=$?
if [ $rc = 0 ]; then python3 /workspace/mixes/mix11/deliver11.py $G; exit $?; fi
[ "$G" = "8.5" ] && { echo "RENDER FAILED at 8.5: not delivering"; exit 1; }
python3 - <<'PY'
import json,re,sys
from pathlib import Path
g=json.load(open('guard_mix11_ml/guardrails.json')) if Path('guard_mix11_ml/guardrails.json').exists() else {}
fails=[f.get('check') for f in g.get('failures') or []]
log=Path('guard_mix11_ml/pytest.log').read_text()
py=re.findall(r'^FAILED .*::(\w+)',log,re.M)
print('guardrail fails',fails,'pytest fails',py)
sys.exit(0 if set(fails)<={'P1'} and set(py)<={'test_true_peak','test_guardrails_zero_failures'} and (fails or py) else 3)
PY
[ $? = 0 ] || { echo "RENDER FAILED with non-peak faults: not remastering, not delivering"; exit 1; }
bash ../src/master.sh ${NAME}_raw.wav $NAME.mp3 8.5 ${NAME}_master.wav || exit 1
python3 ../src/guardrails.py --name $NAME --mp3 $NAME.mp3 --nudge $NUDGE --png 2>&1 | grep -vE "Warning|m=np"; G=${PIPESTATUS[0]}
MIX_NAME=$NAME MIX_MP3=$NAME.mp3 MIX_WAV=/workspace/mixes/src2/${NAME}_master.wav python3 -m pytest -q -p no:cacheprovider ../src/tests ../src/build_qa > guard_$NAME/pytest.log 2>&1; P=$?
tail -8 guard_$NAME/pytest.log; echo "RESULT remaster8.5 guardrails=$G pytest=$P"
[ $G = 0 ] && [ $P = 0 ] && { python3 /workspace/mixes/mix11/deliver11.py 8.5; exit $?; }
exit 1
