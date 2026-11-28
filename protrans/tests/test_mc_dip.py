import os, sys, json, numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mc_dip, pro_anomaly

def test_duck_run_found_and_breakdown_length_rules():
    L = np.full(400, -10.0); L[150:175] = -22.0          # 25 s, 12 dB duck
    r = mc_dip.duck_runs(L); assert len(r) == 1 and 148 <= r[0][0] <= 152 and r[0][2] > 8
    L2 = np.full(400, -10.0); L2[100:102] = -30           # 2 s: too short
    assert mc_dip.duck_runs(L2) == []
    L3 = np.full(400, -10.0); L3[100:300] = -22           # 200 s: a long section, not a dip
    assert mc_dip.duck_runs(L3) == []
    L4 = np.full(400, -10.0); L4[150:175] = -80           # silence is not a "bed lowered but present"
    assert mc_dip.duck_runs(L4) == []

def test_overlaps():
    d = [dict(t0=100, t1=130)]
    assert mc_dip.overlaps(d, 120, 200) and not mc_dip.overlaps(d, 140, 200) and mc_dip.overlaps(d, 140, 200, pad=15)

def test_silence_is_not_speech():
    y = np.zeros(mc_dip.SR * 20, np.float32); p = mc_dip.speech_prob(y, 0, 20); assert (p > mc_dip.SPEECH_P).sum() == 0

def test_quarantine_flags_far_outlier_only(monkeypatch, tmp_path):
    monkeypatch.setattr(pro_anomaly, 'VERDICTS', str(tmp_path / 'none.json'))
    rng = np.random.RandomState(1); mixes = {}
    for i in range(40):
        n = rng.randint(2, 8); mixes[f'm{i}'] = dict(dur=3600, dips=[], events=[dict(check='E1', t=60.0 * k * 7, t_end=60.0 * k * 7 + 3, mag=7) for k in range(n)])
    mixes['bad'] = dict(dur=3600, dips=[], events=[dict(check='E2', t=600 + 5.0 * k, t_end=602 + 5.0 * k, mag=-60) for k in range(60)])
    q = pro_anomaly.quarantine(mixes)
    assert list(q['quarantined']) == ['bad']
    mixes['bad']['dips'] = [dict(t0=590, t1=900)]          # alerts that sit inside an MC dip do not count
    assert 'bad' not in pro_anomaly.quarantine(mixes)['quarantined']

F = '/workspace/mixes/mc/ctx/PZ6aQYEIqm0.m4a'; R = '/workspace/mixes/protrans/corpus_v2/work/mixes/'
CASES = {'A': (R + 'p5JM5r2J8r0.m4a', 1987, 2031, False), 'B': (R + 'EuPkz0GFI4g.m4a', 270, 312, False), 'C': (R + 'yt4VIZ4VbNE.m4a', 1149, 1189, False),
         'D': (R + '-IwD0v7_FuQ.m4a', 4060, 4100, False), 'G': (R + '7rjxiZNYVUk.m4a', 2250, 2290, False), 'F': (F, 4285, 4375, True)}
@pytest.mark.parametrize('k', list(CASES))
def test_clips_F_positive_A_to_D_G_negative(k):
    p, a, b, pos = CASES[k]
    if not os.path.exists(p): pytest.skip('source audio not on this box')
    t0 = a - 200; y = mc_dip.decode(p, t0, b + 200); d = mc_dip.detect(y, t0)
    hit = [x for x in d if x['t0'] < b and x['t1'] > a]
    assert bool(hit) == pos, (k, d)

def test_exclusions_inactive_until_activated(tmp_path, monkeypatch):
    import pro_exclusions as X
    monkeypatch.setattr(X, 'OUT', str(tmp_path / 'ex.json'))
    assert X.excluded_ids() == set()
    json.dump(dict(active=False, ids={'a': 'mc_dip'}), open(X.OUT, 'w')); assert X.excluded_ids() == set()
    json.dump(dict(active=True, ids={'a': 'mc_dip'}), open(X.OUT, 'w')); assert X.excluded_ids() == {'a'}

def test_tempo_fit_tracks_a_non_174_tempo():
    sys.path.insert(0, '/workspace/mixes/src'); import tempo_fit as TF
    fr = 344.5; n = int(300 * fr); on = np.zeros(n); per = 60 / 176.0 / 4 * fr
    for k in range(int(n / per)): on[int(k * per)] = 1.0
    cs, bp = TF.fit_tempo(on, fr); assert abs(np.median(bp) - 176.0) < 0.1

