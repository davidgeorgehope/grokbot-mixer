"""LEVEL_COMP_RATE smoke (2026-11-29): render pairs with LEVEL_COMP=1 + LEVEL_COMP_RATE, score, X1 + official hard check."""
import json, sys, glob, os
os.chdir('/workspace/mixes/src2'); sys.path[:0] = ['/workspace/mixes/protrans', '/workspace/mixes/protrans/replica', '/workspace/mixes/src2', '/workspace/mixes/src/tests', '/workspace/mixes/src']
import run_admitted_tune as T, paths, hardcheck as HC, test_crossfader as U
var, rate = sys.argv[1], sys.argv[2]; ids = sys.argv[3:]
rules = json.load(open(paths.RULES)); assert not rules.get('LEVEL_COMP')
rr = dict(rules, LEVEL_COMP=1, **({'LEVEL_COMP_RATE': float(rate)} if rate != 'none' else {}))
rows = T.run_set_checkpointed([r for r in T.load_recs() if r['id'] in ids], rr, var, var[:6], workers=2)
for r in rows:
    if r.get('error'): print(r['id'], r['error'][-300:]); continue
    M = [m for m in glob.glob(r['ours'].replace('.mp3', '') + '_*_meta.json') if 'dry' not in m][0]
    Mj = json.load(open(M)); t = Mj['trans'][0]
    print('SMOKE', var, r['id'], r['score']['score'], 'lc', t.get('level_comp'), 'rate', t.get('level_comp_rate'), 'X1', U.run(Mj), {k: v for k, v in HC.check(M).items() if k in ('pump_db', 'hard_fail')}, flush=True)
