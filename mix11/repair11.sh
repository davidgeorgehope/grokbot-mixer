#!/usr/bin/env bash
# Mix 11 repair of mix11_a: the full render failed 4 blends the metadata-only search dry cannot see
# (beat lag on 2, L1 sub-sum, N1 entry step). repair.py re-picks windows/incoming tracks, each candidate dry + audio-gated. No thresholds changed.
set -euo pipefail
cd /workspace/mixes/src2
. ../mix10/env10.sh
export CRATE_FILE=/workspace/mixes/mix10/crate_r5.txt PAIR_TABLE=pair_table_10r6.json NUDGE=nudge08_r9c.json BLEND_AUDIO_GATE=1
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
exec python3 -u repair.py --plan plan_mix11_a.json --out plan_mix11_b.json --render mix11_a --budget-s 1500 "$@"
