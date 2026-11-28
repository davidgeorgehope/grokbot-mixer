#!/usr/bin/env python3
"""Idempotently add the pro-pass hook to compare_dl.py, compare_sx.py and run_nightly_card.sh. Run ONLY when dl-eval-1128 is not running
(compare_dl.py is read by it at the end). Every inserted block is wrapped in try/except, so a hook failure cannot break a compare run."""
import os, sys, re, subprocess
H = os.path.dirname(os.path.abspath(__file__)); MARK = 'pro_pass_hook'
if subprocess.run(['grep', '-q', '^running', '/workspace/mixes/jobs/dl-eval-1128.status']).returncode == 0 and '--force' not in sys.argv:
    sys.exit('dl-eval-1128 is still running; not touching compare_dl.py')
def patch(name, anchor, block, after=False):
    p = os.path.join(H, name); s = open(p).read()
    if MARK in s: print(name, 'already hooked'); return
    assert anchor in s, (name, 'anchor missing')
    s = s.replace(anchor, (anchor + block) if after else (block + anchor), 1); compile(s, p, 'exec') if p.endswith('.py') else None
    open(p + '.tmp', 'w').write(s); os.replace(p + '.tmp', p); print(name, 'hooked')
patch('compare_dl.py', "json.dump(out,open(os.path.join(H,'datalimits/compare_dl.json'),'w')", """try:  # pro pass: every arm vs what the pros did on the same pairs + pro fail rate of each named hard check (protrans/pro_pass_hook.py)
    sys.path.insert(0,os.path.join(H,'..')); import pro_pass_hook
    out['pro_pass']=pro_pass_hook.for_compare(dev=arms,fresh=fr if 'fr' in dir() else None)
    pro_pass_hook.write_md(out['pro_pass'],os.path.join(H,'datalimits/compare_dl_pro_pass.md'))
except Exception as _e: out['pro_pass']={'error':repr(_e)}
""")
patch('compare_sx.py', "json.dump(out,open(os.path.join(H,'sectexit/compare_sx.json'),'w')", """try:  # pro pass (protrans/pro_pass_hook.py)
    sys.path.insert(0,os.path.join(H,'..')); import pro_pass_hook
    _dev={'default':b,'sx':a} if 'a' in dir() and 'b' in dir() and isinstance(a,dict) and 'picks' in a else None
    _fr={'default':rb,'sx':ra} if os.path.exists(fa) else None
    out['pro_pass']=pro_pass_hook.for_compare(dev=_dev,fresh=_fr); pro_pass_hook.write_md(out['pro_pass'],os.path.join(H,'sectexit/compare_sx_pro_pass.md'))
except Exception as _e: out['pro_pass']={'error':repr(_e)}
""")
p = os.path.join(H, 'run_nightly_card.sh'); s = open(p).read()
if MARK not in s:
    s = s.replace('exec nice -n 10 python3 "protrans/${TAG}_run.py"', 'nice -n 10 python3 "protrans/${TAG}_run.py"; rc=$?; python3 protrans/pro_pass_hook.py nightly "${TAG}" >/dev/null 2>&1 || true  # pro_pass_hook; never fails the card\n  exit $rc')
    s = s.replace('exec nice -n 10 python3 protrans/nightly_hill_climb.py', 'nice -n 10 python3 protrans/nightly_hill_climb.py; rc=$?\npython3 protrans/pro_pass_hook.py nightly "${TAG}" >/dev/null 2>&1 || true  # pro_pass_hook; never fails the card\nexit $rc')
    open(p, 'w').write(s); print('run_nightly_card.sh hooked')
