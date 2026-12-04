"""JOINT_STYLE_MAP (n1204 research flag): per-mix DJ-style dial (exit depth + length class) for the joint picker. Off by default;
loud when a pair is missing; explicit rollback flag."""
import sys, json
sys.path.insert(0, '/workspace/mixes/protrans/replica')
import pytest
import joint_picker as J


def test_off_by_default_loud_and_rollback(monkeypatch):
    monkeypatch.delenv('JOINT_STYLE_MAP', raising=False)
    assert J.style_map_entry({'_pair_key': 'x>y'}) is None
    monkeypatch.setenv('JOINT_STYLE_MAP', json.dumps({'x>y': {'X': 16, 'early': False}}))
    assert J.style_map_entry({'_pair_key': 'x>y'}) == {'X': 16, 'early': False}
    with pytest.raises(RuntimeError):
        J.style_map_entry({'_pair_key': 'p>q'})
    monkeypatch.setenv('JOINT_STYLE_MAP_OFF', '1')
    assert J.style_map_entry({'_pair_key': 'p>q'}) is None


def test_early_exit_definition():
    sa = {'drops': [[32, 96], [128, 192]]}
    assert J._early(sa, 100) and not J._early(sa, 180) and not J._early({'drops': [[32, 96]]}, 40)


def test_rules_json_keeps_style_map_off():
    r = json.load(open('/workspace/mixes/protrans/rules.json'))
    assert not r.get('JOINT_STYLE_MAP')
