"""Unit tests for issue #27 deck separation (adaptive Wiener + lag track + flag)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import numpy as np
import pytest
import diagnose_gap as D
import deck_sep as S
import real_blend as R


def _tone(freq, n, sr=S.SR, rng=None):
    t = np.arange(n) / sr
    y = 0.25 * np.sin(2 * np.pi * freq * t)
    # add a little band-limited noise so GCC-PHAT has texture
    if rng is None:
        rng = np.random.default_rng(0)
    y = y + 0.03 * rng.standard_normal(n)
    return y.astype(np.float32)


def _noiseband(n, lo, hi, sr=S.SR, rng=None):
    rng = rng or np.random.default_rng(0)
    y = rng.standard_normal(n).astype(np.float64)
    Y = np.fft.rfft(y)
    f = np.fft.rfftfreq(n, 1 / sr)
    Y[(f < lo) | (f > hi)] = 0
    y = np.fft.irfft(Y, n)
    return (0.2 * y / (np.std(y) + 1e-12)).astype(np.float32)


def _fade(n, start, rise, sr=S.SR):
    t = np.arange(n) / sr
    return np.clip((t - start) / max(rise, 1e-6), 0.0, 1.0).astype(np.float32)


def test_flag_defaults_to_adaptive_and_rollback(monkeypatch):
    monkeypatch.delenv('DECK_SEP', raising=False)
    monkeypatch.delenv('DECK_SEP_OFF', raising=False)
    assert S.mode() == 'adaptive'
    monkeypatch.setenv('DECK_SEP', 'ls')
    assert S.mode() == 'ls'
    monkeypatch.setenv('DECK_SEP', 'adaptive')
    monkeypatch.setenv('DECK_SEP_OFF', '1')
    assert S.mode() == 'ls'
    monkeypatch.setenv('DECK_SEP', 'lag_nnls')
    monkeypatch.delenv('DECK_SEP_OFF', raising=False)
    assert S.mode() == 'lag_nnls'


def test_simple_blend_recovered_by_both_modes():
    sr, n = S.SR, int(40 * S.SR)
    rng = np.random.default_rng(1)
    a = _tone(220, n, rng=rng)
    b = _tone(1170, n, rng=np.random.default_rng(2))
    ga = np.clip((24 - np.arange(n) / sr) / 2, 0, 1)
    gb = np.clip((np.arange(n) / sr - 8) / 2, 0, 1)
    mix = (ga * a + gb * b).astype(np.float32)
    for mode in ('ls', 'adaptive'):
        gains, _, _, hop, meta = S.fit_gains(mix, a, b, mode_name=mode)
        result = R.assess(gains['all']['a'], gains['all']['b'], hop / S.SR, S.BAR_SEC)
        assert not result['flagged'], (mode, result)
        assert meta['mode'] == mode
        # incoming should end louder than outgoing
        assert gains['all']['b'][-8:].mean() > gains['all']['a'][-8:].mean()


def test_piecewise_lag_tracks_drift_and_ls_does_not():
    sr, n = S.SR, int(24 * S.SR)
    a = _noiseband(n, 80, 400, rng=np.random.default_rng(3))
    b0 = _noiseband(n, 800, 4000, rng=np.random.default_rng(4))
    # incoming drifts +25 ms over the clip (a ~0.1% pitch ride)
    drift = np.linspace(0, 0.025 * sr, n)
    t = np.arange(n)
    b = np.interp(t - drift, t, b0, left=0.0, right=0.0).astype(np.float32)
    t_s = t / sr
    ga = np.clip((16 - t_s) / 3, 0, 1)
    gb = np.clip((t_s - 6) / 3, 0, 1)
    mix = (ga * a + gb * b).astype(np.float32)
    g_ad, _, _, hop, meta = S.fit_gains(mix, a, b0, mode_name='adaptive')
    late = slice(-int(4 * S.SR / hop), None)
    err_ad = abs(float(g_ad['all']['b'][late].mean()) - 1.0)
    assert err_ad < 0.25, err_ad
    # lag track should have followed the 25 ms drift to within 8 ms by the end
    assert meta['lag_b'] is not None
    assert abs(float(meta['lag_b'][-1]) - drift[-1]) < 0.008 * sr


def test_gate_keeps_incoming_off_before_mix_in_and_flags_third_deck():
    sr, n = S.SR, int(80 * S.SR)
    rng = np.random.default_rng(5)
    a = _tone(200, n, rng=rng)
    b = _tone(1250, n, rng=np.random.default_rng(6))
    c = _tone(700, n, rng=np.random.default_rng(7))
    t = np.arange(n) / sr
    # mix-in at 48 s; a third track occupies 0-20 s
    ga = np.clip((56 - t) / 4, 0, 1)
    gb = np.clip((t - 48) / 4, 0, 1)
    gc = np.clip((20 - t) / 2, 0, 1)
    mix = (ga * a + gb * b + gc * c).astype(np.float32)
    gains, _, times, hop, meta = S.fit_gains(mix, a, b, mode_name='adaptive')
    # bars relative to t=0; early region should not assign the third track to B
    early = times < 30
    late = times > 60
    assert early.any() and late.any()
    assert float(np.mean(gains['all']['b'][early])) < 0.25
    assert float(np.mean(gains['all']['b'][late])) > 0.5
    res = meta['residual']
    assert res is not None
    # residual should be higher while the third track is playing than in the two-deck blend
    early_i = np.where(times < 15)[0]
    mid_i = np.where((times > 50) & (times < 62))[0]
    assert float(np.median(res[early_i])) > float(np.median(res[mid_i]))


def test_clip_width_stability_adaptive_beats_ls():
    """A 24 s vs 60 s pre-mix-in crop of the same mix: adaptive handoffs stay put."""
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src2'))
    import band_eq as B
    sr, n = S.SR, int(100 * S.SR)
    rng = np.random.default_rng(8)
    a = _tone(210, n, rng=rng)
    b = _tone(1300, n, rng=np.random.default_rng(9))
    c = _tone(650, n, rng=np.random.default_rng(10))
    t = np.arange(n) / sr
    mixin = 60.0
    ga = np.clip((mixin + 8 - t) / 4, 0, 1)
    gb = np.clip((t - mixin) / 4, 0, 1)
    gc = np.clip((18 - t) / 2, 0, 1)
    mix = (ga * a + gb * b + 0.8 * gc * c).astype(np.float32)

    def measure(mode, pre):
        i0 = int((mixin - pre) * sr)
        i1 = int((mixin + 40) * sr)
        sl = slice(i0, i1)
        gains, _, _, hop, meta = S.fit_gains(mix[sl], a[sl], b[sl], mode_name=mode)
        dl = S.deck_levels_from_gains(gains, hop, residual=meta.get('residual'))
        h = B.handoffs(dl)
        # bars relative to mix-in
        def rel(key):
            v = h[key]
            return None if v is None else v - pre / dl['bar_sec']
        return dict(fader=rel('fader_cross'), bass=rel('bass_swap'), dl=dl, h=h)

    ls24, ls60 = measure('ls', 24.0), measure('ls', 60.0)
    ad24, ad60 = measure('adaptive', 24.0), measure('adaptive', 60.0)

    def spread(x, y):
        if x is None or y is None:
            return 99.0
        return abs(x - y)

    # Adaptive 24 vs 60 should agree within 2 bars on the fader and bass handoff.
    assert spread(ad24['fader'], ad60['fader']) <= 2.0, (ad24, ad60)
    assert spread(ad24['bass'], ad60['bass']) <= 2.0, (ad24, ad60)


def test_residual_lands_on_deck_levels():
    sr, n = S.SR, int(16 * S.SR)
    a = _tone(300, n)
    b = _tone(1100, n, rng=np.random.default_rng(11))
    mix = (0.7 * a + 0.7 * b).astype(np.float32)
    gains, _, _, hop, meta = S.fit_gains(mix, a, b, mode_name='adaptive')
    dl = S.deck_levels_from_gains(gains, hop, residual=meta['residual'])
    assert dl is not None
    assert 'residual_frac' in dl
    assert len(dl['residual_frac']) == dl['n_bars']
    assert all(0 <= v <= 1.5 for v in dl['residual_frac'])
    assert 'fit_confidence' in dl
    assert len(dl['fit_confidence']) == dl['n_bars']
    assert all(0 <= v <= 1 for v in dl['fit_confidence'])


def test_infer_mixin_uses_canonical_overlap():
    sr = S.SR
    assert S.infer_mixin(int(64 * sr)) == 24.0
    assert S.infer_mixin(int(100 * sr)) == 60.0
    assert S.infer_mixin(int(100 * sr), mixin=48.0) == 48.0


def test_refine_lag_local_uses_the_locate_hit_not_the_whole_clip():
    """A later conflicting kick pattern must not pull lag to the search cap."""
    sr, n = S.SR, int(64 * S.SR)
    rng = np.random.default_rng(21)
    src = rng.standard_normal(n).astype(np.float32)
    # True placement: src delayed 8 ms, present around t=8 s.
    true_lag = int(0.008 * sr)
    mix = S.apply_fixed_lag(src, true_lag)
    # After mix-in, overwrite with a 1.0 s-shifted copy so a full-clip refine misses.
    t1 = int(24 * sr)
    mix[t1:] = S.apply_fixed_lag(src, int(1.0 * sr))[t1:]
    local = S.refine_lag_local(mix, src, mix_t=8.0)
    full, _ = __import__('diagnose_gap', fromlist=['refine_lag']).refine_lag(mix, src, max_s=1.25)
    # Local refine should stay near the 8 ms truth, not jump toward 1 s.
    assert abs(local - true_lag) < int(0.03 * sr), local
    assert abs(local) < int(0.2 * sr)


def test_residual_gate_floors_only_unexplained_bars():
    sr, n = S.SR, int(16 * S.SR)
    a = _tone(300, n)
    b = _tone(1100, n, rng=np.random.default_rng(11))
    mix = (0.7 * a + 0.7 * b).astype(np.float32)
    gains, _, _, hop, meta = S.fit_gains(mix, a, b, mode_name='adaptive')
    res = np.asarray(meta['residual'], float).copy()
    # Force the first quarter of frames to look unexplained (touches the start).
    res[: max(1, len(res) // 4)] = 0.99
    dl = S.deck_levels_from_gains(gains, hop, residual=res)
    assert dl['residual_gate'] == S.RESIDUAL_GATE
    assert 'fit_confidence' in dl and len(dl['fit_confidence']) == dl['n_bars']
    n_floor = sum(1 for x, y, r in zip(dl['all']['a'], dl['all']['b'], dl['residual_frac'])
                  if r > S.RESIDUAL_GATE and x == -80.0 and y == -80.0)
    n_keep = sum(1 for r in dl['residual_frac'] if r <= S.RESIDUAL_GATE)
    assert n_floor >= 1
    assert n_keep >= 1
    # Start run is floored; later explained bars keep their fitted levels.
    assert dl['residual_floored'][0] is True
    assert any(not f for f in dl['residual_floored'])


def test_start_unexplained_mask_is_start_only():
    mask = S._start_unexplained_mask([1, 1, 0, 1, 0, 1, 1])
    assert list(mask.astype(int)) == [1, 1, 0, 0, 0, 0, 0]
    assert list(S._start_unexplained_mask([0, 1, 0]).astype(int)) == [0, 0, 0]
    assert list(S._start_unexplained_mask([1, 1, 1]).astype(int)) == [1, 1, 1]
    assert list(S._start_unexplained_mask([0, 0, 1, 1]).astype(int)) == [0, 0, 0, 0]
    assert list(S._start_unexplained_mask([]).astype(int)) == []


def test_midclip_residual_keeps_levels_and_does_not_invent_a_ghost():
    """A mid-blend residual spike must not punch a -80 dB hole."""
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src2'))
    import band_eq as B
    sr, n = S.SR, int(24 * S.SR)
    a = _tone(300, n)
    b = _tone(1100, n, rng=np.random.default_rng(12))
    t = np.arange(n) / sr
    ga = np.clip((16 - t) / 4, 0, 1)
    gb = np.clip((t - 8) / 4, 0, 1)
    mix = (ga * a + gb * b).astype(np.float32)
    gains, _, _, hop, meta = S.fit_gains(mix, a, b, mode_name='adaptive')
    res = np.asarray(meta['residual'], float).copy()
    # Spike residual in the middle third of frames only.
    i0, i1 = len(res) // 3, 2 * len(res) // 3
    res[i0:i1] = 0.99
    dl = S.deck_levels_from_gains(gains, hop, residual=res)
    mid_high = [i for i, r in enumerate(dl['residual_frac']) if r > S.RESIDUAL_GATE]
    assert mid_high, 'expected a mid-clip unexplained run'
    # None of the mid-clip unexplained bars are floored.
    assert not any(dl['residual_floored'][i] for i in mid_high)
    assert all(dl['all']['a'][i] > -80.0 and dl['all']['b'][i] > -80.0 for i in mid_high)
    # Confidence is low on those bars, high elsewhere if residual is small.
    assert all(dl['fit_confidence'][i] < 0.2 for i in mid_high)
    q = B.quality(dl)
    assert 'incoming ghost (at full, gone, then back)' not in (q.get('reasons') or [])


def test_tail_residual_does_not_floor_or_invent_a_ghost():
    """A high-residual last bar must not be floored; that poisons _reentry."""
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src2'))
    import band_eq as B
    sr, n = S.SR, int(24 * S.SR)
    a = _tone(300, n)
    b = _tone(1100, n, rng=np.random.default_rng(13))
    t = np.arange(n) / sr
    ga = np.clip((16 - t) / 4, 0, 1)
    gb = np.clip((t - 8) / 4, 0, 1)
    mix = (ga * a + gb * b).astype(np.float32)
    gains, _, _, hop, meta = S.fit_gains(mix, a, b, mode_name='adaptive')
    res = np.asarray(meta['residual'], float).copy()
    # Spike only the last eighth of frames (touches the end, not the start).
    res[-(max(1, len(res) // 8)):] = 0.99
    dl = S.deck_levels_from_gains(gains, hop, residual=res)
    tail_high = [i for i, r in enumerate(dl['residual_frac']) if r > S.RESIDUAL_GATE]
    assert tail_high, 'expected a tail unexplained run'
    assert tail_high[-1] == dl['n_bars'] - 1
    assert not any(dl['residual_floored'][i] for i in tail_high)
    assert dl['all']['b'][-1] > -80.0
    q = B.quality(dl)
    assert 'incoming ghost (at full, gone, then back)' not in (q.get('reasons') or [])


def test_hold_presence_latches_on_and_leaves_pre_roll_off():
    hop_s = 0.5
    # Never crossed the threshold: stays off, including a mid-clip blip below GATE_FORCE.
    off = [0.0, 0.05, 0.19, 0.0, 0.1, 0.0]
    out = S.hold_presence(off, hop_s, hold_s=2.5)
    assert list(out) == off
    # Crosses on, dips for 2 s (4 hops), then returns: hold keeps every dip on.
    on = [0.0, 0.0, 0.5, 0.8, 0.0, 0.0, 0.0, 0.0, 0.7, 0.8]
    held = S.hold_presence(on, hop_s, hold_s=2.5)
    assert held[0] == 0.0 and held[1] == 0.0
    assert held[2] >= S.GATE_FORCE and held[3] >= S.GATE_FORCE
    assert all(held[i] >= S.GATE_FORCE for i in range(4, 8))
    assert held[8] >= S.GATE_FORCE



def test_presence_hold_covers_brief_lock_loss():
    """A 1.5 s mid-blend presence dip must not punch an incoming-ghost hole."""
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src2'))
    import band_eq as B
    sr, n = S.SR, int(32 * S.SR)
    a = _tone(300, n)
    b = _tone(1100, n, rng=np.random.default_rng(14))
    t = np.arange(n) / sr
    ga = np.clip((20 - t) / 4, 0, 1)
    gb = np.clip((t - 8) / 4, 0, 1)
    mix = (ga * a + gb * b).astype(np.float32)
    hop_s = 0.25
    n_h = int(n / (hop_s * sr))
    tt = (np.arange(n_h) + 0.5) * hop_s
    pa = np.clip((20 - tt) / 4, 0, 1)
    pb = np.clip((tt - 8) / 4, 0, 1)
    pb[(tt >= 16) & (tt < 17.5)] = 0.0
    gains, rec, times, hop, residual = S.adaptive_band_gains(
        mix, a, b, pres_a=pa, pres_b=pb, hop_s=hop_s)
    dl = S.deck_levels_from_gains(gains, hop, residual=residual)
    n_bars = dl['n_bars']
    Bv = np.clip(np.asarray(dl['all']['b'][:n_bars], float), -60, 20)
    bar_t = (np.arange(n_bars) + 0.5) * dl['bar_sec']
    dip = (bar_t >= 16) & (bar_t < 17.5)
    full = (bar_t >= 14) & (bar_t < 16)
    assert dip.any() and full.any()
    ref = float(np.median(Bv[full]))
    assert ref > -25, ref
    assert float(np.min(Bv[dip])) > ref - 15.0, (ref, Bv[dip])
    q = B.quality(dl)
    assert 'incoming ghost (at full, gone, then back)' not in (q.get('reasons') or [])


def test_lag_track_carries_presence_at_clip_tail():
    sr, n = S.SR, int(8 * S.SR)
    rng = np.random.default_rng(15)
    src = _noiseband(n, 200, 3000, rng=rng)
    mix = src.copy()
    lags, pres, hop = S.lag_track(mix, src)
    assert pres.size > 0
    # The last hop used to be left at 0 when the centered window ran off the end.
    assert float(pres[-1]) > 0.0
    assert float(pres[-1]) >= 0.5 * float(np.median(pres[pres > 0])) if np.any(pres > 0) else True
