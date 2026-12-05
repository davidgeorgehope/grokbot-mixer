"""Phase regression: a short end-of-overlap drift must not hide in an average.

Synthetic onset envelopes replace the deleted copyrighted r12 render. These
exercise the actual wide-search and per-bar scoring, not mocked score rows.
"""
import numpy as np
import pytest
import checks as C

@pytest.mark.parametrize('drift_ms', [0, 24, -24])
def test_tail_phase_drift_is_detected(monkeypatch, drift_ms):
    fr = 22050 / 64
    n = int(20*C.BAR*fr)
    rng = np.random.default_rng(19)
    source = np.zeros(n)
    for i in range(100, n-100, 29):
        source[i:i+3] = rng.uniform(.2, 1)
    shifted = np.interp(np.arange(n)+drift_ms*fr/1000, np.arange(n), source)
    mix = source.copy()
    boundary = int(7*C.BAR*fr)
    mix[boundary:] = shifted[boundary:]
    monkeypatch.setattr(C, 'onset', lambda: (mix, fr))
    monkeypatch.setattr(C, 'src_onset', lambda b: (source, 0))
    monkeypatch.setattr(C, 'nudge_ms', lambda b,k: 0)
    def deck(name):
        return dict(id=name, start_bar=0, end_bar=12,
                    full_map=[[i,'mix'] for i in range(12)], auto={'gain':[[0,1]]})
    rows = C.bar_alignment_report(deck_pair=(deck('A'), deck('B')))
    assert rows
    failures = C.alignment_failures(rows)
    if drift_ms:
        assert any(r['tail'] and r['kind']=='mix' and abs(r['lag_0'])>C.TOL_DRIFT_MS
                   for r in failures), failures
    else:
        assert not failures, failures


def _row(bar, lag, corr, deck='D'):
    return dict(bar=bar, deck=deck, lag=lag, corr=corr, lag_0=lag, corr_0=corr, beat_off=0.0, kind='mix', overlap_start=0, overlap_end=32,
                tail=False, window_bars=2)


def test_single_noisy_row_is_not_a_phase_error(monkeypatch):
    """Mix 9014 blends 13 and 19: one row at +11 ms / corr 0.62 (or -11 / 0.75) between rows inside 10 ms. Each row is a 2-bar window,
    so a real error shows in two adjacent rows; a lone row is the measure's noise."""
    monkeypatch.delenv('ALIGN_CONFIRM_NEIGHBOR_OFF', raising=False)
    rows = [_row(b, -5, 0.97) for b in range(10, 20)]
    rows[4] = _row(14, -11, 0.75)
    assert C.alignment_failures(rows) == []


def test_two_adjacent_failing_rows_still_fail(monkeypatch):
    """r12 Parallel tail: bars 1115 (-24 ms, corr .62) and 1116 (-14 ms, corr .73)"""
    monkeypatch.delenv('ALIGN_CONFIRM_NEIGHBOR_OFF', raising=False)
    rows = [_row(b, -3, 0.95) for b in range(10, 20)]
    rows[4] = dict(_row(14, -24, 0.62), tail=True); rows[5] = dict(_row(15, -14, 0.73), tail=True)   # last bars of the overlap: tail floor 0.55
    assert [r['bar'] for r in C.alignment_failures(rows)] == [14, 15]


def test_low_corr_scatter_does_not_confirm_a_neighbour(monkeypatch):
    monkeypatch.delenv('ALIGN_CONFIRM_NEIGHBOR_OFF', raising=False)
    rows = [_row(b, -3, 0.95) for b in range(10, 20)]
    rows[4] = _row(14, 11, 0.62); rows[5] = _row(15, -40, 0.2)       # neighbour is below every audible floor: scatter
    assert C.alignment_failures(rows) == []


def test_rollback_flag_restores_every_single_row_fail(monkeypatch):
    monkeypatch.setenv('ALIGN_CONFIRM_NEIGHBOR_OFF', '1')
    rows = [_row(b, -5, 0.97) for b in range(10, 20)]
    rows[4] = _row(14, -11, 0.75)
    assert [r['bar'] for r in C.alignment_failures(rows)] == [14]
