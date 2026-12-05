"""joint_pack_v24lb_pro is the default ML picker pack (v24lb recipe retrained on pro rows only, 2026-12-05).

Rollback to the previous r1 pack is explicit: JOINT_V24LB_OFF=1, JOINT_V24LB=0,
or JOINT_PACK pointing at joint_pack. Missing packs raise; no silent fallback.
"""
import os, sys
import pytest
sys.path.insert(0, '/workspace/mixes/protrans/replica')
sys.path.insert(0, '/workspace/mixes/protrans')
import joint_picker as J
import rules_env as E


def test_v24lb_is_default_with_explicit_rollback(monkeypatch):
    monkeypatch.delenv('JOINT_V24LB', raising=False)
    monkeypatch.delenv('JOINT_V24LB_OFF', raising=False)
    monkeypatch.delenv('JOINT_PACK', raising=False)
    assert J.pack_dir().endswith('joint_pack_v24lb_pro')
    assert J.pack_dir() == J.PACK_DIR_V24LB
    assert os.path.isdir(J.PACK_DIR_V24LB)
    assert os.path.exists(os.path.join(J.PACK_DIR_V24LB, 'pack.json'))
    # rollback to the previous r1 pack
    assert J.pack_dir(env={'JOINT_V24LB_OFF': '1'}) == J.PACK_DIR
    assert J.pack_dir(env={'JOINT_V24LB': '0'}) == J.PACK_DIR
    assert J.PACK_DIR.endswith('joint_pack')
    assert os.path.exists(os.path.join(J.PACK_DIR, 'pack.json'))
    # opt-in still resolves to v24lb
    assert J.pack_dir(env={'JOINT_V24LB': '1'}) == J.PACK_DIR_V24LB
    # explicit JOINT_PACK / dest always wins
    assert J.pack_dir(env={'JOINT_PACK': '/tmp/custom-pack'}) == '/tmp/custom-pack'
    assert J.pack_dir(dest='/tmp/explicit', env={'JOINT_V24LB_OFF': '1'}) == '/tmp/explicit'


def test_no_silent_fallback_when_default_pack_missing(monkeypatch, tmp_path):
    monkeypatch.delenv('JOINT_V24LB', raising=False)
    monkeypatch.delenv('JOINT_V24LB_OFF', raising=False)
    monkeypatch.delenv('JOINT_PACK', raising=False)
    monkeypatch.setattr(J, 'PACK_DIR_V24LB', str(tmp_path / 'missing_v24lb'))
    with pytest.raises(FileNotFoundError, match='no silent fallback'):
        J.pack_dir()
    # rollback pack missing also raises rather than falling back to v24lb
    monkeypatch.setattr(J, 'PACK_DIR', str(tmp_path / 'missing_r1'))
    with pytest.raises(FileNotFoundError, match='no silent fallback'):
        J.pack_dir(env={'JOINT_V24LB_OFF': '1'})


def test_flag_is_forwarded_on_the_official_path():
    assert 'JOINT_V24LB' in E.RULE_KEYS
    assert 'JOINT_V24LB_OFF' in E.RULE_KEYS
    assert 'JOINT_PACK' in E.RULE_KEYS
    assert E.DEFAULTS.get('JOINT_V24LB') == 1
    env = E.apply_rules({'JOINT_PICKER': 1}, environ={})
    assert env['JOINT_V24LB'] == '1'
    env = E.apply_rules({'JOINT_V24LB': 1}, environ={'JOINT_V24LB_OFF': '1'})
    assert env['JOINT_V24LB'] == '0'
