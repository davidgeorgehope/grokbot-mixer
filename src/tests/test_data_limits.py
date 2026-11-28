"""DATA_LIMITS (2026-11-28): pro-calibrated replacements for hand-set planner limits. Off by default, DATA_LIMITS_OFF=1 rolls back."""
import os, sys, math
sys.path.insert(0, '/workspace/mixes/src2')
import data_limits as DL

def test_off_by_default_and_rollback_wins():
    assert not DL.flag_on({})
    assert DL.flag_on({'DATA_LIMITS': '1'})
    assert not DL.flag_on({'DATA_LIMITS': '1', 'DATA_LIMITS_OFF': '1'})

def test_length_prior_follows_the_pro_mix_and_never_forbids():
    P = DL.pro(); d = DL.len_dist({'drop1': 48})
    best = max(DL.LENS, key=lambda x: d[str(x)])
    assert DL.len_cost(best, {'drop1': 48}) == 0
    assert all(0 <= DL.len_cost(x, {'drop1': 48}) < 40 for x in DL.LENS)        # a price, not a ban
    assert abs(sum(P['len_all'].values()) - 1) < 1e-6

def test_tail_exit_is_not_free_anymore_unless_pros_do_it_most():
    P = DL.pro(); mode = max(P['skip_all'], key=P['skip_all'].get)
    assert DL.skip_cost(int(mode)) == 0
    assert DL.skip_cost(64) < 0.4 * 64                                            # old LW=0.4/bar charged 25.6 for leaving 64 bars early

def test_cue_candidates_keep_the_old_grid_and_add_the_drop_cue():
    c = DL.cue_list(nb=260, X=16, d1=120)
    assert set(range(0, 81, 16)) <= set(c) and 104 in c and max(c) <= 260 - 48

def test_plan_floors_are_the_pro_per_mix_p5():
    P = DL.pro()
    assert DL.outro_frac() == P['outro_frac_p5'] and DL.drop_frac() == P['land_frac_p5']
    assert DL.outro_frac() <= P['outro_rate'] and DL.drop_frac() <= P['land_rate']
