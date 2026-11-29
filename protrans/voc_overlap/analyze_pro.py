#!/usr/bin/env python3
"""What distinguishes pro blends where both decks have vocals from actual clashes.

Uses the existing Demucs bar-level vocal-stem energies in /workspace/scratch/v1pro
(the same measurement as protrans/v1_pro_check.py / checks.vocal_bars) plus fitted
per-bar mid/high deck levels from corpus_v2. MC/quarantine/unscanned blends are
dropped via pro_exclusions.excluded_ids(force=True).

Does not change any engine threshold. Writes:
  protrans/results/voc_overlap_pro.json
"""
from __future__ import annotations
import json, os, sys, glob, math
import numpy as np

ROOT = '/workspace/mixes'
sys.path.insert(0, f'{ROOT}/protrans')
sys.path.insert(0, f'{ROOT}/protrans/replica')
import pro_exclusions as EX
import eval_gate as EG

W = '/workspace/scratch/v1pro'
FEAT = f'{ROOT}/protrans/corpus_v2/features'
REL, VG, FLOOR = 12.0, 0.3, -45.0
LEAD_DB = 6.0          # within this of own p95 => lead vocal
BACK_DB = 12.0         # at least this below own p95 (but still present) => backing/ad-lib
DUCK_GAIN = VG         # same audible-gain rule as V1


def _lin(db):
    return 10 ** (np.asarray(db, float) / 20.0)


