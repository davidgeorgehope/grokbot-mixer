#!/usr/bin/env bash
# Mix 13 planner (Mix 12 search12.sh settings; live full-mix env). usage: search13.sh <round>
# Bans from earlier rounds' audio-gate failures are read from mix13/${BANS_FILE:-bans.txt} (a>b per line) and passed as --ban (pairs a real test proved bad).
set -euo pipefail
RND=${1:-1}
cd /workspace/mixes/src2
. /workspace/mixes/mix13/env13.sh
export CRATE_FILE=${CRATE_FILE:-/workspace/mixes/mix13/crate_ok.txt}
export TABLE_K=40 DROPPEN=60 BOTHMIN=8 COVPEN=300 OUTPEN=300 FAMBAN=0 BW=${BW:-200,800} DROP_FRAC=${DROP_FRAC:-0.333} BADW_NEWONLY=1 WIN_TOPK=400 SOFT=${SOFT:-0}
export PREV_PLANS=plan_mix08_r11c.json,plan_mix09_r5b.json,plan_mix10_r6i.json,plan_mix11_d6.json,plan_mix12_r1i.json
export FRESHPEN=${FRESHPEN:-120} REUSEPEN=${REUSEPEN:-150} PINW=${PINW:-'{}'} DRY_BUDGET_S=${DRY_BUDGET_S:-2400}
export NPAR=$(workers)
if [ ! -s pair_table_13.json ]; then
  echo "=== mix13 table $(date -Is) NPAR=$NPAR ==="
  python3 -u plan_search.py table --base plan_mix13_base.json
fi
if [ ! -s /workspace/mixes/mix13/window_ban.json ]; then
  echo "=== mix13 late-in_bass / opening-lows vetoes + Mix 12 proven window bans ==="
  python3 -u /workspace/mixes/mix12/veto_windows.py pair_table_13.json /workspace/mixes/mix13/window_ban.json
  python3 - <<'PY'
import json
a=json.load(open('/workspace/mixes/mix13/window_ban.json')); b=json.load(open('/workspace/mixes/mix12/window_ban.json'))
for k,v in b.items():
    l=a.setdefault(k,[])
    for w in v:
        if w not in l: l.append(w)
json.dump(a,open('/workspace/mixes/mix13/window_ban.json','w')); print('window_ban pairs',len(a))
PY
fi
export SEESAW_BANFILE=/workspace/mixes/mix13/window_ban.json
BAN=$(grep -v '^#' /workspace/mixes/mix13/${BANS_FILE:-bans.txt} 2>/dev/null | grep '>' | paste -sd, - || true)
OUT=plan_mix13_s$RND.json
rm -f $OUT  # 2026-12-05 (#67): a stale plan from an earlier search must never pass for this search's result
echo "=== mix13 search round $RND $(date -Is) bans=[${BAN}] ==="
python3 -u plan_search.py search --base plan_mix13_base.json --out $OUT --min ${SEARCH_MIN:-60} --max 68 --open-any --verify ${VERIFY:-30} --beam ${BEAM:-400} ${BAN:+--ban "$BAN"}
[ -f $OUT ] || { echo "=== no $OUT (search infeasible) ==="; exit 1; }
python3 - $OUT <<'PY'
import json,sys
P=json.load(open(sys.argv[1])); T=json.load(open('/workspace/mixes/mix13/titles.json')); ke=json.load(open('/workspace/mixes/src/tests/keys_extra.json'))
print('tracks',len(P))
for i,p in enumerate(P,1): print(f"{i:2d}. {p['id']} [{ke.get(p['id'],'?')}] {T.get(p['id'],p['id'])} win={p.get('out_win')}")
PY
python3 - $OUT $CRATE_FILE <<'PY' || { echo "=== plan has tracks outside the crate ==="; exit 1; }
import json,sys
P=json.load(open(sys.argv[1]));cr=set(open(sys.argv[2]).read().split());off=[p['id'] for p in P if p['id'] not in cr]
sys.exit(f'plan tracks outside crate {sys.argv[2]}: {off}' if off else 0)
PY
[ "${NO_CP:-0}" = 1 ] || cp $OUT plan_mix13.json
