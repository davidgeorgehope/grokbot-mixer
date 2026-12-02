"""BAND_EQ_HIGHS_OVL (2026-12-02, issue #61): highs.out.end_db from the pro outgoing-highs knob measured while both decks
play (pack_v4/highs_ovl.json), instead of pack_v4's end-of-blend value (+5.3 dB at 12-20 bars, a deck-separation leak).
Only that parameter changes; both engines (default + joint record) carry the override in the pack version string."""
import json, os, sys
import numpy as np
import pytest
sys.path.insert(0, '/workspace/mixes/src2'); sys.path.insert(0, '/workspace/mixes/protrans')
import band_eq as B
import rules_env as E

SA = dict(drop1=32, drops=[[32, 96]], intro_end=16, outro_start=160, music_end=192, n_bars=200)
SB = dict(drop1=48, drops=[[48, 112]], intro_end=16, outro_start=160, music_end=192, n_bars=200)


def _choose(monkeypatch, on, X=16.0, a0=64.0, b0=40.0, off=False):
    monkeypatch.delenv('BAND_EQ_HIGHS_OVL', raising=False); monkeypatch.delenv('BAND_EQ_HIGHS_OVL_OFF', raising=False)
    monkeypatch.delenv('BAND_EQ_PACK', raising=False); monkeypatch.delenv('BAND_EQ_ADAPTIVE', raising=False)
    if on:
        monkeypatch.setenv('BAND_EQ_HIGHS_OVL', '1')
    if off:
        monkeypatch.setenv('BAND_EQ_HIGHS_OVL_OFF', '1')
    return B.choose(SA, SB, a0, b0, X, {}, B.pack())


def test_flag_wiring_and_rollback():
    assert not B.highs_ovl_on({}) and B.highs_ovl_on({'BAND_EQ_HIGHS_OVL': '1'})
    assert not B.highs_ovl_on({'BAND_EQ_HIGHS_OVL': '1', 'BAND_EQ_HIGHS_OVL_OFF': '1'})
    assert 'BAND_EQ_HIGHS_OVL' in E.RULE_KEYS and 'BAND_EQ_HIGHS_OVL_OFF' in E.RULE_KEYS


def test_only_highs_out_end_changes(monkeypatch):
    a = _choose(monkeypatch, False); b = _choose(monkeypatch, True)
    for k in a['params']:
        if k != B.HIGHS_OVL_PARAM:
            assert a['params'][k] == b['params'][k], k
    T = B.highs_ovl_table()
    assert T['p5'] <= b['params'][B.HIGHS_OVL_PARAM] <= T['p95']
    assert b['params'][B.HIGHS_OVL_PARAM] < a['params'][B.HIGHS_OVL_PARAM]   # 16-bar: the +6 dB end-of-blend leak is gone
    assert _choose(monkeypatch, True, off=True)['params'] == a['params']      # rollback is bit-identical to the pack


def test_table_is_pro_fitted():
    T = B.highs_ovl_table()
    assert T['n'] >= 300 and T['n_djs'] >= 20 and 'adaptive' in T['source']
    assert all(r['cls'] in ('dd', 'other') for r in T['rows'])


def test_version_carries_override_and_joint_record_must_match():
    P = B.pack()
    assert B.pack_version(P, {}) == P['version']
    assert B.pack_version(P, {'BAND_EQ_HIGHS_OVL': '1'}) == P['version'] + '+highs_ovl'


def test_pair_class_matches_pair_feats_layout():
    x = B.pair_feats(SA, SB, 64.0, 56.0, 16.0)
    assert B.pair_class(x) == 'dd'
    x = B.pair_feats(SA, SB, 120.0, 0.0, 16.0)
    assert B.pair_class(x) == 'other'
