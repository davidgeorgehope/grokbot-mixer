"""BAND_EQ measurer: synthetic mixer curves plus the on-by-default flag and rollback."""
import os, sys, json, pytest, numpy as np
sys.path.insert(0, '/workspace/mixes/src2')
import band_eq as B


def test_on_by_default_and_rollback_wins():
    assert B.flag_on({})
    assert B.flag_on({'BAND_EQ': '1'})
    assert not B.flag_on({'BAND_EQ_OFF': '1'})
    assert not B.flag_on({'BAND_EQ': '1', 'BAND_EQ_OFF': '1'})
    assert not B.flag_on({'BAND_EQ': '0'})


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
    # crossfader crosses at bar 8 of 16; swap 1.6 bars before it -> bar 106.4 (same geometry as the v2 test)
    p.update({'bass.pair.swap_vs_fader': -1.6, 'bass.pair.both_full_bars': 1.6, 'bass.out.end_db': -40, 'bass.out.centre_rel': -3.2, 'bass.out.width_bars': 1.6,
              'bass.inn.start_db': -40, 'bass.inn.centre_rel': 1.6, 'bass.inn.width_bars': 1.6,
              'mids.out.end_db': -12, 'mids.out.centre_rel': 3.2, 'mids.out.width_bars': 4.8,
              'highs.inn.start_db': -9, 'highs.inn.centre_rel': -4.8, 'highs.inn.width_bars': 0.8})
    p.update({'fader.out.hold_db': -3.0, 'fader.out.centre_rel': 5.0, 'fader.out.width_bars': 1.0,
              'fader.inn.hold_db': -2.0, 'fader.inn.centre_rel': -5.0, 'fader.inn.width_bars': 1.0})
    L = B.build_lanes(p, 100, 16, 8.0)
    o, i = L['out'], L['inn']
    assert set(o) == set(i) == {'gain', 'low', 'mid', 'high'}
    # channel faders: outgoing 1 -> 0 and incoming 0 -> 1, monotonic, within X1's 3 dB per beat (levels floored at -24 dB)
    bars = np.arange(100, 116 + 1e-9, 1 / 16)
    for side, up in ((o, False), (i, True)):
        g = np.interp(bars, [q[0] for q in side['gain']], [q[1] for q in side['gain']])
        assert (np.diff(g) >= -1e-9).all() if up else (np.diff(g) <= 1e-9).all()
        assert abs(g[0] - (0 if up else 1)) < 1e-6 and abs(g[-1] - (1 if up else 0)) < 1e-6
        db = np.maximum(20 * np.log10(np.maximum(g, 1e-6)), -24.0)
        assert np.abs(db[4:] - db[:-4]).max() <= 3.0
    assert L['fader']['out']['stretched'] and L['fader']['inn']['stretched']   # a 1-bar pro slam is slowed to the X1 limit
    for side in (o, i):
        for k, pts in side.items():
            if k == 'gain':
                continue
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


def test_choose_spreads_templates_by_pro_rate(monkeypatch):
    import json
    # v3 8-template pack only (default pack is now length-aware v4, which has no rates)
    monkeypatch.setenv('BAND_EQ_PACK', B.PACK_V3_DIR)
    B._PK.clear()
    P = B.pack(); rate = np.array(P['rates'])
    sa = json.load(open('/workspace/mixes/protrans/corpus_v2/features/kortoo_zT3_wpFES4k__01.json'))['track_a']['sections']
    sb = json.load(open('/workspace/mixes/protrans/corpus_v2/features/kortoo_zT3_wpFES4k__01.json'))['track_b']['sections']
    usage = {}
    for _ in range(40):
        c = B.choose(sa, sb, 80, 16, 16, usage)
        assert set(c['params']) == set(P['params'])
    share = np.array([usage.get(k, 0) for k in range(P['K'])]) / 40
    assert np.all(share <= rate + 0.15)  # one identical pair repeated: no template runs away from its pro rate
    B._PK.clear()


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


def test_v3_handoff_is_a_change_point_robust_to_a_late_outgoing_pop():
    dl = _dl(); n = dl['n_bars']
    h = B.handoffs(dl)
    assert h['bass_swap'] is not None and 9 <= h['bass_swap'] <= 16
    pop = json.loads(json.dumps(dl))
    for band in ('all', 'bass'):
        pop[band]['a'][n - 4:n - 2] = [6.0, 6.0]   # the outgoing deck pops back late (the Wxd artifact)
    assert abs(B.handoffs(pop)['bass_swap'] - h['bass_swap']) <= 1
    q = B.quality(pop)
    assert not q['ok'] and any('back on top' in r for r in q['reasons'])


