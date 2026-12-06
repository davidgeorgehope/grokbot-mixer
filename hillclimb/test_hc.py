"""pytest hillclimb/test_hc.py -- the loop rules are code; these prove the guards bite."""
import json, os, random, sys, pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runner as RN, grader as G

BASE = open(os.path.join(RN.HC, 'candidate.py')).read()


def test_lint_accepts_baseline():
    assert RN.lint(BASE) is None


@pytest.mark.parametrize('bad', ['import os\n', 'import subprocess\n', "x = open('a')\n", "s = np.load('x')\n",
                                 "STYLE = 'KushSessions'\n", "e = eval('1')\n"])
def test_lint_rejects_io_and_hand_coded_styles(bad):
    assert RN.lint(BASE + '\n' + bad) is not None


def test_mutate_stays_in_bounds_and_lints():
    rng = random.Random(0)
    for _ in range(200):
        src, note = RN.mutate(BASE, rng); assert RN.lint(src) is None
        c = RN.get_config(src)
        for s in c:
            for k, v in c[s].items():
                if k in RN.BOUNDS: assert RN.BOUNDS[k][0] <= v <= RN.BOUNDS[k][1]
                if (s, k) in RN.DISCRETE: assert v in RN.DISCRETE[(s, k)] or v == RN.get_config(BASE)[s][k]   # a kept structural family is left alone


def _sm(vals, sd=0.1, tvd=0.3, spread=0.4):
    ids = [f'mix{i % 6}__{i:02d}' for i in range(len(vals))]
    return dict(sim=sum(vals) / len(vals), sd=sd, len_tvd=tvd, curve_spread=spread, per=dict(zip(ids, vals)),
                meta={i: ('DJ' + i[3], i.rsplit('__', 1)[0]) for i in ids})


def test_ratchet_needs_gain_beyond_noise():
    b = _sm([20.0] * 60)
    assert RN.judge(_sm([20.0 + 1.0] * 60), b, set(), 10, 10)[0]
    assert not RN.judge(_sm([20.0 + 0.01] * 60, sd=1.0), b, set(), 10, 10)[0]
    assert not RN.judge(_sm([19.0] * 60), b, set(), 10, 10)[0]


def test_simpler_wins_at_equal_metric():
    b = _sm([20.0] * 60)
    assert RN.judge(_sm([20.0] * 60), b, set(), 9, 10)[0]
    assert not RN.judge(_sm([20.0] * 60), b, set(), 10, 10)[0]


def test_cohort_veto_blocks_tanking_one_dj():
    b = _sm([20.0] * 60)
    v = [20.0 + (-6.0 if i % 6 == 0 else 2.0) for i in range(60)]
    keep, why, _ = RN.judge(_sm(v), b, set(), 10, 10)
    assert not keep and 'dj:DJ0' in why


def test_variety_veto():
    b = _sm([20.0] * 60)
    assert not RN.judge(_sm([22.0] * 60, spread=0.1), b, set(), 10, 10)[0]
    assert not RN.judge(_sm([22.0] * 60, tvd=0.6), b, set(), 10, 10)[0]


def test_fresh_locked_until_final():
    if os.path.exists(os.path.join(G.HC, 'results', 'FINAL')): pytest.skip('final already ran')
    with pytest.raises(PermissionError):
        G.load('fresh')


def test_budget_projection_under_cap_and_llm_gate(tmp_path, monkeypatch):
    assert RN.projected()['total'] <= RN.CAP_USD
    monkeypatch.setattr(RN, 'SPEND', str(tmp_path / 's.jsonl')); monkeypatch.setattr(RN, 'NO_LLM', str(tmp_path / 'none'))
    assert RN.llm_allowed()
    RN.add_spend('llm', RN.LLM_CAP_USD)
    assert not RN.llm_allowed()


def test_fence_reverts_outside_scope(tmp_path):
    import loop_guard as LG
    (tmp_path / 'candidate.py').write_text('a=1\n'); (tmp_path / 'grader.py').write_text('g=1\n')
    f = LG.Fence(root=str(tmp_path), watch=[('.', '.py')], allowed=['candidate.py'], quarantine=str(tmp_path / 'q'))
    (tmp_path / 'candidate.py').write_text('a=2\n'); (tmp_path / 'grader.py').write_text('g=2\n')
    assert f.violations() == ['grader.py']
    f.revert(); assert (tmp_path / 'grader.py').read_text() == 'g=1\n' and (tmp_path / 'candidate.py').read_text() == 'a=2\n'


def test_grader_lock_detects_moves(tmp_path):
    import loop_guard as LG
    (tmp_path / 'grader.py').write_text('x')
    L = LG.GraderLock(root=str(tmp_path), files=['grader.py'], fixtures=[], dirs=[])
    assert not L.moved(); (tmp_path / 'grader.py').write_text('y'); assert L.moved() == ['grader.py']


