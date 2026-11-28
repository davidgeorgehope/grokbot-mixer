"""BAND_EQ measurer: synthetic mixer curves plus the off-by-default flag."""
import os, sys, numpy as np
sys.path.insert(0, '/workspace/mixes/src2')
import band_eq as B


def test_off_by_default_and_rollback_wins():
    assert not B.flag_on({})
    assert B.flag_on({'BAND_EQ': '1'})
    assert not B.flag_on({'BAND_EQ': '1', 'BAND_EQ_OFF': '1'})


def _ramp(n, start, width, up, hold=0.0, floor=-40.0):
    x = np.full(n, hold if up else 0.0 if not up else hold)
    # outgoing starts at 0 dB and falls; incoming starts at floor and rises
    if up:
        x = np.full(n, floor, float)
        for i in range(n):
            if i < start:
                x[i] = floor
            elif i >= start + width:
                x[i] = hold
            else:
                u = (i - start) / width
                g = (1 - np.cos(np.pi * u)) / 2
                x[i] = floor + (hold - floor) * g
    else:
        x = np.zeros(n, float)
        for i in range(n):
            if i < start:
                x[i] = 0.0
            elif i >= start + width:
                x[i] = floor
            else:
                u = (i - start) / width
                g = (1 + np.cos(np.pi * u)) / 2
                x[i] = floor * (1 - g)  # 0 -> floor
    return x.tolist()


def _dl(n=32, bass_start=10, bass_w=6, mid_start=6, mid_w=16, high_out_start=6, high_w=4, high_in_start=14):
    """A 32-bar blend: bass swaps in 6 bars at bar 10, mids follow a long fader,
    outgoing highs cut earlier, incoming highs open later — like a mixer, not one fader."""
    # fader / 'all': incoming rises 0-24, outgoing falls 8-28 (long cross)
    all_a = _ramp(n, 8, 20, up=False)
    all_b = _ramp(n, 0, 24, up=True, hold=0.0)
    bass_a = _ramp(n, bass_start, bass_w, up=False)
    bass_b = _ramp(n, bass_start, bass_w, up=True, hold=0.0)
    mids_a = _ramp(n, mid_start, mid_w, up=False)
    mids_b = _ramp(n, mid_start, mid_w, up=True, hold=0.0)
    highs_a = _ramp(n, high_out_start, high_w, up=False)
    highs_b = _ramp(n, high_in_start, high_w, up=True, hold=0.0)
    return dict(n_bars=n, bar_sec=1.379, hop=5512, sr=22050,
                all=dict(a=all_a, b=all_b), bass=dict(a=bass_a, b=bass_b),
                mids=dict(a=mids_a, b=mids_b), highs=dict(a=highs_a, b=highs_b))


def test_measures_independent_bass_mid_high_on_a_known_swap():
    m = B.measure_levels(_dl())
    assert m is not None
    # bass swap near bar 10, mid-blend, overlap (both lows present during the 3-bar handoff)
    assert m['bass_swap_bar'] is not None and 10 <= m['bass_swap_bar'] <= 16
    assert 0.2 <= m['bass_swap_frac'] <= 0.6
    assert m['bass_mode'] == 'overlap'
    assert m['bass_both_bars'] >= 2
    # outgoing highs cut before outgoing mids, incoming highs open after incoming bass
    assert m['highs']['out_cut_bar'] is not None and m['mids']['out_cut_bar'] is not None
    assert m['highs']['out_cut_bar'] < m['mids']['out_cut_bar']
    assert m['highs']['in_arrive_bar'] is not None and m['bass']['in_arrive_bar'] is not None
    assert m['highs']['in_arrive_bar'] > m['bass']['in_arrive_bar']
    assert 'out_high_cut' in m['move_order'] and 'in_low_open' in m['move_order']


def test_hard_bass_cut_is_labelled_cut_not_overlap():
    # outgoing bass gone before incoming bass arrives (1-bar gap)
    n = 24
    bass_a = _ramp(n, 8, 2, up=False)
    bass_b = _ramp(n, 12, 2, up=True, hold=0.0)
    all_a = _ramp(n, 6, 12, up=False)
    all_b = _ramp(n, 6, 12, up=True, hold=0.0)
    dl = dict(n_bars=n, all=dict(a=all_a, b=all_b), bass=dict(a=bass_a, b=bass_b),
              mids=dict(a=all_a, b=all_b), highs=dict(a=all_a, b=all_b))
    m = B.measure_levels(dl)
    assert m is not None
    assert m['bass_mode'] == 'cut'
    assert m['bass_both_full_bars'] == 0


def test_measure_mix11_designed_reads_lanes_and_sees_no_mid():
    import json
    meta = json.load(open('/workspace/mixes/deliver/11/mix11_d_meta.json'))
    rows = B.measure_mix11_designed(meta)
    assert len(rows) == 24
    assert all(r['swap_w'] == 3.0 for r in rows)
    assert all(r['bass_swap_len'] == 4.0 for r in rows)
    assert all(r['bass_both_bars'] == 2.0 for r in rows)
    assert all(r['bass_mode'] == 'overlap' for r in rows)
    assert not any(r['mid_used'] for r in rows)
    fracs = sorted(set(r['bass_swap_frac'] for r in rows))
    assert 3 <= len(fracs) <= 8  # phrase-snap jumps, not a learned per-pair curve


