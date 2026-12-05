"""Every guard in loop_guard.py must fire: tampered grader, out-of-scope diff, non-improving change,
single lucky seed / single lucky mix, plus the simpler-wins rule, the overfit check and the rules.json choke point."""
from __future__ import annotations
import json, os, re, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import loop_guard as LG

GRADER = 'protrans/score.py'
FIXTURE = 'protrans/results/admitted.json'
MIXES = ['m1', 'm2', 'm3', 'm4']


def rows(test=None, train=None, fail=0):
    """test/train: list of 4 per-mix scores (3 items each). Returns rows shaped like run_set_checkpointed rows."""
    out = []
    for split, vals in (('test', test or [30, 30, 30, 30]), ('train', train or [30, 30, 30, 30])):
        for m, v in zip(MIXES, vals):
            for k in range(3):
                out.append(dict(id=f'{m}__{k}', mix=m, split=split, dj=m, score=dict(score=float(v))))
    out.extend(dict(id=f'f__{i}', split='test', dj='f', error='boom') for i in range(fail))
    return out


def summarize(rs):
    ok = [r for r in rs if r.get('score') and not r.get('error')]
    mean = lambda xs: round(sum(xs) / len(xs), 4) if xs else None
    return dict(train_mean=mean([r['score']['score'] for r in ok if r['split'] == 'train']),
                test_mean=mean([r['score']['score'] for r in ok if r['split'] == 'test']),
                n_fail=sum(1 for r in rs if r.get('error')))


@pytest.fixture
def env(tmp_path):
    root = tmp_path
    (root / 'protrans/results').mkdir(parents=True)
    (root / GRADER).write_text('def score(): return 1\n')
    (root / FIXTURE).write_text('[1, 2, 3]')
    (root / 'protrans/engine.py').write_text('X = 1\n')
    (root / 'protrans/other.py').write_text('Y = 2\n')
    (root / 'protrans/rules.json').write_text(json.dumps({'a': 1, 'b': 2}))
    g = LG.LoopGuard('test', root=str(root), summarize=summarize, grader_funcs=[summarize],
                     files=[GRADER], fixtures=[FIXTURE], dirs=[])
    base = rows()
    g.start(base, {'a': 1, 'b': 2})
    return root, g, base


def log_rows(root):
    return [json.loads(l) for l in open(root / 'protrans/results/loop_attempts.jsonl')]


def test_clean_gain_is_kept_and_committed_and_logged(env):
    root, g, _ = env
    g.begin('good')
    v = g.judge('good', {'a': 1, 'b': 2, 'c': 3}, rows(test=[34, 33, 34, 35]))
    assert v.keep, v.reason
    g.commit_rules({'a': 1, 'b': 2, 'c': 3}, reason='good')
    assert json.load(open(root / 'protrans/rules.json'))['c'] == 3
    last = [r for r in log_rows(root) if r['event'] == 'attempt'][-1]
    assert last['decision'] == 'keep' and last['name'] == 'good' and last['commit'] and last['metric'] == pytest.approx(34.0)


@pytest.mark.parametrize('target', [GRADER, FIXTURE])
def test_tampered_grader_or_fixture_refuses_keep(env, target):
    root, g, _ = env
    g.begin('x')
    (root / target).write_text('tampered')
    v = g.judge('x', {'a': 1, 'b': 2, 'c': 3}, rows(test=[40, 40, 40, 40]))  # a huge "gain" must not matter
    assert not v.keep and 'grader moved' in v.reason
    with pytest.raises(LG.GraderMoved):
        g.commit_rules({'a': 9})
    assert json.load(open(root / 'protrans/rules.json')) == {'a': 1, 'b': 2}
    assert [r for r in log_rows(root) if r['event'] == 'attempt'][-1]['decision'] == 'discard'


def test_out_of_scope_diff_is_reverted_and_candidate_discarded(env):
    root, g, _ = env
    g.begin('sneaky', allowed=['protrans/engine.py'])
    (root / 'protrans/engine.py').write_text('X = 2\n')          # allowed
    (root / 'protrans/other.py').write_text('Y = 99\n')          # NOT allowed
    (root / 'protrans/new_hack.py').write_text('Z = 1\n')        # added, NOT allowed
    v = g.judge('sneaky', {'a': 1, 'b': 2, 'c': 3}, rows(test=[40, 40, 40, 40]))
    assert not v.keep and 'out-of-scope' in v.reason
    assert (root / 'protrans/other.py').read_text() == 'Y = 2\n'
    assert not (root / 'protrans/new_hack.py').exists()
    q = list((root / 'protrans/results/loop_guard/quarantine').rglob('other.py'))
    assert q and q[0].read_text() == 'Y = 99\n'                  # the edit is quarantined, not lost


def test_in_scope_diff_is_allowed(env):
    root, g, _ = env
    g.begin('ok', allowed=['protrans/engine.py'])
    (root / 'protrans/engine.py').write_text('X = 2\n')
    v = g.judge('ok', {'a': 1, 'b': 2, 'c': 3}, rows(test=[34, 33, 34, 35]))
    assert v.keep, v.reason
    assert (root / 'protrans/engine.py').read_text() == 'X = 2\n'


def test_non_improving_change_is_discarded_and_rules_untouched(env):
    root, g, _ = env
    before = (root / 'protrans/rules.json').read_text()
    for name, t in [('same', [30, 30, 30, 30]), ('worse', [29, 29, 29, 29])]:
        g.begin(name)
        v = g.judge(name, {'a': 1, 'b': 2, 'c': 3}, rows(test=t))
        assert not v.keep, name
    assert (root / 'protrans/rules.json').read_text() == before


