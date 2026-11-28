#!/usr/bin/env python3
"""Measure 3-band + fader curves on kept corpus_v2 transitions (deck_levels already stored)."""
import json, os, sys
sys.path.insert(0, '/workspace/mixes/src2')
import band_eq as B

DEST = os.path.dirname(os.path.abspath(__file__))

def main():
    rows = B.measure_corpus()
    summ = B.summarize(rows)
    # Mix 11 designed params, for the audit
    meta = json.load(open('/workspace/mixes/deliver/11/mix11_d_meta.json'))
    m11 = B.measure_mix11_designed(meta)
    def d(xs):
        return B._dist(xs)
    mix11 = dict(
        n=len(m11),
        bass_swap_frac=d([r['bass_swap_frac'] for r in m11]),
        bass_swap_len=d([r['bass_swap_len'] for r in m11]),
        bass_both_bars=d([r['bass_both_bars'] for r in m11]),
        bass_mode={k: sum(r['bass_mode']==k for r in m11) for k in ('overlap','cut')},
        mid_used=sum(r['mid_used'] for r in m11),
        high_used=sum(r['high_used'] for r in m11),
        high_span=d([r['high_span'] for r in m11]),
        high_ofs_from_bass=d([r['high_ofs_from_bass'] for r in m11]),
        high_frac=d([r['high_frac'] for r in m11]),
        swap_phrase=sum(r['swap_phrase'] for r in m11),
        swap_w=d([r['swap_w'] for r in m11]),
        blends=m11,
    )
    out = dict(note='Kept corpus_v2 (MC-dip / quarantined / unscanned excluded via pro_exclusions force=True). No audio re-fit; uses stored deck_levels. Mix 11 numbers are designed lanes from mix11_d_meta.json.',
               summary=summ, mix11=mix11)
    # compact rows: drop nothing needed for training later, but keep file smaller than raw curves
    slim = []
    for r in rows:
        if not r.get('ok'):
            slim.append(dict(id=r['id'], dj=r.get('dj'), ok=False, has_deck_levels=r.get('has_deck_levels')))
            continue
        slim.append({k: r[k] for k in r if k not in ()})
    json.dump(dict(out, rows=slim), open(os.path.join(DEST, 'band_eq_pro.json'), 'w'), indent=1)
    json.dump(dict(summary=summ, mix11={k: mix11[k] for k in mix11 if k != 'blends'}),
              open(os.path.join(DEST, 'band_eq_audit.json'), 'w'), indent=1)
    print(json.dumps(dict(summary=summ, mix11={k: mix11[k] for k in mix11 if k != 'blends'}), indent=2))

if __name__ == '__main__':
    main()
