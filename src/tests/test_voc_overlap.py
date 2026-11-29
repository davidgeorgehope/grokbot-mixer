"""VOC_LEARNED: pro-rate vocal-overlap price, off by default, VOCPEN_LEARNED_OFF=1 rolls back."""
import os, sys, math
import numpy as np
sys.path.insert(0, '/workspace/mixes/src2')
import voc_overlap as VO

def test_off_by_default_and_rollback_wins():
    assert not VO.flag_on({})
    assert VO.flag_on({'VOC_LEARNED': '1'})
    assert not VO.flag_on({'VOC_LEARNED': '1', 'VOCPEN_LEARNED_OFF': '1'})

def test_prices_come_from_the_pro_table_not_hand_weights():
    P = VO.pro(); bins = VO._bin_nats()
    assert P['n'] == 49 and sum(b['n'] for b in P['bins_both_lead']) == 49
    assert abs(sum(b['p'] for b in bins) - 1) < 1e-9
    # modal bin (no simultaneous leads) is free; rarer bins cost more, never a ban
    assert VO.cost_both_lead(0) == 0
    assert 0 < VO.cost_both_lead(1) < VO.cost_both_lead(3) <= VO.cost_both_lead(8) < 40
    # nats have no free weight: engine cost is UNIT * nats
    assert abs(VO.cost_both_lead(2) - VO.UNIT * VO.nats_both_lead(2)) < 1e-12
    # a 1-2 bar call-and-response is much cheaper than the old VPEN=100 per V1 bar
    assert VO.cost_both_lead(2) < 20

def test_call_response_is_cheap_both_leads_cost_more():
    # two leads taking turns: only one lead-vocal at a time -> bin 0
    # 8 bars, A sings even, B sings odd, both at their p95, faders both up in the middle
    X = 8
    vA = np.array([-10 if i % 2 == 0 else -40 for i in range(40)], float)
    vB = np.array([-10 if i % 2 == 1 else -40 for i in range(40)], float)
    wa, wb = list(range(8, 16)), list(range(8, 16))
    # force mid-blend gains above 0.3 by passing unity-ish gains
    ga = [0.7] * X; gb = [0.7] * X
    cr = VO.features(vA, -10, wa, vB, -10, wb, gains=(ga, gb))
    assert cr['v1'] == 0 and cr['both_lead'] == 0 and cr['bclass'] == 'no_overlap'
    assert VO.cost_from_feat(cr) == 0
    # both sing lead on every bar
    vA2 = np.full(40, -10.); vB2 = np.full(40, -11.)
    bl = VO.features(vA2, -10, wa, vB2, -10, wb, gains=(ga, gb))
    assert bl['both_lead'] == X and bl['bclass'] == 'both_lead'
    assert VO.cost_from_feat(bl) == VO.cost_both_lead(X) > VO.cost_from_feat(cr)

def test_missing_voc_data_does_not_fall_back_to_hand_weight():
    wa, wb = list(range(8)), list(range(8))
    f = VO.features(np.full(8, -100.), float('inf'), wa, np.full(8, -100.), float('inf'), wb)
    assert f['no_data'] and VO.cost_from_feat(f) == 0
    assert VO.cost_from_window(dict(voc=6)) == 0          # no voc_lead stored: no VOCPEN fallback
    assert VO.cost_from_window(dict(voc=6, voc_nodata=1, voc_lead=6)) == 0
    assert VO.nats_for_triple(dict(id='__no_such_blend__'), dict(ex=17, cue=1, X=16), {'VOC_LEARNED': '1'}) == 0

def test_search_veto_uses_pro_p95_only_when_learned_is_on(monkeypatch):
    w = dict(voc=3, voc_lead=1)
    assert VO.search_veto(w, {}) is True                  # legacy: any both-singing bar
    assert VO.search_veto(w, {'VOC_LEARNED': '1'}) is False
    assert VO.search_veto(dict(voc=20, voc_lead=8), {'VOC_LEARNED': '1'}) is True   # above 13.75
    assert VO.search_veto(dict(voc=3, voc_nodata=1), {}) is False

def test_joint_parity_lists_the_flag():
    import json
    M = json.load(open('/workspace/mixes/protrans/replica/joint_parity.json'))
    assert M['voc_overlap']['joint'] == 'read' and M['voc_overlap']['env'] == 'VOC_LEARNED'
