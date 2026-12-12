"""issue #47: eval_gate.pairs() must find official fresh18 audio in the crate (src2),
not only feat_lib / fresh_src, and must not require both sides in the same root."""
import json, os, sys
import pytest

sys.path.insert(0, '/workspace/mixes/protrans/replica')
sys.path.insert(0, '/workspace/mixes/protrans')
import eval_gate as EG

FRESH18 = '/workspace/mixes/protrans/replica/gate_ckpt/n1127f_joint_r1fix.jsonl'


def test_source_audio_mixes_roots(tmp_path, monkeypatch):
    flib = tmp_path / 'feat_lib'
    crate = tmp_path / 'src2'
    flib.mkdir(); crate.mkdir()
    (flib / 'aaa.m4a').write_bytes(b'x')
    (crate / 'bbb.m4a').write_bytes(b'y')
    roots = [str(flib), str(crate)]
    assert EG.source_audio('aaa', roots).endswith('feat_lib/aaa.m4a')
    assert EG.source_audio('bbb', roots).endswith('src2/bbb.m4a')
    assert EG.source_audio('ccc', roots) is None


def test_official_fresh18_all_resolve_without_extra_src(monkeypatch):
    monkeypatch.delenv('EXTRA_SRC', raising=False)
    want = [json.loads(l)['id'] for l in open(FRESH18) if l.strip()]
    assert len(want) == 18
    recs = EG.pairs()
    missing = EG.missing_ids(want, recs)
    if len(missing) == len(want):
        pytest.skip('official fresh18 source audio not on this box')
    assert not missing, f'official fresh18 missing from pairs() without EXTRA_SRC: {missing}'
    by = {r['id']: r for r in recs}
    for i in want:
        assert os.path.exists(by[i]['sa']) and os.path.exists(by[i]['sb']), i


def test_missing_ids_reports_only_gaps():
    recs = [dict(id='keep__00', mix='keep', src='corpus_v2')]
    assert EG.missing_ids(['keep__00', 'gone__01'], recs) == ['gone__01']
    assert EG.missing_ids(['corpus_v2'], recs) == []


def test_fresh_pick_jobs_are_picklable(monkeypatch):
    """render_fresh used a nested _pick_fresh that ProcessPoolExecutor could not pickle
    (eval-v24lb-fresh18-1129 rc=3). Jobs must go through the module-level SX._pick."""
    import pickle
    import measure_sx_1128 as SX
    import eval_v24lb_1129 as EV
    monkeypatch.delenv('EXTRA_SRC', raising=False)
    want = [json.loads(l)['id'] for l in open(FRESH18) if l.strip()]
    if len(EG.missing_ids(want, EG.pairs())) == len(want):
        pytest.skip('official fresh18 source audio not on this box')
    recs = EV._fresh_recs()
    assert len(recs) == 18
    pickle.dumps(EV._pick_fresh)
    pickle.dumps(EV._fresh_eval_one)
    pickle.dumps((EV._pick_fresh, (recs[0], 0, EV.DELTA)))
    job = (dict(id=recs[0]['id'], a={'yt': recs[0]['a']}, b={'yt': recs[0]['b']},
                sa=recs[0]['sa'], sb=recs[0]['sb'], hint=recs[0]['hint']), 1000, EV.DELTA)
    pickle.dumps((SX._pick, job))
