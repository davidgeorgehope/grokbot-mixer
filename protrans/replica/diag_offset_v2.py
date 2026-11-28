#!/usr/bin/env python3
"""2026-11-28 PROTOTYPE (diagnostic only, not wired into any gate or picker). Honest per-bar deck offset for a blend figure.
Why: blend_diag.bar_offsets takes the argmax of a kick+snare xcorr over +-half a beat on the EQ'd decks. On sparse or bass-swapped bars that
xcorr is flat, so the argmax lands on the search edge (+-150 ms) and the panel reads 'near half a beat' when the decks are ~15 ms apart
(Joe Syntax Hospital __09, 2026-11-28: panel +-150 ms, raw own-template lag 15-20 ms). Fix: measure on RAW decks (gain only) against each
deck's own solo template (deckclash3_1119.deck_bars/stat, already built), and report a bar only when its xcorr r >= RMIN; edge hits are 'uncertain'.
Operates on rendered decks, so it applies identically to the default and the joint picker (no picker input).
usage: from diag_offset_v2 import deck_offsets; deck_offsets(eA, eB, n, s, e) -> dict(bars=[(mix_bar, lagA, lagB, rmin_ok)], median_ms, half_ms, n_confident, verdict)"""
import os, sys, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import deckclash_1119 as D1, deckdrift_1119 as DD, deckclash3_1119 as D3
RMIN = 0.15      # per-bar xcorr confidence; below it the bar is 'uncertain', not plotted/flagged
EDGE_MS = 90.0   # |lag| beyond this is within 30 ms of the +-120 ms search edge: always uncertain
MIN_CONF_BARS = 3
def deck_offsets(eA, eB, n, s, e, s0=0):
    c = dict(n=n, s=s, e=e, eA0=eA, eB0=eB); bars = D3.deck_bars(c, '0')
    if bars is None: return dict(verdict='unmeasured (needs >=3 solo bars each side and >=4 overlap bars)')
    ov, pA, pB = bars
    rows = []
    for (k, la, ra), (_, lb, rb) in zip(pA, pB):
        okA = np.isfinite(la) and ra >= RMIN and abs(la) < EDGE_MS; okB = np.isfinite(lb) and rb >= RMIN and abs(lb) < EDGE_MS
        rows.append((int(k + s0), float(la) if okA else None, float(lb) if okB else None))
    m, h = D3.stat(bars, RMIN, MIN_CONF_BARS)
    return dict(bars=rows, median_ms=None if not np.isfinite(m) else round(m, 1), worst_half_ms=None if not np.isfinite(h) else round(h, 1),
                n_conf=sum(1 for r in rows if r[1] is not None and r[2] is not None), verdict='measured' if np.isfinite(m) else 'uncertain (too few confident bars)')
