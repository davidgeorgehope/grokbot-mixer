"""Pro pass: picker error vs pro matches the stored per-row error; check registry flags a check that fails >5% of pros; no pro data is not 'trustworthy'."""
import sys, json, os, glob
import pytest
sys.path.insert(0, '/workspace/mixes/protrans')
import pro_pass as PP
CK = '/workspace/mixes/protrans/replica/gate_ckpt/n1126f_rgdef.jsonl'
def test_pair_errors_match_stored_err():
    rows = [json.loads(l) for l in open(CK)][:6]
    if PP.pair_errors(rows[0]['id'], rows[0]) is None:
        pytest.skip('corpus_v2 features not on this box')
    for r in rows:
        e = PP.pair_errors(r['id'], r); assert abs(e['exit'] - r['err']['exit']) < 0.01 and abs(e['cue'] - r['err']['cue']) < 0.01
def test_null_scale_is_worse_than_perfect():
    if not glob.glob(os.path.join(PP.FEAT, '*.json')):
        pytest.skip('corpus_v2 features not on this box')
    z = PP.null_errors(); assert z['exit'] > 20 and z['n_pros'] > 1000
def test_suspect_rule_and_no_data():
    a = PP.annotate({'E1': 1, 'X1': 1, 'bassgap': 0}); assert a['E1']['suspect'] and a['E1']['pro_fail_rate'] > 0.05
    assert a['X1']['pro_fail_rate'] is None and not a['X1']['suspect']; assert not a['bassgap']['suspect']
def test_markdown_renders():
    assert 'Pro pass' in PP.markdown(PP.report(None, {'N1': 1}))