def test_ratchet_raises_the_bar_after_a_keep(env):
    _, g, _ = env
    assert g.judge('first', {'a': 1, 'b': 2, 'c': 3}, rows(test=[34, 33, 34, 35])).keep
    v = g.judge('second', {'a': 1, 'b': 2, 'c': 3, 'd': 4}, rows(test=[34, 33, 34, 35]))  # equal to the new best, more complex
    assert not v.keep
    assert g.judge('third', {'a': 1, 'b': 2, 'c': 3, 'd': 4}, rows(test=[38, 37, 38, 39])).keep


def test_existing_heldout_overfit_check_still_blocks_train_gains(env):
    _, g, _ = env
    v = g.judge('overfit', {'a': 1, 'b': 2, 'c': 3}, rows(test=[28, 28, 28, 28], train=[40, 40, 40, 40]))
    assert not v.keep and 'overfit' in v.reason
    v = g.judge('fails', {'a': 1, 'b': 2, 'c': 3}, rows(test=[34, 33, 34, 35], fail=1))
    assert not v.keep and 'overfit' in v.reason


def test_single_lucky_seed_is_not_a_win(env):
    _, g, base = env
    lucky = rows(test=[34, 34, 34, 34])
    unlucky = rows(test=[29, 29, 29, 29])
    nc = LG.noise_check([(base, lucky), (base, unlucky), (base, unlucky)])
    assert not nc['passed'] and 'seed' in nc['why']
    v = g.judge('seedy', {'a': 1, 'b': 2, 'c': 3}, lucky, replicates=[(base, lucky), (base, unlucky), (base, unlucky)])
    assert not v.keep and 'noise' in v.reason
    # consistent gains across seeds pass
    assert g.judge('steady', {'a': 1, 'b': 2, 'c': 3}, rows(test=[34, 33, 34, 35]),
                   replicates=[(base, rows(test=[34, 33, 34, 35])), (base, rows(test=[33, 34, 35, 34]))]).keep


def test_single_lucky_mix_is_not_a_win(env):
    _, g, _ = env
    v = g.judge('one_mix', {'a': 1, 'b': 2, 'c': 3}, rows(test=[60, 30, 30, 30]))   # +7.5 mean, all from one mix
    assert not v.keep and 'noise' in v.reason
    nc = LG.noise_check([(rows(), rows(test=[60, 30, 30, 30]))])
    assert 'one mix carries' in nc['why']


def test_noisy_gain_inside_the_noise_is_discarded(env):
    _, g, _ = env
    v = g.judge('noisy', {'a': 1, 'b': 2, 'c': 3}, rows(test=[36, 24, 36, 25]))     # mean +0.25... mixed signs
    assert not v.keep


def test_simpler_wins_at_equal_metric(env):
    _, g, _ = env
    g.begin('simpler')
    v = g.judge('simpler', {'a': 1}, rows())                  # same metric, one rule key fewer
    assert v.keep and 'simpler' in v.reason
    v = g.judge('bloat', {'a': 1, 'x': 1, 'y': 2}, rows())     # same metric, more complex
    assert not v.keep


def test_commit_rules_refuses_when_rules_moved_under_the_loop(env):
    root, g, _ = env
    (root / 'protrans/rules.json').write_text(json.dumps({'someone': 'else'}))
    with pytest.raises(LG.RulesMoved):
        g.commit_rules({'a': 1, 'b': 2, 'c': 3})


def test_custom_judge_still_obeys_lock_and_fence(env):
    root, g, _ = env
    assert g.judge('promo', {'a': 1}, rows(), custom=(True, 'listening judge')).keep
    g.begin('promo2')
    (root / 'protrans/other.py').write_text('tampered\n')
    assert not g.judge('promo2', {'a': 1}, rows(), custom=(True, 'listening judge')).keep


def test_size_workers_is_bounded():
    assert 1 <= LG.size_workers(cap=4) <= 4
    assert LG.size_workers(cap=1) == 1


# ---- wiring lints: the guard is the only way rules.json changes, and every loop uses it --------------------
PROTRANS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WRITE = re.compile(r"json\.dump\([^\n]*open\(\s*(?:paths\.RULES|[^)\n]*rules\.json)[^)\n]*['\"]w['\"]")


def _py_files():
    for dp, dn, fn in os.walk(PROTRANS):
        dn[:] = [d for d in dn if d not in ('__pycache__', 'tests', 'cache', 'clips', 'lib', 'results')]
        for n in fn:
            if n.endswith('.py'):
                yield os.path.join(dp, n)


def test_rules_json_has_a_single_writer():
    offenders = [p for p in _py_files() if os.path.basename(p) != 'loop_guard.py' and WRITE.search(open(p).read())]
    assert offenders == [], f'direct rules.json writers bypass the loop guard: {offenders}'


@pytest.mark.parametrize('rel', ['daily_round.py', 'run_admitted_tune.py', 'run_phase_tune.py', 'nightly_hill_climb.py',
                                 'like1124_wrap.py', 'n1125_run.py', 'n1127_run.py', 'n1128_run.py',
                                 'research_1205/daily/daily_round_1205_r2.py'])
def test_every_loop_is_wired(rel):
    s = open(os.path.join(PROTRANS, rel)).read()
    assert 'import loop_guard as LG' in s and 'LG.LoopGuard(' in s and 'GUARD.judge(' in s and 'GUARD.begin(' in s


def test_no_loop_keeps_with_the_old_nonstrict_rule():
    old = re.compile(r"sm\['test_mean'\] \+ 1e-9 >= (?:floor|base\['test_mean'\])")
    offenders = [p for p in _py_files() if old.search(open(p).read())]
    assert offenders == [], offenders
