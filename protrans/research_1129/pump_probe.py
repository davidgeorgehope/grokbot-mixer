"""2026-11-29: render default on given pairs and show where the summed-level V-dip (pump) comes from, per deck."""
import json, sys, glob, os, numpy as np
sys.path.insert(0, '/workspace/mixes/protrans'); sys.path.insert(0, '/workspace/mixes/protrans/replica'); sys.path.insert(0,'/workspace/mixes/src2')
import run_admitted_tune as T, paths
import hardcheck as HC, blend_diag as BD
from engine import BS
os.chdir("/workspace/mixes/src2"); var = sys.argv[1]; ids = sys.argv[2:]
recs = [r for r in T.load_recs() if r['id'] in ids]
rules = json.load(open(paths.RULES))
extra = json.loads(os.environ.get('ARM', '{}')); rules = dict(rules, **extra)
rows = T.run_set_checkpointed(recs, rules, var, var[:6], workers=2)
for r in rows:
    if r.get('error'): print(r['id'], r['error']); continue
    mp = r['ours'].replace('.mp3', '') ; metas = [m for m in glob.glob(mp + '_*_meta.json') if 'dry' not in m]
    M = metas[0]; res = HC.check(M); Mj = json.load(open(M)); t = Mj['trans'][0]
    s0, A, B = BD.crop_decks(Mj, 0); n = int(round(len(A) / BS)); s, e = int(float(t['start_bar']) - s0), int(float(t['end_bar']) - s0)
    al = BD.band_bar_db(A + B, n, BS); alA = BD.band_bar_db(A, n, BS); alB = BD.band_bar_db(B, n, BS)
    print(r['id'], 'score', r['score']['score'], 'win', r['pick']['win'], {k: res[k] for k in ('pump_db', 'lows_dip_db', 'hard_fail')}, 'swap', t.get('swap_bar'), 'start/end', t['start_bar'], t['end_bar'], 's0', s0)
    for k in range(max(0, s - 2), min(n, e + 2)):
        print(f'  bar {k+s0:4d} sum {al[k]:6.1f}  A {alA[k]:6.1f}  B {alB[k]:6.1f}')
