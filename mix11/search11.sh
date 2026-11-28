#!/usr/bin/env bash
# Mix 11 search: Mix 10 crate_r5 + table r6 (same library), fresh vs Mix 07-10 plans.
set -euo pipefail
export CRATE_FILE=/workspace/mixes/mix10/crate_r5.txt PAIR_TABLE=pair_table_10r6.json NPAR=${NPAR:-2}
export BLEND_AUDIO_GATE=1
cd /workspace/mixes
exec bash mix11/search10x.sh plan_mix11_a.json --exclude 3cOEsXf-ic0 --ban 'GSzweUBnRYM>B8diXfhUkjI,B8diXfhUkjI>EpHrodtTiK0,EpHrodtTiK0>GgG1Cd9zITE,EpHrodtTiK0>q_cZZY0BehE' "$@"
