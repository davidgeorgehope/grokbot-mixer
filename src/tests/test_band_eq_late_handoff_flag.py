"""BAND_EQ_LATE_HANDOFF (2026-12-01 midnight research) is OFF by default. When on and the incoming source bass never reaches
body in the window, the outgoing exit (channel fader + its lows) slides later so the fader is gone no earlier than the pro
'never' median (LATE_HANDOFF_FRAC of the window). Never earlier; first/already blends untouched."""
import sys
import numpy as np
import pytest
sys.path.insert(0, '/workspace/mixes/src2'); sys.path.insert(0, '/workspace/mixes/protrans')
import band_eq as B
import rules_env as E


def _p(out_rel=1.0):
    p = {n: 0.0 for n in ('.'.join(x) for x in B.PARAMS)}
    p.update({'bass.pair.swap_vs_fader': 0.0, 'bass.pair.both_full_bars': 1.0, 'bass.out.end_db': -30.0,
              'bass.out.centre_rel': 0.5, 'bass.out.width_bars': 1.0, 'bass.inn.start_db': -30.0,
              'bass.inn.end_db': 0.0, 'bass.inn.centre_rel': 0.0, 'bass.inn.width_bars': 1.0,
              'fader.out.hold_db': -3.0, 'fader.out.centre_rel': out_rel, 'fader.out.width_bars': 1.0,
              'fader.inn.hold_db': -3.0, 'fader.inn.centre_rel': -2.0, 'fader.inn.width_bars': 1.0})
    return p


NEVER = dict(kind='never', at=None, src_bar=None)
at = lambda pts, bar: float(np.interp(bar, [q[0] for q in pts], [q[1] for q in pts]))


def _gone(L):
    g = np.array([q[1] for q in L['out']['gain']]); tt = np.array([q[0] for q in L['out']['gain']])
    return float(tt[20 * np.log10(np.maximum(g, 1e-9)) <= -21.0][0])


def test_off_by_default_and_forwarded():
    assert not B.late_handoff_on({}) and B.late_handoff_on({'BAND_EQ_LATE_HANDOFF': '1'})
    assert not B.late_handoff_on({'BAND_EQ_LATE_HANDOFF': '0'})
    assert 'BAND_EQ_LATE_HANDOFF' in E.RULE_KEYS
    assert 'BAND_EQ_LATE_HANDOFF' not in E.DEFAULTS or not E._on(E.DEFAULTS.get('BAND_EQ_LATE_HANDOFF'))


def test_off_is_bit_identical():
    a = B.build_lanes(_p(), 160, 16, 6.0, in_bass=NEVER)
    b = B.build_lanes(_p(), 160, 16, 6.0, in_bass=NEVER, late_handoff=False)
    assert a['out'] == b['out'] and a['inn'] == b['inn'] and a['cut_anchor'] == 'fader_cross'


def test_never_blend_exit_slides_later_and_lows_follow():
    L0 = B.build_lanes(_p(), 160, 16, 6.0, in_bass=NEVER)
    L = B.build_lanes(_p(), 160, 16, 6.0, in_bass=NEVER, late_handoff=True)
    assert L['cut_anchor'] == 'late_handoff'
    assert _gone(L) >= 160 + B.LATE_HANDOFF_FRAC * 16 - 0.5 > _gone(L0)
    d = L['fader']['out']['late_handoff_delta']; assert d > 0
    assert L['bass_cut'][0] == pytest.approx(L0['bass_cut'][0] + d, abs=1e-3)   # lows slide by the same delta
    assert L['inn'] == L0['inn']                                                # incoming side untouched
    for bar in np.arange(160, 176, 0.25):                                       # never earlier
        assert at(L['out']['gain'], bar) >= at(L0['out']['gain'], bar) - 1e-6
        assert at(L['out']['low'], bar) >= at(L0['out']['low'], bar) - 1e-6


def test_already_late_exit_is_a_noop():
    L0 = B.build_lanes(_p(out_rel=7.0), 160, 16, 6.0, in_bass=NEVER)
    L = B.build_lanes(_p(out_rel=7.0), 160, 16, 6.0, in_bass=NEVER, late_handoff=True)
    assert L['cut_anchor'] == 'late_handoff_noop' and L['out'] == L0['out']


def test_first_and_already_untouched_and_exclusive_with_never_ride():
    for ib in (dict(kind='first', at=8.0, src_bar=48.0), dict(kind='already', at=0.0, src_bar=32.0)):
        a = B.build_lanes(_p(), 160, 16, 6.0, in_bass=ib); b = B.build_lanes(_p(), 160, 16, 6.0, in_bass=ib, late_handoff=True)
        assert a['out'] == b['out'] and a['cut_anchor'] == b['cut_anchor']
    with pytest.raises(B.BandEqError):
        B.build_lanes(_p(), 160, 16, 6.0, in_bass=NEVER, late_handoff=True, never_ride=True)