def test_e2_ripple_near_the_line_is_not_an_anomaly_and_verdicts_override(monkeypatch, tmp_path):
    vf = tmp_path / 'v.json'; monkeypatch.setattr(pro_anomaly, 'VERDICTS', str(vf)); rng = np.random.RandomState(2); mixes = {}
    for i in range(40): mixes[f'm{i}'] = dict(dur=3600, dips=[], events=[dict(check='E1', t=60.0 * k * 7, t_end=60.0 * k * 7 + 3, mag=7) for k in range(rng.randint(2, 8))])
    mixes['quiet'] = dict(dur=3600, dips=[], events=[dict(check='E2', t=600 + 5.0 * k, t_end=601 + 5.0 * k, mag=-38.0) for k in range(200)])   # quiet melodic breakdown rippling around -35
    assert pro_anomaly.quarantine(mixes)['quarantined'] == {}
    vf.write_text(json.dumps({'m3': {'verdict': 'excluded', 'note': 'x'}, 'm4': {'verdict': 'reinstated'}}))
    q = pro_anomaly.quarantine(mixes); assert list(q['quarantined']) == ['m3'] and 'm4' in q['reinstated']


ZY = '/workspace/mixes/mc/ctx/zYANUM_lubI_end.m4a'
ZY_OFF = 7800.0  # file is the last 14:18 of the mix (from 2:10:00)
ZY_T0, ZY_T1 = 8582.9, 8652.6  # STT word bounds: "Well, if you stay till the end" .. "peace out."

def test_speech_only_zyanum_lookbehind_recovers_the_radio_outro():
    """Centered duck misses this (median collapses with the outro; floor-silent pauses split the run). Lookbehind + merge-across-floor must find it."""
    if not os.path.exists(ZY):
        pytest.skip('zYANUM end-of-mix audio not on this box')
    y = mc_dip.decode(ZY)
    # existing duck path alone does not cover the outro (regression of the miss)
    L = mc_dip.level_db(y)
    ducks = [dict(t0=a + ZY_OFF, t1=b + ZY_OFF) for a, b, _ in mc_dip.duck_runs(L)]
    assert not any(d['t0'] < ZY_T1 and d['t1'] > ZY_T0 + 5 for d in ducks)
    hits = [x for x in mc_dip.speech_only_runs(y, ZY_OFF) if x['t0'] < ZY_T1 and x['t1'] > ZY_T0]
    assert hits, ('no speech_only run', mc_dip.speech_only_runs(y, ZY_OFF))
    h = hits[0]
    assert h['kind'] == 'speech_only'
    assert h['centered_depth_db'] < 3, h  # the failure mode
    assert h['depth_db'] >= 6, h
    assert h['t0'] <= ZY_T0 + 5 and h['t1'] >= ZY_T1 - 10

def test_speech_only_not_fired_on_breakdown_negatives():
    """Breakdown clips A and G must not become speech_only hits (no speech)."""
    for k in ('A', 'G'):
        p, a, b, _ = CASES[k]
        if not os.path.exists(p):
            pytest.skip('source audio not on this box')
        t0 = a - 200; y = mc_dip.decode(p, t0, b + 200)
        hits = [x for x in mc_dip.speech_only_runs(y, t0) if x['t0'] < b and x['t1'] > a]
        assert hits == [], (k, hits)


def test_gated_rule_is_the_default_accept_for_talk():
    """Official talk accept: combined >= 0.5 AND inaSpeechSegmenter speech >= 0.15.
    Sung-vocal false positives (ISS ~0, lyrics in STT) and high-score empty-STT fades must not pass."""
    import talk_signals as ts
    assert ts.GATE_COMBINED == 0.5 and ts.GATE_ISS_SPEECH == 0.15
    assert ts.passes_gate(combined=0.98, iss_speech=0.56) is True
    assert ts.passes_gate(combined=0.99, iss_speech=0.0) is False   # sung vocal / empty fade
    assert ts.passes_gate(combined=0.49, iss_speech=0.80) is False
    with pytest.raises(ts.TalkSignalError):
        ts.passes_gate(combined=0.9, iss_speech=None)               # no silent fallback
    fx = os.path.join(os.path.dirname(__file__), 'fixtures', 'talk_gate.json')
    if not os.path.exists(fx):
        pytest.skip('talk gate fixtures not on this box')
    fx = json.load(open(fx))
    assert len(fx['gated']) == 46 and len(fx['sung_vocal_fp']) == 30 and len(fx['empty_stt_fades']) == 3
    assert all(ts.passes_gate(combined=r['combined'], iss_speech=r['iss_speech']) for r in fx['gated'])
    assert not any(ts.passes_gate(combined=r['combined'], iss_speech=r['iss_speech']) for r in fx['sung_vocal_fp'] + fx['empty_stt_fades'])
    # detect() must not attach ungated acoustic speech_only (the gate is the default accept)
    if os.path.exists(ZY):
        y = mc_dip.decode(ZY)
        official = mc_dip.detect(y, ZY_OFF)
        assert not any(d.get('kind') == 'speech_only' for d in official)
