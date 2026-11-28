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
