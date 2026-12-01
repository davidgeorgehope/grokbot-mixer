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
