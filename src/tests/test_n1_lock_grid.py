"""N1 RCA (Mix 9014, yt-dj-crate N1 issue): BLEND_LOCK took an xcorr "lag" of +52/+67/+71 ms between decks that already sat on the
mix grid (their drum patterns differ), pushed the incoming deck off the grid and chained the next decks to it: guardrails N1
"enters -11..-35 ms off the grid" on four entries. The lock now stays off when both decks' own beat phases agree; real locks
(pro blends: +123 / -67 ms) are untouched. Also: per-bar source nudges (n1_grid_align) are measured on top of the NUDGE table."""
import json, os, sys
import numpy as np
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
SRC2 = os.path.join(HERE, '..', '..', 'src2')
sys.path.insert(0, SRC2); sys.path.insert(0, HERE)
import finephase as F
import n1_grid_align as NG
from test_halfbeat import drums, SR, BAR, BEAT


def _stereo(y, n):
    y = np.pad(y, (0, max(0, n - len(y))))[:n]
    return np.stack([y, y], 1)


def _decks(late_ms):
    """A: two-step pattern on the grid; B: plain pattern, `late_ms` after the grid. 40 bars each."""
    n = int(40 * BAR * SR)
    return _stereo(drums(nbars=40, t0=0.0, two_step=True, seed=1), n), _stereo(drums(nbars=40, t0=late_ms / 1000, two_step=False, seed=2), n)


BARS = list(range(0, 36))
BS = BAR * SR


def test_true_offset_is_zero_for_grid_locked_decks_with_different_patterns():
    yA, yB = _decks(0)
    off, agree, n = F.true_offset_ms(yA, yB, BARS[:20], BARS[10:], BS, BEAT)
    assert abs(off) < 5 and agree >= F.ALIGNED_AGREE and n >= 10, (off, agree, n)


def test_true_offset_sees_a_real_52ms_lag():
    yA, yB = _decks(52)
    off, agree, n = F.true_offset_ms(yA, yB, BARS[:20], BARS[10:], BS, BEAT)
    assert abs(off + 52) < 6 and agree >= 0.9, (off, agree)


def _lock(monkeypatch, late_ms, lag=52.2):
    """lock_decks on synthetic decks; the xcorr lag is forced to the spurious +52.2 ms seen on Mix 9014"""
    import blend_diag as D
    yA, yB = _decks(late_ms)
    monkeypatch.setenv('BLEND_LOCK', '1')
    monkeypatch.setattr(D, 'crop_decks', lambda M, i, pre=8, post=8: (100, yA, yB))
    monkeypatch.setattr(F, 'loud_lag_ms', lambda *a, **k: (lag, [lag] * 4))
    decks = [dict(id='A'), dict(id='B')]
    trans = [dict(start_bar=100 + 12, end_bar=100 + 28)]
    F.lock_decks(decks, trans)
    return decks, trans[0]['blend_lock']


def test_lock_is_vetoed_when_the_decks_already_share_the_grid(monkeypatch):
    decks, rep = _lock(monkeypatch, late_ms=0)
    assert 'blend_lock_ms' not in decks[1] and rep['applied'] is False and 'beat-aligned' in rep['why'], rep


def test_lock_still_applies_when_the_incoming_deck_is_really_late(monkeypatch):
    decks, rep = _lock(monkeypatch, late_ms=52)
    assert rep['applied'] is True and decks[1]['blend_lock_ms'] == 52.2, rep


def test_already_beat_aligned_needs_a_measurement():
    assert not F.already_beat_aligned(dict(true_offset_ms=None, true_agree=None))
    assert not F.already_beat_aligned(dict(true_offset_ms=3.0, true_agree=0.3))
    assert not F.already_beat_aligned(dict(true_offset_ms=64.0, true_agree=1.0))   # joe_syntax_hospital__12: real -64 ms
    assert not F.already_beat_aligned(dict(true_offset_ms=118.0, true_agree=1.0))  # joe_syntax_hospital__11: real +118 ms
    assert F.already_beat_aligned(dict(true_offset_ms=3.0, true_agree=0.9))


