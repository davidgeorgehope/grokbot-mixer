#!/usr/bin/env bash
# One-shot Mix 12 r1e remaster at 8.5. Does not change the tail test, render12.sh, or the joint token test.
# Accept (rc=0) only if P1/true-peak is gone AND any remaining pytest fails are only
# test_outgoing_audio_tail_never_drops_abruptly and/or test_flags_marked_read_are_read_by_the_joint_path.
set -uo pipefail
export PYTHONUNBUFFERED=1
cd /workspace/mixes/src2
. /workspace/mixes/mix12/env12.sh
export NUDGE=${NUDGE:-nudge08_r9c.json} MIX_NAME=mix12
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
echo "PACK=$BAND_EQ_PACK $(date -Is)"
test -f mix12_raw.wav || { echo "missing mix12_raw.wav"; exit 2; }
# Keep the gain-9.0 mp3 until this remaster is checked; delete after parent confirms.
if [ ! -f mix12_gain9.mp3 ]; then cp -p mix12.mp3 mix12_gain9.mp3; fi
bash ../src/master.sh mix12_raw.wav mix12.mp3 8.5 mix12_master.wav || exit 1
python3 ../src/guardrails.py --name mix12 --mp3 mix12.mp3 --nudge "$NUDGE" --png 2>&1 | grep -vE "Warning|m=np"; G=${PIPESTATUS[0]}
MIX_NAME=mix12 MIX_MP3=mix12.mp3 MIX_WAV=/workspace/mixes/src2/mix12_master.wav python3 -m pytest -q -p no:cacheprovider ../src/tests ../src/build_qa > guard_mix12/pytest.log 2>&1; P=$?
tail -25 guard_mix12/pytest.log
echo "RESULT remaster8.5 guardrails=$G pytest=$P"
python3 - <<'PY'
import json,re,sys
from pathlib import Path
g=json.load(open('guard_mix12/guardrails.json')) if Path('guard_mix12/guardrails.json').exists() else {}
fails=[f.get('check') for f in g.get('failures') or []]
log=Path('guard_mix12/pytest.log').read_text()
py=re.findall(r'^FAILED .*::(\w+)',log,re.M)
print('guardrail fails',fails,'pytest fails',py)
allowed={'test_outgoing_audio_tail_never_drops_abruptly','test_flags_marked_read_are_read_by_the_joint_path'}
peak_py={'test_true_peak','test_guardrails_zero_failures'}
if fails or (set(py)&peak_py):
    print('P1/true-peak still present — not accepting'); sys.exit(1)
other=set(py)-allowed
if other:
    print('unexpected pytest fails',sorted(other)); sys.exit(1)
print('P1 cleared; remaining',py)
sys.exit(0)
PY