def one(fid):
    f = json.load(open(f'{FEAT}/{fid}.json'))
    dl = f['deck_levels']
    s, _, _ = EG.entry_from_curves(dl['all']['a'], dl['all']['b'])
    cue = f['cue']
    n = int(dl['n_bars'])
    A = json.load(open(f'{W}/{fid}_a.json'))
    B = json.load(open(f'{W}/{fid}_b.json'))
    ra = float(np.percentile(A['bars'], 95))
    rb = float(np.percentile(B['bars'], 95))
    tha, thb = max(ra - REL, FLOOR), max(rb - REL, FLOOR)
    ga = np.maximum(dl['mids']['a'], dl['highs']['a'])
    gb = np.maximum(dl['mids']['b'], dl['highs']['b'])
    la, lb = _lin(ga), _lin(gb)

    rows = []
    for i in range(int(s), n):
        ka = int(round(cue['outgoing_bar'] + i - s)) - A['k0']
        kb = int(round(cue['incoming_bar'] + i - s)) - B['k0']
        if not (0 <= ka < len(A['bars']) and 0 <= kb < len(B['bars'])):
            continue
        ea, eb = float(A['bars'][ka]), float(B['bars'][kb])
        a_src = ea > tha
        b_src = eb > thb
        a_aud = float(la[i]) > DUCK_GAIN
        b_aud = float(lb[i]) > DUCK_GAIN
        a_v1 = a_src and a_aud
        b_v1 = b_src and b_aud
        a_lead = a_src and (ea > ra - LEAD_DB)
        b_lead = b_src and (eb > rb - LEAD_DB)
        a_back = a_src and (ea <= ra - BACK_DB)
        b_back = b_src and (eb <= rb - BACK_DB)
        rel_ab = ea - eb  # positive => A louder
        kind = 'none'
        if a_v1 and b_v1:
            if a_lead and b_lead:
                kind = 'both_lead'
            elif (a_lead and b_back) or (b_lead and a_back):
                kind = 'lead_backing'
            else:
                kind = 'both_present'  # both audible vocals, neither clearly lead+backing
        elif a_src and b_src and not (a_aud and b_aud):
            kind = 'ducked'  # both sources singing, pro has one (or both) mid/high down
        elif a_v1 or b_v1:
            kind = 'solo'
        rows.append(dict(
            i=i, rel=i - int(s),
            ea=ea, eb=eb, ga=float(ga[i]), gb=float(gb[i]),
            la=float(la[i]), lb=float(lb[i]),
            a_src=a_src, b_src=b_src, a_aud=a_aud, b_aud=b_aud,
            a_v1=a_v1, b_v1=b_v1, a_lead=a_lead, b_lead=b_lead,
            a_back=a_back, b_back=b_back, kind=kind, rel_ab=rel_ab,
        ))

    def count(pred):
        return int(sum(1 for r in rows if pred(r)))

    v1 = count(lambda r: r['a_v1'] and r['b_v1'])
    both_src = count(lambda r: r['a_src'] and r['b_src'])
    ducked = count(lambda r: r['kind'] == 'ducked')
    both_lead = count(lambda r: r['kind'] == 'both_lead')
    lead_back = count(lambda r: r['kind'] == 'lead_backing')
    both_pres = count(lambda r: r['kind'] == 'both_present')
    solo_a = count(lambda r: r['a_v1'] and not r['b_v1'])
    solo_b = count(lambda r: r['b_v1'] and not r['a_v1'])
    xor = solo_a + solo_b
    any_voc = v1 + xor
    # longest simultaneous V1 run
    run = mx = 0
    for r in rows:
        if r['a_v1'] and r['b_v1']:
            run += 1
            mx = max(mx, run)
        else:
            run = 0
    # alternation: among bars with any V1 vocal, share that are xor (only one deck)
    xor_frac = (xor / any_voc) if any_voc else None
    # mid/high gain on V1-overlap bars
    v1_rows = [r for r in rows if r['a_v1'] and r['b_v1']]
    def mean(xs):
        return float(np.mean(xs)) if xs else None
    gain_min = mean([min(r['la'], r['lb']) for r in v1_rows])
    gain_ratio = mean([max(r['la'], r['lb']) / max(min(r['la'], r['lb']), 1e-6) for r in v1_rows])
    voc_db_diff = mean([abs(r['rel_ab']) for r in v1_rows])
    # mid duck on both-source bars (how far the quieter deck is pulled)
    src_rows = [r for r in rows if r['a_src'] and r['b_src']]
    quieter_gain = mean([min(r['la'], r['lb']) for r in src_rows])

    # blend-level class (the thing we'd price)
    if v1 == 0 and ducked == 0:
        bclass = 'no_overlap'
    elif v1 == 0 and ducked > 0:
        bclass = 'ducked_only'          # sources overlap, pro ducked one out of the mix
    elif xor_frac is not None and xor_frac >= 0.6 and both_lead <= 2:
        bclass = 'call_response'        # mostly take turns
    elif both_lead >= 4 and both_lead >= 0.5 * max(v1, 1):
        bclass = 'both_lead'
    elif lead_back >= v1 / 2 and v1 > 0:
        bclass = 'lead_backing'
    else:
        bclass = 'mixed_overlap'

    sa, sb = f['track_a']['sections'], f['track_b']['sections']
    return dict(
        id=fid, dj=f['dj'], pair=f.get('pair'),
        overlap_bars=f.get('overlap_bars'),
        out_sec=f['cue'].get('outgoing_section'),
        in_sec=f['cue'].get('incoming_section'),
        n_meas=len(rows),
        v1_bars=v1, both_src_bars=both_src, ducked_bars=ducked,
        both_lead_bars=both_lead, lead_backing_bars=lead_back,
        both_present_bars=both_pres, xor_bars=xor,
        solo_a=solo_a, solo_b=solo_b, max_v1_run=mx,
        xor_frac=None if xor_frac is None else round(xor_frac, 3),
        v1_gain_min=None if gain_min is None else round(gain_min, 3),
        v1_gain_ratio=None if gain_ratio is None else round(gain_ratio, 3),
        v1_voc_db_diff=None if voc_db_diff is None else round(voc_db_diff, 2),
        src_quieter_gain=None if quieter_gain is None else round(quieter_gain, 3),
        bclass=bclass,
        ra=round(ra, 2), rb=round(rb, 2),
        out_bar=f['cue']['outgoing_bar'], in_bar=f['cue']['incoming_bar'],
        out_to_outro=(sa.get('outro_start') or 0) - f['cue']['outgoing_bar'],
        in_from_intro=f['cue']['incoming_bar'] - (sb.get('intro_end') or 0),
    )


def pct(xs, p):
    xs = [x for x in xs if x is not None]
    return None if not xs else float(np.percentile(xs, p))


