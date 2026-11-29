"""n1129 priority (a) probe: WHY the beat-clash hard check misses injected clashes. For each b1129_base render (current default,
33 pairs): clean / clash60 / clash110 (incoming delayed 60/110 ms, same injection as hcinject_1127), record what
finephase.measure_blend_lag sees (bars used, per-bar xcorr offsets, confident lag or None). Then a coverage-first alternative read
(median of finite per-bar offsets when >= 2 bars) is scored for detection vs clean false alarms. Nothing is changed in the check."""
import glob, json, os, sys, numpy as np
H = '/workspace/mixes/protrans/replica'; sys.path.insert(0, H); sys.path.insert(0, os.path.dirname(H))
import run_admitted_tune as T, calib_v2 as CV
import paths; os.chdir(paths.SRC2); sys.path.insert(0, paths.SRC2)
import blend_diag as BD, finephase as FP
from engine import SR
ORIG = BD.crop_decks; CACHE = {}; INJ = [None]
def patched(M, i, *a, **k):
    key = (M['decks'][i]['id'], M['decks'][i + 1]['id'], M['trans'][i]['start_bar'], i)
    if key not in CACHE: CACHE[key] = ORIG(M, i, *a, **k)
    s0, A, B = CACHE[key]; kind = INJ[0]; B = B.copy()
    if kind in ('clash60', 'clash110'):
        n = int(int(kind[5:]) / 1000 * SR); B = np.concatenate([np.zeros((n, B.shape[1]), np.float32), B[:-n]])
    return s0, A, B
BD.crop_decks = patched
v = sys.argv[1]; rows = T.load_ckpt(v); out = {}
for k, r in sorted(rows.items()):
    m = [x for x in sorted(glob.glob(os.path.splitext(r.get('ours') or 'x')[0] + '_*_meta.json')) if not x.endswith('_dry_meta.json')]
    if not m: continue
    M = json.load(open(m[0])); out[k] = {}
    for kind in ('clean', 'clash60', 'clash110'):
        INJ[0] = kind
        try:
            lag, rep = FP.measure_blend_lag(M['decks'], M['trans'], 0)
            offs = [x for x in rep['offs'] if x is not None]
            out[k][kind] = dict(lag=lag, n=rep['n'], n_loud=rep['n_loud'], n_offs=len(offs), med=float(np.median(offs)) if len(offs) >= 2 else None, offs=rep['offs'])
        except Exception as ex:
            out[k][kind] = dict(error=str(ex)[-200:])
    CACHE.clear()
lm = FP.LOCK_MIN_MS
S = {}
for kind in ('clean', 'clash60', 'clash110'):
    R = [x[kind] for x in out.values() if 'error' not in x[kind]]
    S[kind] = dict(n=len(R), lag_measured=sum(x['lag'] is not None for x in R), official_flag=sum(x['lag'] is not None and abs(x['lag']) > lm for x in R),
                   median_read_available=sum(x['med'] is not None for x in R), median_read_flag=sum(x['med'] is not None and abs(x['med']) > lm for x in R),
                   bars_used_median=float(np.median([x['n'] for x in R])) if R else None)
res = dict(variant=v, lock_min_ms=lm, summary=S, rows=out, doc=__doc__)
json.dump(res, open(os.path.join(H, 'nightly_1129_work', f'clash_cov_{v}.json'), 'w'), indent=1, default=str)
print(json.dumps(S, indent=1))