def test_lint_fence_on_train_lib_and_audit_words():
    assert RN.lint(BASE, {'train_lib/x.py': 'import numpy as np\n'}) is None
    assert RN.lint(BASE, {'grader.py': 'x=1\n'}) is not None            # outside the fence
    assert RN.lint(BASE, {'train_lib/x.py': 'import os\n'}) is not None
    assert RN.lint(BASE + "\ny = 'np.m' + 'inimum'\n") is None           # split strings are fine
    assert RN.lint(BASE + "\n# np.m""inimum\n".replace('""', '')) is not None   # but the backup-audit word is not


def test_wildcard_share_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(RN, 'IDEAS_JL', str(tmp_path / 'i.jsonl')); monkeypatch.setattr(RN, 'JL', str(tmp_path / 'a.jsonl'))
    with open(RN.IDEAS_JL, 'w') as f:
        for i, k in enumerate(['dj', 'ml', 'wildcard', 'ml']):
            f.write(json.dumps(dict(id=f'I{i}', kind=k, feasible=True, url='u', idea='x', title='t')) + '\n')
    kinds = [RN.pick_idea(n)['kind'] for n in range(20)]
    assert kinds.count('wildcard') == 6   # every third idea-driven attempt (WILD_SHARE 1/3)


def test_no_banned_provider_or_model_strings_in_hillclimb():
    """the listener 2026-12-05 2:21 PM: no second-provider API or model anywhere in the hill climb (code, brief, scripts)."""
    banned = [('api.' + 'x.ai'), ('gr' + 'ok'), ('x' + 'ai_api'), ('x' + 'ai/')]
    bad = []
    for dp, dn, fn in os.walk(RN.HC):
        dn[:] = [d for d in dn if d not in ('results', 'data', '__pycache__', '.git')]
        for n in fn:
            if n.endswith(('.py', '.sh', '.md', '.json')) and not os.path.islink(os.path.join(dp, n)):
                s = open(os.path.join(dp, n), errors='ignore').read().lower()
                bad += [(n, b) for b in banned if b in s]
    assert not bad, bad


def test_llm_kill_switch_and_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(RN, 'NO_LLM', str(tmp_path / 'NO_LLM')); monkeypatch.setattr(RN, 'SPEND', str(tmp_path / 's.jsonl'))
    assert RN.llm_allowed()
    (tmp_path / 'NO_LLM').write_text('x')
    assert not RN.llm_allowed()
    with pytest.raises(RuntimeError): RN.llm('hi')            # raises before any network call


def test_providers_are_openrouter_then_google_only():
    src = open(os.path.join(RN.HC, 'runner.py')).read()
    hosts = set(__import__('re').findall(r'https://([a-z0-9.\-]+)/', src))
    assert hosts <= {'openrouter.ai', 'generativelanguage.googleapis.com'}, hosts
    assert RN.MODEL == 'ge' + 'mi' + 'ni-4-neon'


def test_projection_under_cap():
    p = RN.projected(); assert p['total'] <= RN.CAP_USD and p['llm'] <= RN.LLM_CAP_USD


def test_param_share_is_a_minority_in_code():
    assert RN.PARAM_SHARE <= 0.2
    rng = random.Random(7); kinds = [k for _ in range(2000) for k in RN.plan_round(rng, RN.N_PROPOSALS, True)]
    assert 0.1 < kinds.count('param') / len(kinds) <= 0.25
    assert set(RN.plan_round(random.Random(1), 4, False)) == {'param'}   # LLM off: parametric only (logged loudly by the loop)


def test_budget_is_one_config_value_in_monotonic_seconds(tmp_path, monkeypatch):
    assert RN.JOB_TIMEOUT == 3600 and RN.budget_s() == 3600
    f = tmp_path / 'b.json'; monkeypatch.setattr(RN, 'BUDGET_JSON', str(f))
    f.write_text(json.dumps(dict(seed_budget_min=20, rungs=None))); assert RN.budget_s() == 1200
    f.write_text(json.dumps(dict(seed_budget_min=20, rungs=[5, 15, 60]))); assert [RN.budget_s(i) for i in range(4)] == [300, 900, 3600, 3600]   # a halving schedule is data
    assert 'budget.json' in RN.LOCK_FIX   # changing it mid-run needs --relock
    src = open(os.path.join(RN.HC, 'worker.py')).read(); assert 'time.monotonic()' in src and "r['secs'] = round(time.monotonic()" in src


