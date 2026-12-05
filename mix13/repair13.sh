#!/usr/bin/env bash
# Mix 13 repair (Mix 12 method): keep the gated plan's order and repair only the blends the real-audio gate failed, with src2/repair.py
# Repair crate = crate_ok minus the unused tracks with no 16-bar beat-on-beat window anywhere in the table (no bob16 entry): l4XZ-wqc4vQ pUUrJH7jzAQ ujjImKRMX-M.
# (other legal windows of the same pair, then replace/insert an unused crate track). Every try runs plan_search.dry + the clip audio gate
# (BLEND_AUDIO_GATE=1). Nothing is loosened; >=60 min enforced (MIN_LEN=60). Writes src2/plan_mix13_rep.json; on success copies it to plan_mix13.json.
set -uo pipefail
cd /workspace/mixes/src2
. /workspace/mixes/mix13/env13.sh
export CRATE_FILE=/workspace/mixes/mix13/crate_repair.txt PAIR_TABLE=/workspace/mixes/src2/pair_table_13.json
export SEESAW_BANFILE=/workspace/mixes/mix13/window_ban.json BLEND_AUDIO_GATE=1 FORCE_AUDIO_IF_SHORT=1 GATE_ALIGN_GUARD_MS=0 MIN_LEN=60 OMP_NUM_THREADS=1
CUL=$(python3 - <<'PY'
import json,sys
sys.path.insert(0,'.')
import repair as R
g=json.load(open('/workspace/mixes/mix13/last_gate.json'))
out=[]
for f in g['fails']:
    c=f['checks'][0] if f['checks'] else 'audio'
    out.append(f"{f['pair']}:{R.TEST_CODES.get(c,c)}")
print(','.join(out))
PY
)
echo "repair start $(date -Is) culprits=$CUL"
cp plan_mix13.json plan_mix13_prerepair.json
python3 -u repair.py --plan plan_mix13_prerepair.json --out plan_mix13_rep.json --culprit "$CUL" --budget-s ${REPAIR_BUDGET_S:-9000} --max-dry ${REPAIR_MAX_DRY:-60} --table $PAIR_TABLE --crate $CRATE_FILE --tag m13rep; rc=$?
echo "repair rc=$rc $(date -Is)"
[ $rc = 0 ] && [ -s plan_mix13_rep.json ] || exit 1
cp plan_mix13_rep.json plan_mix13.json
