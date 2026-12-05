"""Pros-only training guard (the listener 2026-12-05): his ratings/verdicts are evaluation only and must never reach training."""
import json, os, re, sys
import numpy as np
import pytest

ROOT = '/workspace/mixes'
sys.path[:0] = [f'{ROOT}/protrans', f'{ROOT}/protrans/replica', f'{ROOT}/src2']
import pro_only as PO
import joint_picker as J
import listener_prefs as LP
import loop_guard as LG

PRO = dict(id='hybrid_minds_ukf__00', set='dev', dj='Hybrid Minds', pro_out=97, pro_in=33, pro_ov=16)


def test_pro_rows_pass():
    assert PO.check_rows([PRO, dict(PRO, set='fresh')], 't') and PO.check_sets({'dev'}, 't') is None


@pytest.mark.parametrize('bad', [dict(PRO, set='pref'), dict(PRO, rating_ours=4), dict(PRO, preferred='joint'),
                                 dict(PRO, ratings={'pro': 5}), dict(PRO, pref_strength=1.0)])
def test_listener_rows_raise(bad):
    with pytest.raises(PO.NonProLabel):
        PO.check_rows([PRO, bad], 't')


def test_listener_files_refused():
    for p in (f'{ROOT}/ratings.jsonl', f'{ROOT}/protrans/log.jsonl', f'{ROOT}/protrans/replica/listener_prefs.jsonl',
              f'{ROOT}/src2/pair_prefs.json', f'{ROOT}/daily/log.jsonl'):
        with pytest.raises(PO.NonProLabel):
            PO.forbid_source(p, 't')
    PO.forbid_source(f'{ROOT}/protrans/results/admitted.json', 't')  # pro corpus is fine


def test_listener_prefs_cannot_build_training_rows():
    assert LP.usable()  # the verdicts are still there for evaluation
    with pytest.raises(PO.NonProLabel):
        LP.pref_rows({})


def test_joint_featurize_rejects_listener_row():
    with pytest.raises(PO.NonProLabel):
        J.featurize([dict(PRO, set='pref')])


def _tiny_export(d, sets):
    n = len(sets); X = np.random.RandomState(0).rand(3 * n, 4).astype(np.float32)
    np.savez_compressed(os.path.join(d, 'feats.npz'), X=X, yparts=np.zeros((3 * n, 3)), grp=np.full(n, 3), gw=np.ones(n),
                        sets=np.array(sets), djs=np.array(['a'] * n))
    np.save(os.path.join(d, 'X32.npy'), X)


def test_joint_load_and_fit_refuse_listener_groups(tmp_path):
    _tiny_export(str(tmp_path), ['dev', 'dev', 'pref'])
    with pytest.raises(PO.NonProLabel):
        J._load(str(tmp_path))
    _tiny_export(str(tmp_path), ['dev', 'fresh'])
    z, off = J._load(str(tmp_path))
    with pytest.raises(PO.NonProLabel):   # held-out sets may be featurized for eval but never fitted
        J._fit(z, off, [0, 1], seed=1)


def test_joint_train_uses_dev_groups_only(tmp_path, monkeypatch):
    _tiny_export(str(tmp_path), ['dev', 'fresh', 'protrans', 'dev'])
    seen = {}
    monkeypatch.setattr(J, 'train_ensemble', lambda gids, src, **k: seen.setdefault('g', gids) and [])
    J.train(str(tmp_path))
    assert seen['g'] == [0, 3]


def test_loop_guard_rejects_listener_rows(tmp_path):
    g = LG.LoopGuard('t', root=str(tmp_path), summarize=lambda rows: {'test_mean': 1.0},
                     files=[], fixtures=[], dirs=[], log_path=str(tmp_path / 'log.jsonl'), rules_path=str(tmp_path / 'r.json'))
    with pytest.raises(PO.NonProLabel):
        g.start([dict(id='x', split='train', rating_ours=4)], base_rules={})


def test_live_joint_pack_is_pro_only():
    """The default pack's provenance must say pros only (v24lb carried 6 listener groups until 2026-12-05)."""
    meta = json.load(open(os.path.join(J.pack_dir(env={}), 'pack.json')))
    assert meta.get('pro_only') is True, meta.get('note')


TRAIN_PATHS = ['protrans/replica/joint_picker.py', 'protrans/replica/ridegate_live.py', 'protrans/run_admitted_tune.py',
               'protrans/nightly_hill_climb.py', 'protrans/daily_round.py', 'protrans/score.py', 'protrans/score_v2.py',
               'protrans/promotion_judge.py', 'protrans/replica/picker_1119.py', 'protrans/replica/picker_1119b.py',
               'protrans/replica/band_eq/fit.py', 'protrans/replica/band_eq/fit_len.py', 'src2/band_eq.py',
               'src2/data_limits.py', 'src2/plan_search.py', 'src2/mix_simple.py', 'protrans/run_phase_tune.py']


def test_training_paths_never_open_listener_files():
    pat = re.compile(r"(ratings\.jsonl|listener_prefs|pair_prefs\.json|blend_ratings|protrans/log\.jsonl|daily/log\.jsonl)")
    hits = []
    for rel in TRAIN_PATHS:
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            continue
        for i, line in enumerate(open(p), 1):
            code = line.split('#', 1)[0]
            if pat.search(code):
                hits.append(f'{rel}:{i}: {line.strip()[:100]}')
    assert not hits, hits