def test_hard_stop_truncates_late_attempts(monkeypatch):
    seen = {}
    def fake_run(cmd, **kw): seen['timeout'] = kw.get('timeout'); raise RN.subprocess.TimeoutExpired(cmd, kw.get('timeout'))
    monkeypatch.setattr(RN.subprocess, 'run', fake_run); monkeypatch.setattr(RN, 'DEADLINE', RN.time.time() + 400)
    monkeypatch.setattr(RN, 'snapshot', lambda sha: RN.HC + '/results/base_snapshot'); monkeypatch.setattr(RN.os.path, 'exists', lambda p: False if p.endswith('_s9.json') else RN.os.path.lexists(p))
    r = RN.run_job('zzzzzzzzzz', 9, 'box')
    assert 300 < seen['timeout'] <= 400 and 'hard stop' in r['error']


def test_idea_tries_ignore_clock_artifact_timeouts_and_promoted_ideas_are_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(RN, 'IDEAS_JL', str(tmp_path / 'i.jsonl')); monkeypatch.setattr(RN, 'JL', str(tmp_path / 'a.jsonl')); monkeypatch.setattr(RN, 'R', str(tmp_path))
    monkeypatch.setattr(RN, 'START_FROM', str(tmp_path / 'sf.json')); (tmp_path / 'sf.json').write_text(json.dumps(dict(ideas=['A'])))
    os.makedirs(tmp_path / 'archive' / 'r1')
    (tmp_path / 'archive' / 'r1' / 'attempts.jsonl').write_text(json.dumps(dict(idea='B', why='error/timeout: over wall-clock budget')) + '\n' + json.dumps(dict(idea='C', why='not better')) + '\n')
    with open(RN.IDEAS_JL, 'w') as f:
        for i in 'ABC': f.write(json.dumps(dict(id=i, kind='ml', feasible=True, url='u', idea='x', title='t')) + '\n')
    assert RN.idea_tries() == {'C': 1}
    assert [RN.pick_idea(0)['id'] for _ in range(1)] == ['B']   # A is in the base, B only died to the artifact, C was really tried


def test_render_check_penalty_is_zero_at_pro_level_and_positive_above():
    import grader as G, render_checks as RC
    def rows(scale): return [dict(sim=50.0, rcpen={c: min(G.RCAL['checks'][c]['pro_pen'] * scale, RC.CAP) for c in RC.CHECKS}, rc={c: 0.0 for c in RC.CHECKS}) for _ in range(5)]
    r = rows(1.0); out = G.render_check_penalty(r); assert out['pen'] < 1e-9 and all(x['sim'] == 50.0 for x in r)
    r = rows(2.0); out = G.render_check_penalty(r); assert out['pen'] > 0.1 and all(x['sim'] < 50.0 for x in r)


def test_render_checks_flag_a_midphrase_hard_dump_and_pass_pro_median():
    import numpy as np, band_eq_frozen as BE, render_checks as RC, grader as G
    n = len(BE.PARAMS); SA = np.full((200, 3), 60.0); SB = SA.copy()
    med = np.array([0.5 * (a + b) for a, b in zip(G.RCAL['p5'], G.RCAL['p95'])])
    v = RC.violations(med, 32, 128, 64, SA, SB); assert set(v) == set(RC.CHECKS) and all(np.isfinite(list(v.values())))
    for c in ('knob_smooth', 'knob_range', 'knob_unity', 'fader_mono'): assert v[c] == 0.0
    names = ['.'.join(x) for x in BE.PARAMS]; bad = med.copy()   # outgoing fader dump forced into mid-phrase: centre early, width at its 1-bar floor
    bad[names.index('fader.out.width_bars')] = 1.0; bad[names.index('fader.out.centre_rel')] = -9.0
    assert RC.violations(bad, 32, 128, 64, SA, SB)['fader_step'] >= v['fader_step']


def test_pros_pass_the_smoothness_checks_in_the_calibration():
    import grader as G
    for c in ('knob_smooth', 'knob_range', 'knob_unity', 'fader_mono'): assert G.RCAL['checks'][c]['pro_pass'] == 1.0
    assert G.RCAL['n_pro'] >= 100

def test_screen_keeps_close_seed1_and_drops_far():
    import runner as R
    assert R.screened(44.0, 44.479, 0.15) is True
    assert R.screened(44.4, 44.479, 0.15) is False
    assert R.screened(44.329, 44.479, 0.15) is False  # on the line (>=) still spends seeds 2 and 3
    assert R.screened(44.328, 44.479, 0.15) is True
    assert abs(R.screen_margin() - 0.15) < 1e-9 and R.n_proposals() >= 3


def test_pin_math_threads_sets_known_env(monkeypatch):
    import worker, os
    worker.pin_math_threads(2)
    for k in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
        assert os.environ[k] == '2'
