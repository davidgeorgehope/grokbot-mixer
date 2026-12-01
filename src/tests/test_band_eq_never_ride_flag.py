"""BAND_EQ_NEVER_RIDE (2026-11-30 midnight research) is OFF by default. When on and the incoming source bass never reaches
body in the window, the outgoing lows ride the outgoing channel fader out (pro median: bass gone = fader gone + 1 bar)."""
import sys
import numpy as np
sys.path.insert(0, '/workspace/mixes/src2'); sys.path.insert(0, '/workspace/mixes/protrans')
import band_eq as B
import rules_env as E

def _p():
    p = {n: 0.0 for n in ('.'.join(x) for x in B.PARAMS)}
    p.update({'bass.pair.swap_vs_fader': 0.0, 'bass.pair.both_full_bars': 3.55, 'bass.out.end_db': -13.54,
              'bass.out.centre_rel': 0.99, 'bass.out.width_bars': 3.0, 'bass.inn.start_db': -5.59,
              'bass.inn.end_db': 0.0, 'bass.inn.centre_rel': 0.0, 'bass.inn.width_bars': 1.0,
              'fader.out.hold_db': -0.23, 'fader.out.centre_rel': 20.0, 'fader.out.width_bars': 1.0,
              'fader.inn.hold_db': -5.76, 'fader.inn.centre_rel': -8.0, 'fader.inn.width_bars': 1.0})
    return p

NEVER = dict(kind='never', at=None, src_bar=None)
at = lambda pts, bar: float(np.interp(bar, [q[0] for q in pts], [q[1] for q in pts]))

def test_off_by_default_and_forwarded():
    assert not B.never_ride_on({}) and B.never_ride_on({'BAND_EQ_NEVER_RIDE': '1'})
    assert not B.never_ride_on({'BAND_EQ_NEVER_RIDE': '0'})
    assert 'BAND_EQ_NEVER_RIDE' in E.RULE_KEYS
    assert 'BAND_EQ_NEVER_RIDE' not in E.DEFAULTS or not E._on(E.DEFAULTS.get('BAND_EQ_NEVER_RIDE'))

def test_off_is_bit_identical():
    a = B.build_lanes(_p(), 160, 32, 8.0, in_bass=NEVER)
    b = B.build_lanes(_p(), 160, 32, 8.0, in_bass=NEVER, never_ride=False)
    assert a['out'] == b['out'] and a['inn'] == b['inn'] and a['cut_anchor'] == 'fader_cross'

def test_never_ride_holds_outgoing_lows_until_the_fader_is_gone():
    L0 = B.build_lanes(_p(), 160, 32, 8.0, in_bass=NEVER)
    L = B.build_lanes(_p(), 160, 32, 8.0, in_bass=NEVER, never_ride=True)
    assert L['cut_anchor'] == 'never_ride'
    assert at(L0['out']['low'], 160 + 16) < 0.5          # old: lows already cut mid-blend with no incoming bass
    g = np.array([q[1] for q in L['out']['gain']]); tt = np.array([q[0] for q in L['out']['gain']])
    gone = tt[(tt >= 168) & (20 * np.log10(np.maximum(g, 1e-9)) <= B.REL_OFF)][0]
    assert at(L['out']['low'], gone - 2.0) > 0.9            # lows still up until just before the fader leaves
    assert L['inn'] == L0['inn'] and L['out']['gain'] == L0['out']['gain']   # only the outgoing low knob moves

def test_first_and_already_untouched_by_the_flag():
    for ib in (dict(kind='first', at=16.0, src_bar=48.0), dict(kind='already', at=0.0, src_bar=32.0)):
        a = B.build_lanes(_p(), 160, 32, 8.0, in_bass=ib); b = B.build_lanes(_p(), 160, 32, 8.0, in_bass=ib, never_ride=True)
        assert a['out'] == b['out'] and a['cut_anchor'] == b['cut_anchor']
