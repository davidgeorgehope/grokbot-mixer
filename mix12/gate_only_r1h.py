#!/usr/bin/env python3
"""Official v4 clip gate for an accepted plan. Gate only: never imports a render path, never launches one."""
import json, os, sys
sys.path.insert(0, '/workspace/mixes/mix12')
import after_r1b as A
path = os.environ['BASE_PLAN']
plan = json.load(open(path))
print('GATE ONLY', path, 'n', len(plan), flush=True)
vb = A.veto_all(plan, 'r1h')
ok, RR, m11, flicker, real = A.official_gate(plan, 'm12offh')
print('GATE_RESULT REAL=', real, 'veto=', vb, flush=True)
sys.exit(0 if (not real and not vb) else 2)
