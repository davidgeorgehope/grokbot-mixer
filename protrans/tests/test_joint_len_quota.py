"""JOINT_LEN_QUOTA (n1129): per-mix length quota for the joint picker. Off by default; loud when on without a map."""
import os, sys, json
sys.path.insert(0, '/workspace/mixes/protrans/replica')
import pytest
import joint_len_quota as Q, joint_picker as J


def test_quota_counts_sum_and_rate():
    t = {8: 0.374, 16: 0.354, 32: 0.272}
    for n in (1, 2, 7, 12, 27):
        q = Q.quotas(n, t)
        assert sum(q.values()) == n
        for c in t:
            assert abs(q[c] - t[c] * n) < 1.0


def test_assign_mix_prefers_low_loss():
    es = [dict(key='a', top=1.0, best={'8': dict(score=1.0), '16': dict(score=-5.0), '32': dict(score=-5.0)}),
          dict(key='b', top=1.0, best={'8': dict(score=0.9), '16': dict(score=0.95), '32': dict(score=1.0)}),
          dict(key='c', top=1.0, best={'8': dict(score=0.0), '16': dict(score=1.0), '32': dict(score=0.0)})]
    m = Q.assign_mix(es, {8: 1 / 3, 16: 1 / 3, 32: 1 / 3})
    assert m == {'a': 8, 'b': 32, 'c': 16}


def test_off_by_default_and_loud_without_map(monkeypatch):
    monkeypatch.delenv('JOINT_LEN_QUOTA', raising=False)
    assert J.len_map_x({'_pair_key': 'x>y'}) is None
    monkeypatch.setenv('JOINT_LEN_QUOTA', '1'); monkeypatch.delenv('JOINT_LEN_MAP', raising=False)
    with pytest.raises(RuntimeError):
        J.len_map_x({'_pair_key': 'x>y'})
    monkeypatch.setenv('JOINT_LEN_MAP', json.dumps({'x>y': 32}))
    assert J.len_map_x({'_pair_key': 'x>y'}) == 32
    with pytest.raises(RuntimeError):
        J.len_map_x({'_pair_key': 'p>q'})
    monkeypatch.setenv('JOINT_LEN_QUOTA_OFF', '1')
    assert J.len_map_x({'_pair_key': 'p>q'}) is None


def test_rules_json_keeps_quota_off():
    r = json.load(open('/workspace/mixes/protrans/rules.json'))
    assert not r.get('JOINT_LEN_QUOTA')
