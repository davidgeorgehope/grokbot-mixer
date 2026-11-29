#!/usr/bin/env bash
# LEVEL_COMP_RATE (2026-11-29 midnight research): like-for-like 33-pair cohort, default vs LEVEL_COMP=1 + LEVEL_COMP_RATE=2.5. rules.json never written.
set -euo pipefail
cd /workspace/mixes/src2
# memory: one 4-worker cohort at a time (~1.3-1.9 GB per worker); wait for the base job first
# then repair the base job, then repair its one race-failed row (joe_syntax_hospital__00) and finish base
while ! grep -q '^done\|^failed' ../jobs/base-cohort-1129.status; do sleep 20; done
python3 - <<'PY'
import json;r=json.load(open('../protrans/rules.json'))
assert not r.get('LEVEL_COMP') and not r.get('LEVEL_COMP_RATE')
q=dict(r);q.update(LEVEL_COMP=1,LEVEL_COMP_RATE=2.5);json.dump(q,open('/tmp/rules_lcr_1129.json','w'),indent=1)
PY
python3 ../protrans/eval_cohort.py lcr_1129 /tmp/rules_lcr_1129.json
python3 ../protrans/eval_tailexit.py lcr_1129
python3 - <<'PY'
import json,os
p='/workspace/mixes/protrans/results/score_ckpt/b1129_base.jsonl'
rows=[json.loads(l) for l in open(p)];keep=[r for r in rows if not r.get('error')]
print('base rows',len(rows),'errors dropped',len(rows)-len(keep))
open(p,'w').write(''.join(json.dumps(r,default=str)+'\n' for r in keep))
PY
python3 ../protrans/eval_cohort.py b1129_base
python3 ../protrans/eval_tailexit.py b1129_base
python3 ../protrans/research_1126/eval_v2.py b1129_base lcr_1129
echo ALLDONE