def test_v3_incoming_on_top_all_clip_is_censored_not_zero():
    dl = _dl(); dl['bass']['b'] = [0.0] * dl['n_bars']; dl['bass']['a'] = [-20.0] * dl['n_bars']
    assert B.handoffs(dl)['bass_swap'] is None


def test_xcross_anchors_on_the_crossfader_half_point():
    t = dict(a='A', b='B', start_bar=100.0, xfader=[[100, 0.0], [104, 0.25], [108, 0.75], [116, 1.0]])
    assert abs(B.xcross(t) - 6.0) < 1e-9
    with pytest.raises(B.BandEqError):
        B.xcross(dict(a='A', b='B', start_bar=0.0, xfader=[[0, 0.0], [8, 0.4]]))


def _two_decks():
    A = dict(id='A', start_bar=0, full_map=[[k, 'mix'] for k in range(100, 164)], auto={})
    Bd = dict(id='B', start_bar=48, full_map=[[k, 'mix'] for k in range(0, 96)], auto={})
    xs = [[48 + k / 4, min(1.0, k / 64)] for k in range(65)]
    t = dict(a='A', b='B', start_bar=48.0, end_bar=64.0, xfader=xs, tech='16-bar crossfader blend')
    sec = lambda _id: dict(drop1=32, drops=[[32, 96]], outro_start=128, intro_end=16, music_end=160, n_bars=164)
    return [A, Bd], [t], sec


def _loud_lows(_id):
    """Incoming already at body (flat 0 dB): cut stays on the fader-cross anchor."""
    return np.zeros(256, float)


def test_engine_renders_the_joint_pickers_record_exactly_and_fails_on_a_stale_one():
    decks, trans, sec = _two_decks(); P = B.pack()
    ch = B.choose(sec('A'), sec('B'), 148.0, 0.0, 16.0, {}, P)
    rec = dict(template=ch['template'], score=ch['score'], params=ch['params'], version=P['version'])
    env = {'BAND_EQ_PICK': json.dumps({'A>B': rec})}
    run = B.apply_engine(decks, trans, sec, env=env, lows_of=_loud_lows)
    assert trans[0]['band_eq']['src'] == 'joint' and trans[0]['band_eq']['template'] == ch['template']
    assert run['n_learned'] == 1 and 'xfader_planned' in trans[0]
    assert {'gain', 'low', 'mid', 'high'} <= set(decks[0]['auto']) and {'gain', 'low'} <= set(decks[1]['auto'])
    x = [q[1] for q in trans[0]['xfader']]; assert x[0] == 0.0 and x[-1] == 1.0 and all(b_ >= a_ for a_, b_ in zip(x, x[1:]))
    decks, trans, sec = _two_decks()
    with pytest.raises(B.BandEqError):   # record for a blend that is not in this run
        B.apply_engine(decks, trans, sec, env={'BAND_EQ_PICK': json.dumps({'A>C': rec})}, lows_of=_loud_lows)
    decks, trans, sec = _two_decks()
    with pytest.raises(B.BandEqError):   # record from another pack version
        B.apply_engine(decks, trans, sec, env={'BAND_EQ_PICK': json.dumps({'A>B': dict(rec, version='old')})}, lows_of=_loud_lows)


def test_joint_picker_attaches_a_learned_record_to_every_ranked_window():
    sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans']
    import ridegate_live as R, joint_picker as JP
    r = next(r for r in R.load_all_built() if r['id'] == 'joe_syntax_hospital__09')
    assert 'band_eq' not in JP.decide_live(r, {'BAND_EQ_OFF': '1'})
    d = JP.decide_live(r, {})  # on by default
    assert all(c['band_eq']['version'] == B.pack()['version'] and set(c['band_eq']['params']) == set(B.pack()['params']) for c in d['ranked'])