def test_summary_counts_moved_vs_noop_and_warns_on_zero_move():
    import io
    lanes = [
        dict(in_bass=NEVER, cut_anchor='late_handoff_noop'),
        dict(in_bass=NEVER, cut_anchor='late_handoff_noop'),
        dict(in_bass=dict(kind='first', at=1.0, src_bar=16.0), cut_anchor='in_bass'),
    ]
    z = B.late_handoff_summary(lanes, flag_on=True)
    assert z == dict(flag_on=True, never=2, moved=0, noop=2)
    buf = io.StringIO()
    msg = B.warn_late_handoff(z, file=buf)
    assert 'moved 0 blends' in msg and 'never=2' in buf.getvalue()
    m = B.late_handoff_summary([dict(in_bass=NEVER, cut_anchor='late_handoff')], flag_on=True)
    assert m['moved'] == 1 and m['noop'] == 0
    buf2 = io.StringIO()
    msg2 = B.warn_late_handoff(m, file=buf2)
    assert 'moved 0' not in msg2 and 'moved=1' in msg2
    assert B.warn_late_handoff(dict(flag_on=False, never=2, moved=0, noop=2)) is None


def test_strict_env_raises_when_the_flag_moves_nothing(monkeypatch):
    monkeypatch.setenv('BAND_EQ_LATE_HANDOFF_STRICT', '1')
    z = dict(flag_on=True, never=2, moved=0, noop=2)
    import io
    with pytest.raises(B.BandEqError, match='moved 0 blends'):
        B.warn_late_handoff(z, file=io.StringIO())
    monkeypatch.delenv('BAND_EQ_LATE_HANDOFF_STRICT', raising=False)
    assert 'moved 0' in B.warn_late_handoff(z, file=io.StringIO())


def _never_lows(_id):
    # Body exists later on the track, but not in the 16-bar window or the 8-bar IN_BASS_PAST tail.
    # (A flat -40 dB array is classed 'already': body is the 80th percentile of the same floor.)
    lo = np.full(256, -40.0); lo[48:] = 0.0
    return lo


def test_apply_engine_counts_a_live_pack_noop_and_a_real_move():
    """The 12-01 eval's failure mode: flag reaches apply_engine, never windows exist, but pack_v4
    already leaves at/after 0.674 of a typical 16-bar window (xc around mid-blend). Also prove a
    known early-cross window does move, so a 0-count cannot be a wiring miss."""
    import io, contextlib
    A = dict(id='A', start_bar=0, full_map=[[k, 'mix'] for k in range(100, 164)], auto={})
    Bd = dict(id='B', start_bar=48, full_map=[[k, 'mix'] for k in range(0, 96)], auto={})
    sec = lambda _id: dict(drop1=32, drops=[[32, 96]], outro_start=128, intro_end=16, music_end=160, n_bars=164)
    # mid-window cross (xc=8 on a 16-bar blend): live pack is already late enough -> noop
    mid = [[48 + k / 4, min(1.0, k / 64)] for k in range(65)]
    trans = [dict(a='A', b='B', start_bar=48.0, end_bar=64.0, xfader=mid, tech='16-bar')]
    env = {'BAND_EQ_LATE_HANDOFF': '1'}
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        run = B.apply_engine([dict(A), dict(Bd)], trans, sec, env=env, lows_of=_never_lows)
    assert trans[0]['band_eq']['in_bass']['kind'] == 'never'
    assert trans[0]['band_eq']['in_bass']['cut_anchor'] == 'late_handoff_noop'
    assert trans[0]['band_eq']['in_bass']['late_handoff_delta'] == 0.0
    assert run['late_handoff'] == dict(flag_on=True, never=1, moved=0, noop=1)
    assert 'moved 0 blends' in buf.getvalue()

    # early cross (xc=1): the same pack + flag must actually slide the outgoing exit
    early = [[48.0, 0.0], [49.0, 0.5], [50.0, 1.0], [64.0, 1.0]]
    trans2 = [dict(a='A', b='B', start_bar=48.0, end_bar=64.0, xfader=early, tech='16-bar')]
    A2 = dict(id='A', start_bar=0, full_map=[[k, 'mix'] for k in range(100, 164)], auto={})
    Bd2 = dict(id='B', start_bar=48, full_map=[[k, 'mix'] for k in range(0, 96)], auto={})
    buf2 = io.StringIO()
    with contextlib.redirect_stderr(buf2):
        run2 = B.apply_engine([A2, Bd2], trans2, sec, env=env, lows_of=_never_lows)
    assert trans2[0]['band_eq']['in_bass']['kind'] == 'never'
    assert trans2[0]['band_eq']['in_bass']['cut_anchor'] == 'late_handoff'
    assert trans2[0]['band_eq']['in_bass']['late_handoff_delta'] > 0
    assert run2['late_handoff']['flag_on'] and run2['late_handoff']['moved'] == 1 and run2['late_handoff']['noop'] == 0
    assert 'moved 0' not in buf2.getvalue()
    assert 'moved=1' in buf2.getvalue()
