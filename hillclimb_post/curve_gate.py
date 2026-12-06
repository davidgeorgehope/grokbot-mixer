#!/usr/bin/env python3
"""usage (via weekly/run_env.sh, cwd src2): curve_gate.py <out.json> [idx,idx,...]  -> clip-gate pass/fail of blends of a FIXED reference plan
(hillclimb_post/ref/plan_ref.json, windows fixed) with whatever BAND_EQ_PACK the environment names. port.py runs it once for the climb's curve
pack and once for pack_v4: curves are adopted only if they pass at least as many real-audio clip gates as pack_v4 (hard checks veto, reported)."""
import json, os, sys, copy
sys.path.insert(0, '/workspace/mixes/src2')
import joint_plan as JPL
JPL._setup()
import blend_gate as BG
out = sys.argv[1]; idx = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else '0,1,2,3,4,5').split(',')]
plan = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ref', 'plan_ref.json'))); res = []
for i in idx:
    a = copy.deepcopy(plan[i]); b = copy.deepcopy(plan[i + 1]); a['tech'] = 'first'; b['tech'] = 'blend'; b.pop('out_win', None); b.pop('inject', None)
    f = f'/workspace/mixes/hillclimb_post/_cg_{os.getpid()}_{i}.json'; json.dump([a, b], open(f, 'w'))
    try:
        M = BG.dry_meta(f, f'cg{os.getpid()}'); r = BG.gate_blend(M, 0, 9.0, os.environ.get('NUDGE'))
        res.append(dict(blend=i, ok=bool(r['ok']), fails=sorted({x['check'] for x in r.get('blend_fails') or []})))
    finally:
        os.remove(f)
    print(res[-1], flush=True)
json.dump(dict(pack=os.environ.get('BAND_EQ_PACK'), n=len(res), passed=sum(r['ok'] for r in res), blends=res), open(out, 'w'))