def main():
    ex = EX.excluded_ids(force=True)
    fids = []
    skipped = []
    for pa in sorted(glob.glob(f'{W}/*_a.json')):
        fid = os.path.basename(pa)[:-7]
        if not os.path.exists(f'{W}/{fid}_b.json'):
            continue
        if fid in ex:
            skipped.append(dict(id=fid, reason=EX.reasons().get(fid)))
            continue
        fids.append(fid)
    rows = [one(fid) for fid in fids]
    from collections import Counter, defaultdict
    classes = Counter(r['bclass'] for r in rows)
    n = len(rows)
    rates = {k: round(v / n, 4) for k, v in classes.items()}
    # -ln(p / max p) nats vs the modal class
    pmax = max(rates.values()) if rates else 1
    nats = {k: round(-math.log(max(p, 1e-3) / pmax), 4) for k, p in rates.items()}

    def dist(key, pred=None):
        xs = [r[key] for r in rows if pred is None or pred(r)]
        xs = [x for x in xs if x is not None]
        if not xs:
            return {}
        return dict(n=len(xs), mean=round(float(np.mean(xs)), 3),
                    p50=round(pct(xs, 50), 3), p75=round(pct(xs, 75), 3),
                    p90=round(pct(xs, 90), 3), p95=round(pct(xs, 95), 3),
                    max=round(float(max(xs)), 3))

    overlap = [r for r in rows if r['v1_bars'] > 0]
    noov = [r for r in rows if r['v1_bars'] == 0]
    # how much of V1 "clash" is actually both-lead vs other
    v1_sum = sum(r['v1_bars'] for r in rows) or 1
    out = dict(
        n=n, skipped_excluded=skipped,
        note='n is admitted pro blends with Demucs blend-crop stems (src2/st wavs on box). '
             'corpus_v2 has 1339 features but only 66 currently have both source wavs; 50 already had stems; 1 MC-dip excluded.',
        class_counts=dict(classes), class_rates=rates, class_nats=nats,
        v1_bars=dist('v1_bars'),
        v1_bars_when_overlap=dist('v1_bars', lambda r: r['v1_bars'] > 0),
        both_lead_bars=dist('both_lead_bars'),
        ducked_bars=dist('ducked_bars'),
        xor_frac_when_overlap=dist('xor_frac', lambda r: r['v1_bars'] > 0),
        max_v1_run=dist('max_v1_run'),
        v1_voc_db_diff=dist('v1_voc_db_diff', lambda r: r['v1_bars'] > 0),
        v1_gain_ratio=dist('v1_gain_ratio', lambda r: r['v1_bars'] > 0),
        share_of_v1_bars=dict(
            both_lead=round(sum(r['both_lead_bars'] for r in rows) / v1_sum, 3),
            lead_backing=round(sum(r['lead_backing_bars'] for r in rows) / v1_sum, 3),
            both_present=round(sum(r['both_present_bars'] for r in rows) / v1_sum, 3),
        ),
        n_with_v1=len(overlap), n_without_v1=len(noov),
        fail_rate_any_v1=round(len(overlap) / n, 3),
        fail_rate_both_lead_ge4=round(sum(r['both_lead_bars'] >= 4 for r in rows) / n, 3),
        # p95 of both-lead bars (stricter clash) vs raw V1
        both_lead_p95=pct([r['both_lead_bars'] for r in rows], 95),
        v1_p95=pct([r['v1_bars'] for r in rows], 95),
        by_class={k: dict(n=classes[k],
                          v1=dist('v1_bars', lambda r, k=k: r['bclass'] == k),
                          both_lead=dist('both_lead_bars', lambda r, k=k: r['bclass'] == k),
                          xor_frac=dist('xor_frac', lambda r, k=k: r['bclass'] == k),
                          voc_db_diff=dist('v1_voc_db_diff', lambda r, k=k: r['bclass'] == k and r['v1_bars'] > 0),
                          djs=dict(Counter(r['dj'] for r in rows if r['bclass'] == k)))
                  for k in classes},
        long_v1=[ {k: r[k] for k in ('id','dj','pair','v1_bars','both_lead_bars','lead_backing_bars',
                                     'ducked_bars','xor_frac','max_v1_run','v1_voc_db_diff','bclass',
                                     'out_sec','in_sec')}
                  for r in sorted(rows, key=lambda r: -r['v1_bars'])[:8] ],
        rows=rows,
    )
    dest = f'{ROOT}/protrans/results/voc_overlap_pro.json'
    json.dump(out, open(dest, 'w'), indent=1)
    # compact print
    show = {k: out[k] for k in out if k != 'rows'}
    print(json.dumps(show, indent=2))
    print('wrote', dest)


if __name__ == '__main__':
    main()
