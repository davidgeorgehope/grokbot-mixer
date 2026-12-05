#!/usr/bin/env bash
# Mix 13 release QA: guardrails (must be 0 failures) + full pytest. Only accepted pytest failure: the known non-mix joint_v24lb token test
# test_flags_marked_read_are_read_by_the_joint_path — reported loudly in STATUS.json, never silently.
set -uo pipefail
cd /workspace/mixes/src2
. /workspace/mixes/mix13/env13.sh
NAME=mix13; mkdir -p guard_$NAME
python3 ../src/guardrails.py --name $NAME --mp3 $NAME.mp3 --nudge $NUDGE --png 2>&1 | grep -vE "Warning|m=np"; G=${PIPESTATUS[0]}
MIX_NAME=$NAME MIX_MP3=$NAME.mp3 MIX_WAV=/workspace/mixes/src2/${NAME}_master.wav python3 -m pytest -q -p no:cacheprovider ../src/tests ../src/build_qa > guard_$NAME/pytest.log 2>&1; P=$?
tail -25 guard_$NAME/pytest.log
python3 cue_report.py ${NAME}_meta.json --json guard_$NAME/pro_likeness.json || true
python3 - "$G" "$P" <<'PY'
import json,re,sys
G,P=int(sys.argv[1]),int(sys.argv[2])
g=json.load(open('guard_mix13/guardrails.json')) if __import__('os').path.exists('guard_mix13/guardrails.json') else {}
gf=[f.get('check') for f in g.get('failures') or []]
py=sorted(set(re.findall(r'^FAILED \S*::(\w+)',open('guard_mix13/pytest.log').read(),re.M)))
known={'test_flags_marked_read_are_read_by_the_joint_path'}
print('RESULT guardrails_exit',G,'guardrail_fails',gf,'pytest_exit',P,'pytest_fails',py)
json.dump(dict(guardrails_exit=G,guardrail_fails=gf,pytest_exit=P,pytest_fails=py,known_nonmix=sorted(set(py)&known)),open('/workspace/mixes/deliver/13/qa_result.json','w'),indent=1)
ok = G==0 and not gf and set(py)<=known and (P==0 or py)
if set(py)&known: print('NOTE: known non-mix failure (joint_v24lb token test):',sorted(set(py)&known),'- not a mix fault, reported in STATUS')
sys.exit(0 if ok else 1)
PY
