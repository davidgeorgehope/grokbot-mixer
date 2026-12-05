#!/usr/bin/env python3
"""Real-audio clip gate on a given plan (same gate as gate13.py, live env required). usage: gateX.py PLAN.json OUT.json TAG. exit 0 pass / 2 fail."""
import sys,os,json
if os.environ.get('FADE')!='tail' or not os.environ.get('NUDGE') or os.environ.get('GATE_ALIGN_GUARD_MS')!='0': sys.exit('gateX: env13.sh not sourced - refusing')
os.chdir('/workspace/mixes/src2'); sys.path.insert(0,'/workspace/mixes/src2')
import blend_gate as BG
plan,out,tag=sys.argv[1:4];P=json.load(open(plan))
ok,R=BG.gate_dry_plan(P,9.0,jobs=int(os.environ.get('PFW') or 1),tag=tag)
bad=[]
for i,r in sorted(R.items()):
    bf=[f['check'] for f in r.get('blend_fails') or []]+[f['check'] for f in r.get('mix_level') or []]
    print(i,r['a'],'>',r['b'],'PASS' if r['ok'] else 'FAIL',bf,flush=True)
    if not r['ok']: bad.append(dict(pair=f"{r['a']}>{r['b']}",checks=bf))
json.dump(dict(plan=plan,fails=bad),open(out,'w'),indent=1)
print('GATE','FAIL' if bad else 'PASS',bad); sys.exit(2 if bad else 0)
