"""Full-mix renders and official evals resolve the same rules.json defaults (issue #46)."""
import inspect, json, os, sys
ROOT = '/workspace/mixes'
sys.path.insert(0, f'{ROOT}/protrans')
import rules_env as RE
import paths

SHIPPED = {
    'BLEND_LOCK': '1',
    'FADE': 'long',
    'SWAP_POS': '0.21',
    'HIGH_OFS': '8',
    'BASS_SWAP_BARS': '3',
    'RIDEGATE': '1',
    'RIDEGATE_LOCK': '1',
    'RIDEGATE_PUMP': '1',
    'HIGH_SWAP': '1',
    'STRUCT': '1',
    'TAIL_EXIT': '6',
    'LONG_SOLO': '16',
    'LONG_SWAP': 'exit',
    'LONG_SOLO_STRUCT': '1',
    'BAND_EQ': '1',
}


def _clear_keys(monkeypatch):
    for k in list(RE.RULE_KEYS) + ['RIDEGATE_OFF', 'LINGER_SHIFT_OFF', 'BASS_WAIT_OFF', 'BAND_EQ_OFF']:
        monkeypatch.delenv(k, raising=False)


def test_official_and_fullmix_resolve_identical_defaults(monkeypatch):
    _clear_keys(monkeypatch)
    official = RE.apply_rules()
    # simulate a full-mix process env that has no rules keys set
    env = {}
    filled = RE.apply_to_environ(environ=env)
    # every key official would export is present and equal on the full-mix path
    assert official == {k: filled[k] for k in official}
    for k, v in SHIPPED.items():
        assert official[k] == v, (k, official.get(k), v)
        assert env[k] == v


def test_explicit_env_overrides_on_fullmix_path(monkeypatch):
    _clear_keys(monkeypatch)
    env = {'BLEND_LOCK': '0', 'FADE': 'tail', 'SWAP_POS': '0.35'}
    filled = RE.apply_to_environ(environ=env)
    assert filled['BLEND_LOCK'] == '0' and env['BLEND_LOCK'] == '0'
    assert filled['FADE'] == 'tail'
    assert filled['SWAP_POS'] == '0.35'
    # other shipped defaults still fill in
    assert filled['RIDEGATE'] == '1' and env['RIDEGATE'] == '1'
    assert filled['HIGH_OFS'] == '8'


def test_official_apply_rules_uses_the_rules_dict_for_cohort_arms(monkeypatch):
    """Cohort trials mutate a rules copy; those values must win over a leftover env key."""
    _clear_keys(monkeypatch)
    monkeypatch.setenv('FADE', 'tail')
    file_rules = RE.load_rules()
    official = RE.apply_rules(file_rules)
    assert official['FADE'] == 'long'   # rules.json, not the leftover env
    arm = dict(file_rules, FADE='lin', BLEND_LOCK=0)
    got = RE.apply_rules(arm)
    assert got['FADE'] == 'lin' and got['BLEND_LOCK'] == '0'


def test_ridegate_off_rollback_wins_on_both_paths(monkeypatch):
    _clear_keys(monkeypatch)
    monkeypatch.setenv('RIDEGATE_OFF', '1')
    official = RE.apply_rules()
    assert official['RIDEGATE'] == official['RIDEGATE_LOCK'] == official['RIDEGATE_PUMP'] == '0'
    env = {'RIDEGATE': '1', 'RIDEGATE_LOCK': '1', 'RIDEGATE_PUMP': '1', 'RIDEGATE_OFF': '1'}
    filled = RE.apply_to_environ(environ=env)
    assert filled['RIDEGATE'] == filled['RIDEGATE_LOCK'] == filled['RIDEGATE_PUMP'] == '0'


def test_band_eq_off_rollback_wins_on_both_paths(monkeypatch):
    _clear_keys(monkeypatch)
    official = RE.apply_rules()
    assert official['BAND_EQ'] == '1'
    monkeypatch.setenv('BAND_EQ_OFF', '1')
    official = RE.apply_rules()
    assert official['BAND_EQ'] == '0'
    env = {'BAND_EQ': '1', 'BAND_EQ_OFF': '1'}
    filled = RE.apply_to_environ(environ=env)
    assert filled['BAND_EQ'] == '0' and env['BAND_EQ'] == '0'


def test_fullmix_entry_points_call_apply_to_environ_before_reading_defaults():
    """mix_simple, plan_search and joint_plan must load rules before they read FADE / SWAP_POS / BLEND_LOCK."""
    for rel, needles in (
        ('src2/mix_simple.py', ("apply_to_environ()", "os.environ.get('SWAP_POS'", "os.environ.get('FADE'")),
        ('src2/plan_search.py', ("apply_to_environ()",)),
        ('src2/joint_plan.py', ("apply_to_environ()", "os.environ.update(ENV)")),
    ):
        src = open(f'{ROOT}/{rel}').read()
        assert 'apply_to_environ' in src, rel
        i_apply = src.index('apply_to_environ()')
        for n in needles[1:]:
            assert src.index(n) > i_apply, (rel, n)


def test_rules_json_matches_shipped_defaults():
    rules = json.load(open(paths.RULES))
    assert str(rules['BLEND_LOCK']) == '1'
    assert rules['FADE'] == 'long'
    assert float(rules['SWAP_POS']) == 0.21
    assert int(rules['HIGH_OFS']) == 8
    assert int(rules['RIDEGATE']) == 1
    assert int(rules['BAND_EQ']) == 1
