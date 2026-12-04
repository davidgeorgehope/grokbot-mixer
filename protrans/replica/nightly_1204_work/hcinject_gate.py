"""n1204 (copied from n1203; adds the RESID_SYNC explicit 3-state clash verdict from protrans/research_1204/resid_sync.py, eval-only, issue #63) priority (a): detection / false-alarm of the OFFICIAL hard checks (hardcheck.check, pro-p95 thresholds unchanged) and the
90 Hz lows_hole sensor (lows_hole.py, pro p95 25.21 dB) on injected faults, on tonight's eval_gate renders (gate_ckpt/<variant>.jsonl
'meta'). Injection protocol identical to hcinject_n29.py / calib_v2.py: clash60/clash110 = incoming deck delayed 60/110 ms; hole4/hole8 =
both decks' lows < 150 Hz cut 50 dB for 4/8 bars mid-blend; pump = both decks -10 dB for 1 bar mid-blend; clean = untouched.
Nothing is tuned. usage: hcinject_gate.py <variant> [...]  -> nightly_1204_work/hcinject_<variant>.json"""
import glob, json, os, sys, numpy as np
sys.path.insert(0, '/workspace/mixes/protrans/research_1204')
import resid_sync as RS
H = '/workspace/mixes/protrans/replica'; sys.path.insert(0, H); sys.path.insert(0, os.path.dirname(H))
import hardcheck as HC, calib_v2 as CV, lows_hole as LH
import paths; os.chdir(paths.SRC2); sys.path.insert(0, paths.SRC2)
import blend_diag as BD
from engine import BS, SR
BD.crop_decks = RS.ORIG  # undo RS's id()-keyed cache; this script caches by deck ids
ORIG = BD.crop_decks; CACHE = {}; INJ = [None]
def patched(M, i, *a, **k):
    key = (M['decks'][i]['id'], M['decks'][i + 1]['id'], M['trans'][i]['start_bar'], i)
    if key not in CACHE: CACHE[key] = ORIG(M, i, *a, **k)
    s0, A, B = CACHE[key]; kind = INJ[0]; t = M['trans'][i]
    s, e = int(float(t['start_bar']) - s0), int(float(t['end_bar']) - s0); mid = (s + e) // 2
    A, B = A.copy(), B.copy()
    if kind in ('clash60', 'clash110'):
        n = int(int(kind[5:]) / 1000 * SR); B = np.concatenate([np.zeros((n, B.shape[1]), np.float32), B[:-n]])
    elif kind in ('hole4', 'hole8'):
        L = int(kind[4:]); i0, i1 = int((mid - L // 2) * BS), int((mid + L - L // 2) * BS); A[i0:i1] = CV.lows_cut(A[i0:i1]); B[i0:i1] = CV.lows_cut(B[i0:i1])
    elif kind == 'pump':
        i0, i1 = int(mid * BS), int((mid + 1) * BS); A[i0:i1] *= 10 ** (-0.5); B[i0:i1] *= 10 ** (-0.5)
    return s0, A, B
BD.crop_decks = patched
KINDS = ['clean', 'clash60', 'clash110', 'hole4', 'hole8', 'pump']
for v in sys.argv[1:]:
    rows = {}
    for l in open(os.path.join(H, 'gate_ckpt', v + '.jsonl')):
        r = json.loads(l)
        if not r.get('error') and r.get('meta') and os.path.exists(r['meta']): rows[r['id']] = r
    out = {}
    for k, r in sorted(rows.items()):
        out[k] = {}
        M = json.load(open(r['meta']))
        for kind in KINDS:
            INJ[0] = kind
            try:
                c = HC.check(r['meta'])
                s0, A, B = BD.crop_decks(M, 0); t = M['trans'][0]; n = int(round(len(A) / BS))
                s, e = max(0, int(float(t['start_bar']) - s0)), min(n, int(float(t['end_bar']) - s0))
                lh = LH.measure_sumlo(A, B, n, BS, s, e)
                rs = RS.measure_inj(A, B, list(range(s, min(e, n - 1)))) if kind in ('clean', 'clash60', 'clash110') else {}
                out[k][kind] = dict(clash=bool(c['beat_clash']), hole=bool(c['bass_hole']), pump=bool(c['pumping']), van=bool(c['incoming_vanish']),
                                    lag=c['residual_lag_ms'], dip=c['lows_dip_db'], pump_db=c['pump_db'], lhole=bool(lh['lows_hole_flag']), lhole_db=lh['lows_hole'], rs_state=rs.get('state'), rs_lag=rs.get('lag_ms'), rs_why=rs.get('why'))
            except Exception as ex: out[k][kind] = dict(error=f'{type(ex).__name__}: {ex}'[-200:])
        CACHE.clear(); print(v, k, {kk: [n for n in ('clash', 'hole', 'pump', 'lhole') if vv.get(n)] for kk, vv in out[k].items()}, flush=True)
    summ = {}
    for kind in KINDS:
        R = [x[kind] for x in out.values() if 'error' not in x[kind]]
        if not R: continue
        summ[kind] = dict(n=len(R), **{f'flag_{c}': round(float(np.mean([x[c] for x in R])), 3) for c in ('clash', 'hole', 'pump', 'lhole')},
                          any_official=round(float(np.mean([x['clash'] or x['hole'] or x['pump'] or x['van'] for x in R])), 3),
                          **({f'rs_{st}': round(float(np.mean([x.get('rs_state') == st for x in R])), 3) for st in ('clash', 'aligned', 'unverified')} if kind in ('clean', 'clash60', 'clash110') else {}))
    json.dump(dict(variant=v, summary=summ, rows=out, doc=__doc__), open(os.path.join(H, 'nightly_1204_work', f'hcinject_{v}.json'), 'w'), indent=1, default=str)
    print('SUMMARY', v, json.dumps(summ), flush=True)
