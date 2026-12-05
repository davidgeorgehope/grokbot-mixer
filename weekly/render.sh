#!/usr/bin/env bash
# usage (via run_env.sh): render.sh <N> <plan.json>  -> src2/mix<N>.mp3, mix<N>_meta.json, mix<N>_master.wav
set -uo pipefail
N=$1 PLAN=$2; cd /workspace/mixes/src2
[ "${WK_ENV:-}" = live-v1 ] || { echo "render: live env not loaded"; exit 1; }
export BLEND_AUDIO_GATE=1 MIX_NAME=mix$N; NAME=mix$N
echo "render start $(date -Is) N=$N plan=$PLAN PACK=$BAND_EQ_PACK FADE=$FADE TP=$MASTER_TP_TARGET"
python3 restore_audio.py $(python3 -c "import json,sys;print(' '.join(p['id'] for p in json.load(open(sys.argv[1]))))" "$PLAN") >/dev/null || exit 1
python3 mix_simple.py --plan "$PLAN" --out "$NAME" 2>&1 | grep -v '^choose'; rc=${PIPESTATUS[0]}; [ "$rc" = 0 ] || { echo "mix_simple rc=$rc"; exit 1; }
grep -q '"version": *"band_eq_v5' ${NAME}_meta.json && { echo "REFUSE: pack_v5 in meta"; exit 1; }
bash ../src/master.sh "${NAME}_raw.wav" "$NAME.mp3" 9.0 "${NAME}_master.wav" || exit 1
python3 cleanup_round_wavs.py "$NAME" || true
python3 -c "import json;M=json.load(open('${NAME}_meta.json'));print('RENDER_LEN_MIN %.2f tracks %d'%(M['len_sec']/60,len(M['plan'])))"
echo "render done $(date -Is)"
