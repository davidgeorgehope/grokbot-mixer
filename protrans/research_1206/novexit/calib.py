"""Read-only pro calibration: are pro outgoing entry / gone bars nearer novelty peaks than same-track 8-grid chance?
Compared with the sections.py boundary set (picker bnd_a). Writes results/calib.json."""
import sys, os, json, numpy as np
sys.path.insert(0, '/workspace/mixes/protrans/replica'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import picker_1119 as P; P.W = os.environ.get('NOVEXIT_SNAPSHOT_DIR', '/workspace/research-1206/w1119')
import nov, ids
IDS = ids.row_ids(os.path.join(P.W, 'accepted_snapshot.jsonl')); rows = P.rows_all(); rng = np.random.default_rng(0); out = {}
def near(x, L): return min(abs(x - v) for v in L) if len(L) else np.nan
for ev in ('entry', 'gone'):
    R = []
    for r in rows:
        C = nov.curves(IDS.get(r['id'], (None,))[0])
        if C is None or r['pro_ov'] is None: continue
        x = r['pro_out'] - 1 + (r['pro_ov'] if ev == 'gone' else 0); na = int(r['sa'].get('music_end') or r['sa'].get('n_bars'))
        pk = list(C['peaks']); sb = P.bnd_a(r['sa']); grid = np.arange(16, na - 8, 8)
        if not len(grid): continue
        R.append(dict(nov=near(x, pk), sec=near(x, sb), nov_chance=float(np.mean([near(g, pk) for g in grid])), sec_chance=float(np.mean([near(g, sb) for g in grid])),
                      nv=nov.at(C, 8, x), nv_chance=float(np.nanmean([nov.at(C, 8, g) for g in grid])), npk=len(pk), nsec=len(sb)))
    f = lambda k: round(float(np.nanmedian([q[k] for q in R])), 2)
    w4 = lambda k: round(float(np.mean([q[k] <= 4 for q in R])), 3)
    from scipy.stats import wilcoxon
    out[ev] = dict(n=len(R), med_dist_nov=f('nov'), med_dist_nov_chance=f('nov_chance'), med_dist_sec=f('sec'), med_dist_sec_chance=f('sec_chance'),
                   within4_nov=w4('nov'), within4_sec=w4('sec'), mean_peaks=round(float(np.mean([q['npk'] for q in R])), 1), mean_secbnd=round(float(np.mean([q['nsec'] for q in R])), 1),
                   novelty_at_pro_mean=round(float(np.nanmean([q['nv'] for q in R])), 3), novelty_chance_mean=round(float(np.nanmean([q['nv_chance'] for q in R])), 3),
                   p_nov_vs_chance=float(wilcoxon([q['nov'] - q['nov_chance'] for q in R]).pvalue), p_sec_vs_chance=float(wilcoxon([q['sec'] - q['sec_chance'] for q in R]).pvalue),
                   p_noveltyval_vs_chance=float(wilcoxon([q['nv'] - q['nv_chance'] for q in R if not np.isnan(q['nv'])]).pvalue))
os.makedirs('results', exist_ok=True); json.dump(out, open('results/calib.json', 'w'), indent=1); print(json.dumps(out, indent=1))