def test_knob_identification_on_a_mixer_move():
    # outgoing mid knob cut at bar 12 while its bass/high stay with the fader
    dl = _dl()
    k = B.measure_knobs(dl)
    assert k is not None and set(B.BANDS) <= set(k)
    v = B.param_vec(k)
    assert v.shape == (len(B.PARAMS),)


def test_lanes_are_independent_unity_at_edges_and_boost_within_mixer_range():
    p = {n: 0.0 for n in ('.'.join(x) for x in B.PARAMS)}
    p.update({'bass.pair.swap_frac': 0.4, 'bass.pair.both_full_frac': 0.1, 'bass.out.end_db': -40, 'bass.out.centre_frac': 0.3, 'bass.out.width_frac': 0.1,
              'bass.inn.start_db': -40, 'bass.inn.centre_frac': 0.6, 'bass.inn.width_frac': 0.1,
              'mids.out.end_db': -12, 'mids.out.centre_frac': 0.7, 'mids.out.width_frac': 0.3,
              'highs.inn.start_db': -9, 'highs.inn.centre_frac': 0.2, 'highs.inn.width_frac': 0.05})
    L = B.build_lanes(p, 100, 16)
    o, i = L['out'], L['inn']
    assert set(o) == set(i) == {'low', 'mid', 'high'}
    for side in (o, i):
        for pts in side.values():
            assert all(0 <= v <= 10 ** (B.BOOST_DB / 20) + 1e-9 for _, v in pts)
    assert o['low'][0][1] == 1.0 and i['low'][-1][1] == 1.0 and i['high'][-1][1] == 1.0
    # bass: outgoing still up and incoming already open at the learned swap (no hole), swap at 0.4*16 = bar 106.4
    at = lambda pts, bar: float(np.interp(bar, [q[0] for q in pts], [q[1] for q in pts]))
    assert at(o['low'], 106.4) > 0.9 and at(i['low'], 106.4) > 0.9   # both lows full right at the swap (learned overlap)
    for bar in np.arange(100, 116, 0.25):  # never a bass hole: at least one deck's lows near full
        assert max(at(o['low'], bar), at(i['low'], bar)) > 0.5
    assert at(o['low'], 115.5) == 0.0
    # mid knob independent of the bass: still full at the bass swap, cut late
    assert at(o['mid'], 106.4) > 0.95 and at(o['mid'], 115) < 0.4


def test_missing_pack_fails_loudly(tmp_path):
    import pytest
    B._PK.clear()
    with pytest.raises(B.BandEqError):
        B.pack(str(tmp_path))


def test_choose_spreads_templates_by_pro_rate():
    import json
    P = B.pack(); rate = np.array(P['rates'])
    sa = json.load(open('/workspace/mixes/protrans/corpus_v2/features/kortoo_zT3_wpFES4k__01.json'))['track_a']['sections']
    sb = json.load(open('/workspace/mixes/protrans/corpus_v2/features/kortoo_zT3_wpFES4k__01.json'))['track_b']['sections']
    usage = {}
    for _ in range(40):
        c = B.choose(sa, sb, 80, 16, 16, usage)
        assert set(c['params']) == set(P['params'])
    share = np.array([usage.get(k, 0) for k in range(P['K'])]) / 40
    assert np.all(share <= rate + 0.15)  # one identical pair repeated: no template runs away from its pro rate


def test_ride_up_is_measured_as_a_boost_not_a_cut_of_the_other_bands():
    n = 24; z = [0.0] * n
    hi = [0.0] * 8 + [4.0] * 8 + [0.0] * 8          # outgoing highs ridden +4 dB while the deck is at full
    dl = dict(n_bars=n, all=dict(a=z, b=[-40.0] * 8 + z[8:]), bass=dict(a=z, b=[-40.0] * 8 + z[8:]),
              mids=dict(a=z, b=[-40.0] * 8 + z[8:]), highs=dict(a=hi, b=[-40.0] * 8 + z[8:]))
    fa, fb, K = B.knob_curves(dl, 8, 22)
    assert K['highs'][0][10:14].max() > 3 and abs(K['mids'][0][10:14]).max() < 1e-6 and abs(fa[10:14]).max() < 1e-6


def test_pair_features_identical_on_corpus_and_live_sections():
    import json
    sa = json.load(open('/workspace/mixes/protrans/corpus_v2/features/kortoo_zT3_wpFES4k__01.json'))['track_a']['sections']
    live = {k: sa[k] for k in B.LIVE_KEYS if k in sa}          # what src2/sections.get provides
    assert np.allclose(B.pair_feats(sa, sa, 40, 0, 16), B.pair_feats(live, live, 40, 0, 16), equal_nan=True)
