#!/usr/bin/env bash
# One-shot Mix 12 r1i (render-mix12f) remaster with the master.sh encoded-true-peak fix (MASTER_TP_TARGET). Does not change tests, render12.sh or
# the joint token test. Accept (rc=0) only if P1/true-peak is gone AND remaining pytest fails are a subset of
# {tail test restricted to HpfQ0bus688@256 (-24.7) and n1dOiesZS1g@752 (-17.9), test_flags_marked_read_are_read_by_the_joint_path}.
# On rejection the pre-remaster mp3 and master wav are restored.
set -uo pipefail
export PYTHONUNBUFFERED=1
cd /workspace/mixes/src2
. /workspace/mixes/mix12/env12.sh
export NUDGE=${NUDGE:-nudge08_r9c.json} MIX_NAME=mix12
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
GAIN=${REMASTER_GAIN:-9.0}
export MASTER_TP_TARGET=${MASTER_TP_TARGET:--1.2}
echo "PACK=$BAND_EQ_PACK gain=$GAIN MASTER_TP_TARGET=$MASTER_TP_TARGET $(date -Is)"
test -f mix12_raw.wav || { echo "missing mix12_raw.wav"; exit 2; }
python3 - <<'PY' || exit 2
import json
m=json.load(open('mix12_meta.json')); P=json.load(open('plan_mix12_r1i.json'))
assert [(p['id'],p.get('out_win')) for p in m['plan']]==[(p['id'],p.get('out_win')) for p in P], 'meta is not plan_mix12_r1i'
print('meta == plan_mix12_r1i, len', round(m['len_sec']/60,2))
PY
[ -f mix12_pre_remaster12f.mp3 ] || cp -p mix12.mp3 mix12_pre_remaster12f.mp3     # rollback copy (kept for the user to delete after shipping)
[ -f mix12_master_pre12f.wav ] || cp -p mix12_master.wav mix12_master_pre12f.wav   # temp, deleted on accept
bash ../src/master.sh mix12_raw.wav mix12.mp3 $GAIN mix12_master.wav || { echo master failed; exit 1; }
python3 ../src/guardrails.py --name mix12 --mp3 mix12.mp3 --nudge "$NUDGE" --png 2>&1 | grep -vE "Warning|m=np"; G=${PIPESTATUS[0]}
MIX_NAME=mix12 MIX_MP3=mix12.mp3 MIX_WAV=/workspace/mixes/src2/mix12_master.wav python3 -m pytest -q -p no:cacheprovider ../src/tests ../src/build_qa > guard_mix12/pytest.log 2>&1; P=$?
tail -25 guard_mix12/pytest.log
echo "RESULT remaster12f gain=$GAIN guardrails=$G pytest=$P"
python3 - <<'PY'
import json,re,sys,subprocess
from pathlib import Path
g=json.load(open('guard_mix12/guardrails.json'))
fails=[f.get('check') for f in g.get('failures') or []]
log=Path('guard_mix12/pytest.log').read_text()
py=re.findall(r'^FAILED .*::(\w+)',log,re.M)
print('guardrail fails',fails,'pytest fails',py,'tp',g.get('true_peak_dbtp'),'lufs',g.get('integrated_lufs'))
ok=True
if fails or ({'test_true_peak','test_guardrails_zero_failures'}&set(py)): print('P1/true-peak still present'); ok=False
extra=set(py)-{'test_outgoing_audio_tail_never_drops_abruptly','test_flags_marked_read_are_read_by_the_joint_path'}
if extra: print('unexpected pytest fails',sorted(extra)); ok=False
if 'test_outgoing_audio_tail_never_drops_abruptly' in py:
    m=re.search(r'AssertionError: (\[\(.*?\)\])\n',log)
    print('tail assertion:',m.group(1) if m else None)
    if not m or [(a,b) for a,b,_ in eval(m.group(1))]!=[('HpfQ0bus688',256),('n1dOiesZS1g',752)]: print('tail fails are not exactly #2/#5'); ok=False
sys.exit(0 if ok else 1)
PY
rc=$?
if [ $rc -ne 0 ]; then
  echo "NOT ACCEPTED: restoring pre-remaster mp3 + master wav"
  cp -p mix12_pre_remaster12f.mp3 mix12.mp3; cp -p mix12_master_pre12f.wav mix12_master.wav
else
  echo "ACCEPTED: mix12.mp3 is the remaster; deleting temp master copy"; rm -f mix12_master_pre12f.wav
fi
exit $rc
