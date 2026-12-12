"""SECTION_EXIT (2026-11-28): data-weighted early exit before a breakdown. Behaviour, not implementation."""
import os, sys, math
import pytest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'src2'))
import section_exit as SX

ML = dict(n_bars=245, drops=[[48, 128], [160, 240]], music_end=242, outro_start=224)

def test_flag_off_by_default():
    os.environ.pop('SECTION_EXIT', None); assert not SX.flag_on()

def test_memory_lane_shape_gets_the_pre_breakdown_exit():
    assert SX.exit_ends(ML, 32, 48, 240) == [128] and SX.exit_ends(ML, 16, 48, 240) == [128]

def test_no_candidate_without_a_breakdown_and_a_later_drop():
    assert SX.exit_ends(dict(drops=[[48, 240]]), 16, 0, 240) == []                 # single drop: nothing to leave early
    assert SX.exit_ends(dict(drops=[[48, 100], [104, 240]]), 16, 0, 240) == []     # 4-bar gap is a fill, not a breakdown

def test_exit_must_leave_room_for_the_blend_inside_the_drop():
    assert SX.exit_ends(ML, 32, 100, 240) == []                                    # blend would start before the track even played 16 bars

def test_weight_comes_from_the_pro_rate_and_caps_usage():
    r = SX.rate(); assert 0.03 < r < 0.2 and SX.cost() > 0
    assert SX.cap(20) == math.ceil(r * 20) and SX.cap(1) == 1 and SX.cap(60) <= math.ceil(0.2 * 60)


def test_repair_valid_check_with_section_exit_on_does_not_need_table_track_id():
    """repair.py hands plan_search._valid a pair-table track; with SECTION_EXIT=1 _early() looks sections up by id (Mix 11 d3 KeyError 'id')."""
    import json, plan_search as PS
    table = os.path.join(HERE, '..', '..', 'src2', 'pair_table_10r6.json')
    if not os.path.exists(table):
        pytest.skip('pair_table_10r6.json not on this box')
    T = json.load(open(table))
    a = next(iter(T['tracks'])); t = {**T['tracks'][a], 'id': a}
    old = os.environ.get('SECTION_EXIT'); os.environ['SECTION_EXIT'] = '1'
    try:
        assert PS._valid(t, ['n', 16, None, 0, 16], 0) in (True, False)
    finally:
        os.environ.pop('SECTION_EXIT', None) if old is None else os.environ.__setitem__('SECTION_EXIT', old)