def test_fader_with_no_room_to_hold_is_one_legal_move():
    # Mix 11 dry I9QG: incoming hold -9 dB, final rise 10 bars wide, cross 6 bars in -> the two moves overlapped (3.2 dB/beat)
    p = {n: 0.0 for n in ('.'.join(x) for x in B.PARAMS)}
    p.update({'fader.inn.hold_db': -9.16, 'fader.inn.centre_rel': -8.0, 'fader.inn.width_bars': 10.0,
              'fader.out.hold_db': -2.6, 'fader.out.centre_rel': 19.2, 'fader.out.width_bars': 1.0})
    L = B.build_lanes(p, 0, 32, 6.0)
    assert L['fader']['inn']['merged']
    bars = np.arange(0, 32 + 1e-9, 1 / 16)
    for side in ('out', 'inn'):
        g = np.interp(bars, [q[0] for q in L[side]['gain']], [q[1] for q in L[side]['gain']])
        db = np.maximum(20 * np.log10(np.maximum(g, 1e-6)), -24.0)
        assert np.abs(db[4:] - db[:-4]).max() <= 3.0
    # 3 dB/bar gradual-tail rule (issue #50): Mix 11 late-hold faders used to dump 6-10 dB in one bar
    db_bar = np.abs(db[16:] - db[:-16]) if len(db) > 16 else np.abs(np.diff(db))
    assert db_bar.max() <= 3.0 + 1e-6


def test_fader_lanes_never_exceed_three_db_per_bar():
    """Late or narrow learned faders are stretched / recentred so the outgoing fall stays <= 3 dB/bar above -24 dB."""
    p = {n: 0.0 for n in ('.'.join(x) for x in B.PARAMS)}
    p.update({'fader.out.hold_db': -0.23, 'fader.out.centre_rel': 20.0, 'fader.out.width_bars': 1.0,
              'fader.inn.hold_db': -6.03, 'fader.inn.centre_rel': -8.0, 'fader.inn.width_bars': 1.0,
              'bass.pair.both_full_bars': 3.748, 'bass.out.width_bars': 3.0, 'bass.inn.width_bars': 1.0})
    for X, xc in ((16.0, 8.0), (32.0, 9.0)):
        L = B.build_lanes(p, 100.0, X, xc, in_bass=dict(kind='never', at=None, src_bar=None))
        assert L['fader']['out']['width'] >= min(B.fader_wmin(B.FADER_SPAN), X - 2.0) - 0.01
        assert L['bass_cut'][1] - L['bass_cut'][0] <= X / 2 + 1e-6
        bars = np.arange(100.0, 100.0 + X + 1e-9, 1.0)
        g = np.interp(bars, [q[0] for q in L['out']['gain']], [q[1] for q in L['out']['gain']])
        db = 20 * np.log10(np.maximum(g, 1e-9))
        steep = [float(x) for x, v in zip(np.diff(db), db[1:]) if v > -24 and x < -3 - 1e-6]
        assert not steep, (X, steep, L['fader'])


V4 = '/workspace/mixes/protrans/replica/band_eq/pack_v4'


def test_wmedian_weights_by_length_and_fails_loudly():
    v, L = [0.0, 0.0, 10.0, 10.0], [16, 16, 32, 32]
    assert B.wmedian(v, L, 16, 2.0) == 0.0 and B.wmedian(v, L, 32, 2.0) == 10.0
    with pytest.raises(B.BandEqError):
        B.wmedian([np.nan, np.nan], [16, 32], 16, 2.0)


def test_v4_length_pack_learns_different_curves_for_short_and_long_blends():
    P = B.pack(V4); sa = dict(drop1=32, drops=[[32, 96], [128, 192]], outro_start=192, intro_end=16, music_end=224, n_bars=224)
    c16, c32 = (B.choose(sa, sa, 192 - X, 16, X, {}, P) for X in (16.0, 32.0))
    assert c16['template'] is None and set(c16['params']) == set(P['params'])
    j = P['params'].index('bass.out.end_db')
    assert c32['params']['bass.out.end_db'] == pytest.approx(np.clip(B.wmedian(P['_V'][:, j], P['_L'], 32.0, P['h'][j]), P['p5'][j], P['p95'][j]))
    assert c32['params']['bass.out.end_db'] < c16['params']['bass.out.end_db'] - 6   # long-blend pros cut the outgoing bass; short ones barely do
    assert c32['params']['fader.out.centre_rel'] > c16['params']['fader.out.centre_rel']   # and keep the outgoing fader up longer


