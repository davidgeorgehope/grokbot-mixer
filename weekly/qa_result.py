#!/usr/bin/env python3
"""usage: qa_result.py NAME guardrails_exit pytest_exit OUT.json. Known non-mix failures are listed in weekly/known_nonmix.txt and are
reported in the result (never silently dropped). exit 0 = release-clean, 1 = failures."""
import json,os,re,sys
name,G,P,out=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),sys.argv[4]
g=json.load(open(f'guard_{name}/guardrails.json')) if os.path.exists(f'guard_{name}/guardrails.json') else {}
gf=[dict(check=f.get('check'),t=f.get('t'),msg=str(f.get('msg',''))[:200]) for f in g.get('failures') or []]
py=sorted(set(re.findall(r'^FAILED \S*::(\w+)',open(f'guard_{name}/pytest.log').read(),re.M)))
known={l.split('#')[0].strip() for l in open('/workspace/mixes/weekly/known_nonmix.txt') if l.split('#')[0].strip()}
res=dict(guardrails_exit=G,guardrail_fails=gf,pytest_exit=P,pytest_fails=py,known_nonmix=sorted(set(py)&known),mix_fails=sorted(set(py)-known))
res['clean']=G==0 and not gf and set(py)<=known and (P==0 or bool(py))
json.dump(res,open(out,'w'),indent=1);print('QA',json.dumps(res))
sys.exit(0 if res['clean'] else 1)
