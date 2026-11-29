#!/usr/bin/env python3
"""V1 (test_no_vocal_clash) on real pro blends, harness definition (src/tests/checks.py vocal_bars): a bar 'has vocal' when the deck's vocal-stem energy
is within VOC_REL_DB=12 of the track's loud-vocal level (p95) and the deck's gain > VOC_GAIN=0.3 (here the pro's fitted per-bar mid/high deck level from
corpus_v2 features = what the pro actually had audible). The clash = bars where both decks are singing.
Vocal stems: demucs htdemucs (vocals) on a crop of each deck (cue-4 .. cue+n+4 bars, the blend window) of src2/st/<id>.wav (the same grid-stretched audio the
engine uses); the loud-vocal level is the p95 over that ~60-bar crop (a local reference, not the whole track), with an absolute floor of -45 dB.
Run /workspace/scratch/v1pro/run.py first (per-blend stem energies); output results/v1_pro_check.json."""
import json, glob, os, sys, numpy as np
sys.path.insert(0, '/workspace/mixes/protrans/replica'); import eval_gate as EG
W = '/workspace/scratch/v1pro'; REL, VG, FLOOR = 12, 0.3, -45.0
rows = []
for pa in sorted(glob.glob(f'{W}/*_a.json')):
    fid = os.path.basename(pa)[:-7]
    if not os.path.exists(f'{W}/{fid}_b.json'): continue
    f = json.load(open(f'/workspace/mixes/protrans/corpus_v2/features/{fid}.json')); dl = f['deck_levels']; s, _, _ = EG.entry_from_curves(dl['all']['a'], dl['all']['b']); cue = f['cue']; n = dl['n_bars']
    A = json.load(open(pa)); B = json.load(open(f'{W}/{fid}_b.json'))
    ra = np.percentile(A['bars'], 95); rb = np.percentile(B['bars'], 95)
    ga = np.maximum(dl['mids']['a'], dl['highs']['a']); gb = np.maximum(dl['mids']['b'], dl['highs']['b'])
    both = aud = 0; first = None
    for i in range(int(s), n):
        ka = int(round(cue['outgoing_bar'] + i - s)) - A['k0']; kb = int(round(cue['incoming_bar'] + i - s)) - B['k0']
        if not (0 <= ka < len(A['bars']) and 0 <= kb < len(B['bars'])): continue
        a_aud = 10 ** (ga[i] / 20) > VG; b_aud = 10 ** (gb[i] / 20) > VG; aud += int(a_aud and b_aud)
        va = A['bars'][ka] > max(ra - REL, FLOOR) and a_aud; vb = B['bars'][kb] > max(rb - REL, FLOOR) and b_aud
        if va and vb: both += 1; first = first if first is not None else i - int(s)
    rows.append(dict(id=fid, dj=f['dj'], both_singing_bars=both, both_audible_bars=aud, overlap_bars=f.get('overlap_bars')))
x = np.array([r['both_singing_bars'] for r in rows])
out = dict(n=len(rows), fail_rate_V1_any_bar=float((x >= 1).mean()), fail_rate_ge2=float((x >= 2).mean()), fail_rate_ge4=float((x >= 4).mean()), fail_rate_ge8=float((x >= 8).mean()),
           p50=float(np.percentile(x, 50)), p75=float(np.percentile(x, 75)), p90=float(np.percentile(x, 90)), p95=float(np.percentile(x, 95)), max=int(x.max()), rows=rows)
json.dump(out, open('/workspace/mixes/protrans/results/v1_pro_check.json', 'w'), indent=1); print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in out.items() if k != 'rows'})