def test_v4_joint_record_renders_exactly(monkeypatch):
    monkeypatch.setenv('BAND_EQ_PACK', V4)
    decks, trans, sec = _two_decks(); P = B.pack()
    ch = B.choose(sec('A'), sec('B'), 148.0, 0.0, 16.0, {}, P)
    rec = dict(template=ch['template'], score=ch['score'], params=ch['params'], version=P['version'])
    run = B.apply_engine(decks, trans, sec, env={'BAND_EQ_PICK': json.dumps({'A>B': rec})}, lows_of=_loud_lows)
    assert run['version'] == P['version'] and trans[0]['band_eq']['src'] == 'joint'
    assert trans[0]['band_eq']['params'] == {k: round(v, 3) for k, v in ch['params'].items()}


def test_source_bass_entry_finds_liquid23_drop_after_the_quiet_predrop():
    # YaDwXxH-b4A, the incoming track on liquiddnbftw_m6m836_Ic7M__23: cued at source bar 32,
    # quiet pre-drop at 44-46, drop body at 48. The v4 cut landed on bars 44-46 and pumped.
    lo = np.array(json.load(open('/workspace/mixes/src2/st/YaDwXxH-b4A.json'))['bar']['low'], float)
    bar, kind = B.source_bass_entry(lo, 32, 64)
    assert kind == 'first' and bar == 48
    # already in the drop
    bar, kind = B.source_bass_entry(lo, 48, 80)
    assert kind == 'already' and bar == 48
    # window that never reaches the drop
    bar, kind = B.source_bass_entry(lo, 0, 16)
    assert kind == 'never' and bar is None


def test_outgoing_bass_cut_waits_for_a_mid_window_incoming_entry():
    p = {n: 0.0 for n in ('.'.join(x) for x in B.PARAMS)}
    # 32-bar v4-like long blend: fader crosses at bar 8, v4 would cut outgoing bass ~1-4 bars after that
    p.update({'bass.pair.swap_vs_fader': 0.0, 'bass.pair.both_full_bars': 3.55, 'bass.out.end_db': -13.54,
              'bass.out.centre_rel': 0.99, 'bass.out.width_bars': 3.0, 'bass.inn.start_db': -5.59,
              'bass.inn.end_db': 0.0, 'bass.inn.centre_rel': 0.0, 'bass.inn.width_bars': 1.0,
              'fader.out.hold_db': -0.23, 'fader.out.centre_rel': 20.0, 'fader.out.width_bars': 1.0,
              'fader.inn.hold_db': -5.76, 'fader.inn.centre_rel': -8.0, 'fader.inn.width_bars': 1.0})
    at = lambda pts, bar: float(np.interp(bar, [q[0] for q in pts], [q[1] for q in pts]))
    # without a mid-window entry (already-present): cut still follows the fader-cross (bar 8 + overlap)
    L0 = B.build_lanes(p, 160, 32, 8.0, in_bass=dict(kind='already', at=0.0, src_bar=32.0))
    assert L0['cut_anchor'] == 'fader_cross'
    # mid-window entry at blend bar 16 (liquid__23 drop): outgoing lows must still be up through the
    # quiet pre-drop (bars 12-15) and only fall after the entry + learned overlap
    L = B.build_lanes(p, 160, 32, 8.0, in_bass=dict(kind='first', at=16.0, src_bar=48.0))
    assert L['cut_anchor'] == 'in_bass'
    for b in (160 + 12, 160 + 14, 160 + 15, 160 + 16):
        assert at(L['out']['low'], b) > 0.9, (b, at(L['out']['low'], b))
    # after entry + both_full_bars (~3.55) + half width, outgoing bass is down
    assert at(L['out']['low'], 160 + 16 + 3.55 + 2.0) < 0.5
    # never: stays on the fader-cross anchor (explicit, not a swallowed error)
    Ln = B.build_lanes(p, 160, 32, 8.0, in_bass=dict(kind='never', at=None, src_bar=None))
    assert Ln['cut_anchor'] == 'fader_cross'


def test_apply_engine_requires_lows_and_logs_the_in_bass_anchor():
    decks, trans, sec = _two_decks(); P = B.pack()
    with pytest.raises(B.BandEqError, match='lows_of'):
        B.apply_engine(decks, trans, sec, env={})
    # incoming lows quiet until source bar 16 of this 16-bar blend (deck B maps mix 48 -> source 0)
    lo = np.full(96, -40.0); lo[16:] = 0.0
    run = B.apply_engine(decks, trans, sec, env={}, lows_of=lambda _id: lo)
    be = trans[0]['band_eq']
    assert run['n_learned'] == 1
    assert be['in_bass']['kind'] == 'first' and be['in_bass']['at'] == 16 and be['in_bass']['cut_anchor'] == 'in_bass'
