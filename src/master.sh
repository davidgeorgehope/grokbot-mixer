#!/bin/bash
# usage: master.sh in.wav out.mp3 gain_dB [master.wav]
#
# MASTER_TP_TARGET (unset = old behaviour, the rollback; e.g. MASTER_TP_TARGET=-1.2): measure the true peak of the ENCODED mp3 and re-run
# the limiter with a lower ceiling until it is <= target. Why (Mix 12, 2026-12-02): the limiter is fine (master wav true peak -1.9 dBTP,
# sample peak -1.98 dBFS, ceiling 0.78 = -2.16 dBFS) but the 320k mp3 encode adds ~+1.1 dB of inter-sample overs, so the mp3 reads -0.8 dBTP
# against the -1.0 guardrail (P1). Lowering gain (8.5) only moved the ceiling-limited peak by the same amount as the encode adds, it was
# never the limiter. Other knobs: MASTER_LIM_START (default 0.78), MASTER_TP_ITERS (default 4), MASTER_TP_MARGIN (default 0.05 dB).
in=$1;out=$2;g=$3;w=${4:-master.wav}
_chain(){  # $1 = limiter ceiling (linear)
  ffmpeg -loglevel error -y -i $in -af "acompressor=threshold=-20dB:ratio=1.8:attack=30:release=250:knee=6:detection=rms,volume=${g}dB,aresample=176400,alimiter=limit=$1:attack=1:release=60:level=disabled:asc=1,aresample=44100:resampler=soxr:precision=28" -c:a pcm_f32le $w
  ffmpeg -loglevel error -y -i $w -c:a libmp3lame -b:a 320k $out
}
_tp(){ ffmpeg -nostats -i $out -af ebur128=peak=true -f null - 2>&1 | awk '/True peak/{f=1} f&&/Peak:/{print $2; exit}'; }
if [ -n "${MASTER_TP_TARGET:-}" ]; then
  lim=${MASTER_LIM_START:-0.78}
  for _i in $(seq 1 ${MASTER_TP_ITERS:-4}); do
    _chain $lim
    tp=$(_tp)
    echo "master.sh: pass $_i limiter ceiling $lim -> encoded true peak $tp dBTP (target ${MASTER_TP_TARGET})" >&2
    if awk -v t="$tp" -v g="$MASTER_TP_TARGET" 'BEGIN{exit !(t<=g)}'; then break; fi
    lim=$(awk -v l=$lim -v t=$tp -v g=$MASTER_TP_TARGET -v m=${MASTER_TP_MARGIN:-0.05} 'BEGIN{printf "%.4f", l*10^(-(t-g+m)/20)}')
  done
else
  _chain 0.78
fi
ffmpeg -nostats -i $out -af ebur128=peak=true -f null - 2>&1 | grep -A12 Summary | grep -E "I:|LRA:|Peak:"

# keep only current + best prior round raw/master WAVs (mix07r8 vs mix07r9, etc.)
_name=$(basename "${w}" _master.wav)
if [ -f "$(dirname "$0")/../src2/cleanup_round_wavs.py" ]; then
  python3 "$(dirname "$0")/../src2/cleanup_round_wavs.py" "$_name" || true
fi
