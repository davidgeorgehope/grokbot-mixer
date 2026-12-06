"""Port guards (2026-12-06): a ported candidate is loaded from ITS OWN commit tree, and referencing a train_lib symbol its commit lacks fails loudly."""
import os, sys, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import port

HC = port.HC


def _commits():
    return subprocess.run(['git', 'log', '--format=%h'], cwd=HC, capture_output=True, text=True).stdout.split()


def test_every_committed_candidate_resolves_its_train_lib_symbols(tmp_path):
    for i, sha in enumerate(_commits()[:12]):
        t = port.materialize(sha, str(tmp_path / f't{i}'))
        assert port.check_symbols(t) == [], (sha, port.check_symbols(t))


def test_missing_symbol_is_caught(tmp_path):
    t = port.materialize(_commits()[-1], str(tmp_path / 'base'))   # the baseline tree
    src = open(os.path.join(t, 'candidate.py')).read().replace('rank.lambdamart(', 'rank.two_tower_lambdamart(')
    open(os.path.join(t, 'candidate.py'), 'w').write(src)
    assert any('two_tower_lambdamart' in m for m in port.check_symbols(t))


def test_two_tower_commit_has_its_own_train_lib(tmp_path):
    t = port.materialize('49fe992a0b', str(tmp_path / 'tt'))
    assert 'def two_tower_lambdamart' in open(os.path.join(t, 'train_lib', 'rank.py')).read()
    head = subprocess.run(['git', 'show', '7bc28bdc62:train_lib/rank.py'], cwd=HC, capture_output=True, text=True).stdout
    assert 'two_tower_lambdamart' not in head   # the parent keep lacks it: loading another commit's train_lib is exactly the bug
    assert port.check_symbols(t) == []
