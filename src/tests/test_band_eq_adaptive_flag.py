"""BAND_EQ_ADAPTIVE is off by default; live pack stays pack_v4 (issue #27 candidate)."""
import os, sys
import pytest
sys.path.insert(0, '/workspace/mixes/src2')
sys.path.insert(0, '/workspace/mixes/protrans')
import band_eq as B
import rules_env as E


def test_adaptive_pack_is_opt_in(monkeypatch):
    monkeypatch.delenv('BAND_EQ_ADAPTIVE', raising=False)
    monkeypatch.delenv('BAND_EQ_PACK', raising=False)
    assert B.pack_dir() == B.PACK_DIR
    assert B.PACK_DIR.endswith('pack_v4')
    assert os.path.exists(os.path.join(B.PACK_DIR, 'pack.json'))
    assert B.flag_on({})
    # opt in
    assert B.pack_dir(env={'BAND_EQ_ADAPTIVE': '1'}) == B.PACK_V5_ADAPTIVE_DIR
    assert B.PACK_V5_ADAPTIVE_DIR.endswith('pack_v5_adaptive')
    # explicit BAND_EQ_PACK always wins
    assert B.pack_dir(env={'BAND_EQ_ADAPTIVE': '1', 'BAND_EQ_PACK': '/tmp/custom-beq'}) == '/tmp/custom-beq'
    assert B.pack_dir(dest='/tmp/explicit', env={'BAND_EQ_ADAPTIVE': '1'}) == '/tmp/explicit'
    # off / unset stay on pack_v4
    assert B.pack_dir(env={'BAND_EQ_ADAPTIVE': '0'}) == B.PACK_DIR
    assert B.pack_dir(env={'BAND_EQ_ADAPTIVE': ''}) == B.PACK_DIR


def test_adaptive_pack_file_present():
    assert os.path.isdir(B.PACK_V5_ADAPTIVE_DIR)
    pj = os.path.join(B.PACK_V5_ADAPTIVE_DIR, 'pack.json')
    assert os.path.exists(pj)
    import json
    p = json.load(open(pj))
    assert p.get('kind') == 'length'
    assert p.get('version', '').startswith('band_eq_v5_adaptive')
    assert p.get('n', 0) >= 500


def test_flag_is_forwarded_on_the_official_path():
    assert 'BAND_EQ_ADAPTIVE' in E.RULE_KEYS
    assert 'BAND_EQ_PACK' in E.RULE_KEYS
    assert 'BAND_EQ_ADAPTIVE' not in E.DEFAULTS
    env = E.apply_rules({})
    assert env.get('BAND_EQ') == '1'
    assert 'BAND_EQ_ADAPTIVE' not in env
