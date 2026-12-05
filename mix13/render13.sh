#!/usr/bin/env bash
# Mix 13 render (render10.sh steps, Mix 13 env — no env10 clobber): restore plan audio, mix_simple, master.sh with MASTER_TP_TARGET=-1.2 (Mix 12 TP fix), >=60 min check.
set -uo pipefail
cd /workspace/mixes/src2
. /workspace/mixes/mix13/env13.sh
export BLEND_AUDIO_GATE=1 MIX_NAME=mix13 GATE_ALIGN_GUARD_MS=${GATE_ALIGN_GUARD_MS:-0}
PLAN=plan_mix13.json; NAME=mix13
echo "render start $(date -Is) PACK=$BAND_EQ_PACK FADE=$FADE TP=$MASTER_TP_TARGET"
python3 restore_audio.py $(python3 -c "import json,sys;print(' '.join(p['id'] for p in json.load(open(sys.argv[1]))))" "$PLAN") >/dev/null || exit 1
python3 mix_simple.py --plan "$PLAN" --out "$NAME" 2>&1 | grep -v '^choose'; R=${PIPESTATUS[0]}; [ "$R" = 0 ] || { echo "mix_simple rc=$R"; exit 1; }
grep -q '"version": *"band_eq_v5' ${NAME}_meta.json && { echo "REFUSE: pack_v5 in meta"; exit 1; }
bash ../src/master.sh "${NAME}_raw.wav" "$NAME.mp3" 9.0 "${NAME}_master.wav" || exit 1
python3 cleanup_round_wavs.py "$NAME" || true
python3 - <<'PY' || exit 1
import json; M=json.load(open('mix13_meta.json')); m=M['len_sec']/60; print('len min %.2f tracks %d'%(m,len(M['plan'])))
assert m>=55.0, 'mix under 55 min (the listener 2026-12-05: 60+-5 ok)'
PY
echo "render done $(date -Is)"
