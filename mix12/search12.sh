#!/usr/bin/env bash
# Mix 12 planner: fresh crate + harmonic bridges, late-in_bass / opening-lows vetoes.
# Builds pair_table_12.json if needed, then searches a 60-68 min plan.
# Does not render or eval. usage: bash mix12/search12.sh [extra plan_search args]
set -euo pipefail
cd /workspace/mixes/src2
. /workspace/mixes/mix12/env12.sh
export TABLE_K=40 DROPPEN=60 BOTHMIN=8 COVPEN=300 OUTPEN=300 FAMBAN=0 BW=${BW:-200,800} DROP_FRAC=${DROP_FRAC:-0.333} BADW_NEWONLY=1 WIN_TOPK=400 SOFT=${SOFT:-0} NUDGE=nudge08_r9c.json
export PREV_PLANS=plan_mix07_r17.json,plan_mix08_r11c.json,plan_mix09_r5b.json,plan_mix10_r6i.json,plan_mix11_d6.json
export FRESHPEN=${FRESHPEN:-120} REUSEPEN=${REUSEPEN:-150} PINW=${PINW:-'{}'} DRY_BUDGET_S=${DRY_BUDGET_S:-3600}
export NPAR=${NPAR:-2} PYTHONUNBUFFERED=1
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
echo "=== mix12 table (PAIR_TABLE=$PAIR_TABLE CRATE_FILE=$CRATE_FILE FADE=$FADE STRUCT=$STRUCT BASS_SWAP_BARS=$BASS_SWAP_BARS) ==="
python3 -u plan_search.py table --base plan_mix12_base.json
echo "=== mix12 late-in_bass / opening-lows vetoes (BAND_EQ stays on; no threshold loosening) ==="
python3 -u /workspace/mixes/mix12/veto_windows.py "$PAIR_TABLE" /workspace/mixes/mix12/window_ban.json
export SEESAW_BANFILE=/workspace/mixes/mix12/window_ban.json
echo "=== mix12 search (SEESAW_BANFILE=$SEESAW_BANFILE) ==="
python3 -u plan_search.py search --base plan_mix12_base.json --out plan_mix12.json --min 60 --max 68 --open-any --verify ${VERIFY:-40} --beam ${BEAM:-400} "$@"
if [ -f plan_mix12.json ]; then
  echo "=== wrote src2/plan_mix12.json ==="
  python3 - <<'PY'
import json
P=json.load(open('plan_mix12.json'))
titles=json.load(open('/workspace/mixes/mix12/titles.json'))
ke=json.load(open('/workspace/mixes/src/tests/keys_extra.json'))
print('tracks',len(P))
for i,p in enumerate(P,1):
    t=titles.get(p['id'],p['id']); k=ke.get(p['id'],'?')
    win=p.get('out_win'); anc=' ANCHOR' if p.get('anchor') else ''
    print(f"{i:2d}. {p['id']} [{k}] {t}{anc} win={win}")
PY
else
  echo "=== no plan_mix12.json (search infeasible) ==="
  exit 1
fi
