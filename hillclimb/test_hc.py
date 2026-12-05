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
                if (s, k) in RN.DISCRETE: assert v in RN.DISCRETE[(s, k)]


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
    assert kinds.count('wildcard') == 4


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
