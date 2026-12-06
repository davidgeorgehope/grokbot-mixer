#!/usr/bin/env python3
"""NOVELTY_EXIT research prototype (2026-12-06, off by default, separate script; nothing in the engines changes).
Like-for-like leave-one-DJ-out CV of the picker_1119b factored exit ranker on pro decisions: baseline (unchanged)
vs + Foote-novelty exit features (+ optional novelty-peak exit candidates). Multiple LightGBM seeds.
usage: run.py <arm: base|nov|novc> <seed> [set: cv|protrans]   -> results/<arm>_<seed>_<set>.json"""
import sys, os, json, collections, numpy as np
H = '/workspace/mixes/protrans/replica'; ME = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.path.insert(0, ME)
import picker_1119 as P
P.W = os.environ.get('NOVEXIT_SNAPSHOT_DIR', '/workspace/research-1206/w1119')   # restored accepted_snapshot.jsonl (read only)
import picker_1119b as B
B.W = '/tmp/novexit_scratch'; os.makedirs(B.W, exist_ok=True)   # run_final saves boosters here, never in the repo
import lightgbm as lgb, nov, ids
arm, SEED = sys.argv[1], int(sys.argv[2]); SET = sys.argv[3] if len(sys.argv) > 3 else 'cv'
class _Rk(lgb.LGBMRanker):
    def __init__(self, **k): k['random_state'] = SEED; super().__init__(**k)
class _Cl(lgb.LGBMClassifier):
    def __init__(self, **k): k['random_state'] = SEED; super().__init__(**k)
class _L: pass
L = _L(); L.LGBMRanker = _Rk; L.LGBMClassifier = _Cl; B.lgb = L
IDS = ids.row_ids(os.path.join(P.W, 'accepted_snapshot.jsonl'))
_fe0, _ec0 = B.fe_exit, B.exit_cands
def fe_nov(r, c, style):
    v = _fe0(r, c, style); C = nov.curves(IDS.get(r['id'], (None,))[0]); x = c['v'] - 1   # entry bar, 0-based on the outgoing grid
    f = [nov.at(C, 8, x), nov.at(C, 4, x), nov.at(C, 8, x + 16), nov.at(C, 8, x + 32), nov.pdist(C, x), nov.pdist(C, x + 16), nov.pdist(C, x + 32),
         nov.win_max(C, x, x + 31), nov.win_max(C, x - 16, x - 1)]
    if C is not None:   # rank of this entry's novelty among the track's 8-grid bars (within-track percentile)
        g = C[8][::8]; f.append(float((g < nov.at(C, 8, x)).mean()) if not np.isnan(f[0]) else np.nan)
    else: f.append(np.nan)
    return v + f
def ec_nov(r, dex):
    out = _ec0(r, dex); C = nov.curves(IDS.get(r['id'], (None,))[0])
    if C is None: return out
    na = int(r['sa'].get('music_end') or r['sa'].get('n_bars')); have = {c['v']: c for c in out}
    for p in C['peaks']:
        for v in (p + 1, p - 16 + 1, p - 32 + 1):            # enter at the boundary, or finish a 16/32-bar blend on it
            if 1 <= v and v + 15 <= na:
                if v in have: have[v]['tags'] = set(have[v]['tags']) | {'nov'}
                else: d = dict(v=v, tags={'nov'}); out.append(d); have[v] = d
    return sorted(out, key=lambda c: c['v'])
if arm in ('nov', 'novc'): B.fe_exit = fe_nov
if arm == 'novc': B.exit_cands = ec_nov; B.ETAGS = B.ETAGS + ['nov']
rows = B.build(P.rows_all(), P.load_rendered_defaults())
for r in rows: r['nov_ok'] = nov.curves(IDS.get(r['id'], (None,))[0]) is not None
out = B.run_cv(rows) if SET == 'cv' else B.run_final(rows, SET)
out['arm'] = arm; out['seed'] = SEED; out['nov_ok_ids'] = [r['id'] for r in rows if r['nov_ok']]
os.makedirs(os.path.join(ME, 'results'), exist_ok=True)
json.dump(out, open(os.path.join(ME, 'results', f'{arm}_{SEED}_{SET}.json'), 'w'), indent=1, default=str)
for n, s in out['results'].items():
    print(f"{arm} {SEED} {SET} {n:20s} exit {s['exit_mean']} e@8 {s['exit_hit8']} e@16 {s['exit_hit16']} eacc@8 {s['exit_acc_hit8']} cue {s['cue_mean']} changed {s['changed_vs_default']}", flush=True)
