"""Drum-overlap metrics of blend 0 of a rendered meta, on the two decks rendered alone (blend_diag.crop_decks), in the
same frame as the pro probe (band_eq.knob_curves: each band referenced to that deck's own solo level, fader = loudest band).
  out_hi_ovl  outgoing highs knob (dB vs its fader) on overlap bars (outgoing fader > -6, incoming > -12, from the cross)
  highs_bf    bars where both decks' highs (>2 kHz) sit within 6 dB of their solo level
  fader_bf    bars where both decks' fader (loudest band) sits within 6 dB of solo
  hats_rise   median over overlap bars of mix hats (6-16 kHz) minus the outgoing's solo hats (dB); highs_rise same for >2 kHz
Pro reference (adaptive deck-sep, 12-20 bar, protrans/research_1202/drum_density/probe_ovl_adaptive.json)."""
import numpy as np

BANDS = dict(bass=(20, 150), mids=(150, 2000), highs=(2000, 16000), hats=(6000, 16000))


def _bar_db(y, BS, SR, n):
    m = y.mean(axis=1) if y.ndim == 2 else y
    out = {k: np.full(n, -120.0) for k in BANDS}
    L = int(round(BS))
    for j in range(n):
        seg = m[int(round(j * BS)):int(round(j * BS)) + L]
        if len(seg) < L // 2:
            continue
        S = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2; f = np.fft.rfftfreq(len(seg), 1 / SR)
        for k, (lo, hi) in BANDS.items():
            out[k][j] = 10 * np.log10(S[(f >= lo) & (f < hi)].sum() + 1e-12)
    return out


def metrics(meta, i=0):
    import blend_diag as BD
    from engine import BS, SR
    t = meta['trans'][i]
    s0, A, B = BD.crop_decks(meta, i)
    n = int(round(len(A) / BS)); s, e = max(0, int(float(t['start_bar']) - s0)), min(n, int(float(t['end_bar']) - s0))
    if s < 2 or n - e < 2:
        return dict(error=f'no solo bars around the blend (s={s}, n-e={n - e})')
    da, db, dm = _bar_db(A, BS, SR, n), _bar_db(B, BS, SR, n), _bar_db(A + B, BS, SR, n)
    ra = {k: da[k] - np.median(da[k][:s]) for k in BANDS}; rb = {k: db[k] - np.median(db[k][e:]) for k in BANDS}
    fa = np.fmin(np.max([ra[k] for k in ('bass', 'mids', 'highs')], axis=0), 0.0)
    fb = np.fmin(np.max([rb[k] for k in ('bass', 'mids', 'highs')], axis=0), 0.0)
    sl = slice(s, e)
    cross = next((j for j in range(s, e) if fb[j] >= fa[j]), s)
    ov = [j for j in range(cross, e) if fa[j] > -6 and fb[j] > -12]
    return dict(L=e - s,
                out_hi_ovl=None if len(ov) < 2 else round(float(np.median(np.clip(ra['highs'][ov] - fa[ov], -40, 12))), 2),
                highs_bf=int(np.sum((ra['highs'][sl] > -6) & (rb['highs'][sl] > -6))),
                fader_bf=int(np.sum((fa[sl] > -6) & (fb[sl] > -6))),
                hats_rise=None if len(ov) < 2 else round(float(np.median(dm['hats'][ov] - np.median(da['hats'][:s]))), 2),
                highs_rise=None if len(ov) < 2 else round(float(np.median(dm['highs'][ov] - np.median(da['highs'][:s]))), 2),
                n_ovl=len(ov))
