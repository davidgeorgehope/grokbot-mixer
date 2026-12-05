#!/usr/bin/env python3
"""Mix 13 real-audio blend gate (blend_gate.gate_dry_plan, same gate render12 ran) on src2/plan_mix13.json.
Pass -> exit 0. Fail -> appends every failing pair a>b to mix13/bans.txt (pairs a real test proved bad) and exits 2 so the chain re-searches.
Also refuses plans shorter than 60 min (dry meta) and plans whose search failed."""
import sys,os,json
# must run under mix13/env13.sh (live render flags + GATE_ALIGN_GUARD_MS=0); without it the clip renders are not the live engine
if os.environ.get('FADE')!='tail' or not os.environ.get('NUDGE') or os.environ.get('GATE_ALIGN_GUARD_MS')!='0': sys.exit('gate13: env13.sh not sourced - refusing (FADE/NUDGE/GATE_ALIGN_GUARD_MS)')
os.chdir('/workspace/mixes/src2'); sys.path.insert(0,'/workspace/mixes/src2')
import blend_gate as BG
P=json.load(open('plan_mix13.json'))
jobs=int(os.environ.get('PFW') or 1)
ok,R=BG.gate_dry_plan(P,9.0,jobs=jobs,tag='m13')
bad=[]
for i,r in sorted(R.items()):
    bf=[f['check'] for f in r.get('blend_fails') or []]; ml=[f['check'] for f in r.get('mix_level') or []]
    print(i,r['a'],'>',r['b'],'PASS' if r['ok'] else 'FAIL',bf,ml,flush=True)
    if not r['ok']: bad.append((f"{r['a']}>{r['b']}",bf+ml))
json.dump(dict(plan='plan_mix13.json',fails=[dict(pair=k,checks=c) for k,c in bad]),open('/workspace/mixes/mix13/last_gate.json','w'),indent=1)
if bad:
    with open('/workspace/mixes/mix13/bans.txt','a') as f:
        for k,c in bad: f.write(f"{k}\n# {k} failed {c}\n")
    print('GATE FAIL',bad); sys.exit(2)
print('GATE PASS all',len(R),'blends'); sys.exit(0)
