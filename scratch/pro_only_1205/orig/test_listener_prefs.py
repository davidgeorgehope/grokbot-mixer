"""listener_prefs: engine A/B and Mix 11 verdicts actually enter joint training (issue #24)."""
import json, os, sys, copy
import numpy as np
import pytest

sys.path.insert(0, '/workspace/mixes/protrans/replica')
import listener_prefs as LP
import joint_picker as J


def _prefs():
    return LP.load()


def test_usable_counts_engine_ab_and_ours_not_pro():
    prefs = _prefs()
    kinds = {p.get('id'): LP.kind(p) for p in prefs}
    assert kinds['joe_syntax_hospital__00'] in ('ours_vs_pro', 'engine_ab')  # first row is ours; file has two
    usable = LP.usable(prefs)
    ids = [p['id'] for p in usable]
    assert 'joe_syntax_hospital__00' in ids
    assert 'mix11_engines_pair1_blend20' in ids
    assert 'mix11_engines_pair2_blend8' in ids
    assert 'mix11_engines_pair3_blend0' in ids
    assert 'mix11_engines_pair4_blend3' in ids
    # preferred pro is not a usable training row (already the official label)
    assert all(p.get('preferred') != 'pro' for p in usable)
    assert len(usable) == 6  # 1 ours + 1 engine-ab on joe_syntax + 4 Mix 11


def test_pref_weight_turns_on_with_usable_not_just_ours():
    prefs = _prefs()
    n_ours = len([p for p in prefs if p.get('preferred') == 'ours'])
    assert n_ours == 1
    # old rule: weight 0 because only one "ours"
    assert J.pref_weight(n_ours) == 0.0
    n = len(LP.usable(prefs))
    assert n >= 3
    assert J.pref_weight(n) > 0
    assert J.pref_weight(6) == J.PREF_W
    assert J.pref_weight(2) == 0.0


def test_strength_multipliers():
    assert LP.strength_of({'strength': 'mild'}) == 0.5
    assert LP.strength_of({'strength': 'tiny'}) == 0.25
    assert LP.strength_of({}) == 1.0
    assert LP.strength_of({'strength': 'strong'}) == 1.0


def test_engine_ab_labels_follow_the_winner_length():
    prefs = {p['id']: p for p in _prefs() if LP.kind(p) == 'engine_ab'}
    p = prefs['mix11_engines_pair1_blend20']
    win, lose = LP._ab_wins(p)
    assert p['preferred'] == 'default'
    assert LP.parse_win(win)[2] == 32
    assert LP.parse_win(lose)[2] == 16
    p3 = prefs['mix11_engines_pair3_blend0']
    win3, lose3 = LP._ab_wins(p3)
    assert p3['preferred'] == 'joint'
    assert LP.parse_win(win3)[2] == 16
    assert LP.parse_win(lose3)[2] == 32


def test_pref_rows_include_mix11_and_joe_syntax(tmp_path):
    # built_by_id only needs joe_syntax for the official pair; Mix 11 comes from the crate
    sys.path.insert(0, '/workspace/mixes/protrans/replica')
    import ridegate_live as R
    rows = [r for r in R.load_all_built() if r['id'] == 'joe_syntax_hospital__00']
    assert rows, 'joe_syntax_hospital__00 must be in the built set'
    by = {r['id']: r for r in rows}
    pr = LP.pref_rows(by)
    ids = [r['id'] for r in pr]
    assert 'joe_syntax_hospital__00#pref' in ids
    assert 'joe_syntax_hospital__00#ab' in ids
    assert 'mix11_engines_pair1_blend20#ab' in ids
    assert 'mix11_engines_pair3_blend0#ab' in ids
    assert len(pr) == 6
    ours = next(r for r in pr if r['id'].endswith('#pref'))
    assert ours['pro_ov'] == 16
    assert ours['pref_kind'] == 'ours_vs_pro'
    assert ours['pref_strength'] == 1.0  # no strength field on that row
    p1 = next(r for r in pr if r['id'] == 'mix11_engines_pair1_blend20#ab')
    assert p1['pro_ov'] == 32
    assert p1['pref_strength'] == 0.5
    assert p1['pref_kind'] == 'engine_ab'
    assert p1['sa'].get('n_bars') or p1['sa'].get('music_end')
    p3 = next(r for r in pr if r['id'] == 'mix11_engines_pair3_blend0#ab')
    assert p3['pro_ov'] == 16  # the listener preferred the 16-bar joint window here
    tiny = next(r for r in pr if r['id'] == 'joe_syntax_hospital__00#ab')
    assert tiny['pref_strength'] == 0.25
    assert tiny['pro_ov'] == 8  # tiny preference for the joint 8-bar


def test_mix11_preferred_window_is_a_candidate():
    import ridegate_live as R
    by = {r['id']: r for r in R.load_all_built() if r['id'] == 'joe_syntax_hospital__00'}
    p1 = next(r for r in LP.pref_rows(by) if r['id'] == 'mix11_engines_pair1_blend20#ab')
    T = J.triples(p1)
    ends = {(int(t['win'][1]), int(t['win'][3]), int(t['win'][4])) for t in T}
    # preferred default window and the losing joint window both present
    assert (128, 48, 32) in ends
    assert (144, 32, 16) in ends