def test_mix9014_k6dm_to_moyk_is_not_locked_and_enters_on_the_grid(monkeypatch):
    """real audio: the blend that started the chain (lock +52.2 -> N1 -35 ms at 38:16)"""
    fx = json.load(open(os.path.join(HERE, 'fixtures', 'n1_lock_k6dm_moyk.json')))
    ids = [d['id'] for d in fx['decks']]
    if not all(os.path.exists(os.path.join(SRC2, 'st', f'{i}.wav')) for i in ids):
        pytest.skip('Mix 9014 sources not on this box')
    import blend_diag as D, engine as E
    sys.path.insert(0, os.path.join(HERE))
    import deckpair as P
    monkeypatch.setenv('BLEND_LOCK', '1')
    monkeypatch.setattr(E, 'NUDGE', json.load(open(os.path.join(SRC2, 'nudge08_r9c.json'))))   # the weekly engine's nudge table
    cwd = os.getcwd(); os.chdir(SRC2)
    try:
        decks, trans = fx['decks'], fx['trans']
        F.lock_decks(decks, trans)
        rep = trans[0]['blend_lock']
        assert rep['lag_ms'] is not None and abs(rep['lag_ms']) > F.LOCK_MIN_MS, rep      # the xcorr still reports the spurious lag
        assert 'blend_lock_ms' not in decks[1] and rep['applied'] is False, rep
        s0, yA, yB = D.crop_decks(dict(decks=decks, trans=trans), 0)
        S16 = BEAT / 4; t = trans[0]; ph = []
        for k in range(int(t['start_bar']) - s0, int(t['start_bar']) - s0 + 6):
            seg = yB[int(k * E.BS):int((k + 2) * E.BS)].mean(1)
            if 20 * np.log10(np.sqrt(np.mean(seg[:int(E.BS)] ** 2)) + 1e-9) > -45:
                p = P.beat_phase(P.snare_env(seg), per=S16, nb=2)
                if p is not None: ph.append(p)
        assert ph and all(abs(p) <= 10 for p in ph), ph     # guardrails N1_ms = 10
    finally:
        os.chdir(cwd)


def test_n1_nudges_are_measured_on_top_of_the_nudge_table(tmp_path):
    """a bar the NUDGE table already corrects must not be corrected again by st/<id>.nudge.json"""
    import soundfile as sf
    from test_halfbeat import grid
    early = 0.019; d0 = 0.5
    y_in = drums(nbars=16, t0=d0 - early, two_step=True, seed=1); y_drop = drums(nbars=16, t0=d0 + 16 * BAR, two_step=True, seed=2)
    n = max(len(y_in), len(y_drop)); y = np.zeros(n, np.float32); y[:len(y_in)] += y_in; y[:len(y_drop)] += y_drop
    st = tmp_path / 'st'; st.mkdir(); g = grid(d0, 32)
    sf.write(st / 'syn.wav', np.stack([y, y], 1), SR, subtype='FLOAT'); json.dump(g, open(st / 'syn.json', 'w'))
    bare = NG.nudges_for('syn', g=g, src=str(tmp_path))
    assert bare and abs(float(np.median(list(bare.values()))) - 19) < 8, bare
    table = {k: 19.1 for k in range(0, 16)}            # the table already moved the intro onto the grid
    resid = NG.nudges_for('syn', g=g, src=str(tmp_path), base=table)
    assert all(abs(v) < 8 for v in resid.values()), resid
    got = NG.ensure_all(['syn'], src=str(tmp_path))
    assert (st / 'syn.nudge.json').exists() and got, got
    assert NG.ensure_all(['syn'], src=str(tmp_path)) == got  # second call keeps the file


def test_ensure_all_writes_an_empty_file_for_a_track_that_needs_none(tmp_path):
    import soundfile as sf
    from test_halfbeat import grid
    y = drums(nbars=32, t0=0.5, two_step=True, seed=3)
    st = tmp_path / 'st'; st.mkdir()
    sf.write(st / 'ok.wav', np.stack([y, y], 1), SR, subtype='FLOAT'); json.dump(grid(0.5, 32), open(st / 'ok.json', 'w'))
    assert NG.ensure_all(['ok'], src=str(tmp_path)) == {}
    assert json.load(open(st / 'ok.nudge.json')) == {}


def test_jun_intro_entry_is_nudged_onto_the_grid():
    """real audio: JUnsLBoOp_Q entered -11 ms off the grid at 24:17 (Mix 9014); the per-bar nudge brings its first bars inside N1's 10 ms"""
    if not os.path.exists(os.path.join(SRC2, 'st', 'JUnsLBoOp_Q.wav')):
        pytest.skip('JUnsLBoOp_Q not on this box')
    cwd = os.getcwd(); os.chdir(SRC2)
    try:
        n = NG.nudges_for('JUnsLBoOp_Q')
        assert n and all(0 in n and 1 in n and 8 < n[k] < 14 for k in (0, 1)), n
        after = NG.bar_rows_nudged('JUnsLBoOp_Q', n, bars=[0, 1, 2, 3])
        xs = [r['p16'] for r in after if r['p16'] is not None]
        assert xs and all(abs(x) < 10 for x in xs), after
    finally:
        os.chdir(cwd)
