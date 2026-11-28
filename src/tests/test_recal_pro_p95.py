"""Staged pro-p95 recalibration: the staging is consistent with the pro data, applies cleanly to COPIES, reverts, refuses without the Mix 11 confirmation,
keeps the known real fault (Mix 11 plan A N1 -7.3 dB at 42:17) caught, and the tempo-fit grid still catches a real phase slip but not a 176 BPM mix."""
import os, sys, json, shutil, importlib.util, numpy as np, pytest
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); ROOT = os.path.dirname(SRC)
sys.path.insert(0, SRC); sys.path.insert(0, os.path.join(SRC, 'patches')); sys.path.insert(0, os.path.join(SRC, 'tests'))
import apply_recal as R, tempo_fit as TF

def test_staged_values_are_the_pro_p95():
    st = R.build(); A = json.load(open(os.path.join(ROOT, 'he', 'summary_mc.json')))['pro']['window_metric']
    assert st['thresholds']['E1_db']['proposed'] == A['E1']['p95'] and st['thresholds']['E4_bars']['proposed'] == A['E4']['p95']
    assert st['held']['N1_db']['current'] == 3.83

def test_known_mix11_n1_fault_still_caught():
    n = json.load(open(os.path.join(ROOT, 'he', 'results_n1.json')))['set_40aa']
    step = [r['step_at'] for r in n if abs(r['t'] - 2537.93) < 1][0]; limit = R.build()['held']['N1_db']['current']
    assert abs(step) > limit            # -7.3 dB at 42:17 is caught at the held 3.83 and would NOT be at the unaligned listed-time p95 (8.2)
    assert abs(step) < json.load(open(os.path.join(ROOT, 'he', 'summary_mc.json')))['pro']['n1_exact']['step_at']['p95']

def test_apply_revert_on_copies(tmp_path, monkeypatch):
    gr, bq = tmp_path / 'guardrails.py', tmp_path / 'test_release_mix.py'
    src_gr = R.GR + '.pre_recal' if os.path.exists(R.GR + '.pre_recal') else R.GR
    src_bq = R.BQ + '.pre_recal' if os.path.exists(R.BQ + '.pre_recal') else R.BQ
    shutil.copy(src_gr, gr); shutil.copy(src_bq, bq)
    monkeypatch.setattr(R, 'GR', str(gr)); monkeypatch.setattr(R, 'BQ', str(bq)); R.build()
    with pytest.raises(SystemExit): R.apply(False)
    before = gr.read_text(); R.apply(True); after = gr.read_text()
    assert 'E1_db=7.65' in after and 'E4_bars=11.82' in after and "GRID_TEMPO_FIT" in after and "GRID_TEMPO_FIT" in bq.read_text()
    compile(after, 'g', 'exec'); compile(bq.read_text(), 'b', 'exec')
    R.revert(); assert gr.read_text() == before

def test_tempo_fit_grid_catches_slip_not_tempo():
    fr = 344.5; n = int(360 * fr); on = np.zeros(n); per = 60 / 176.0 / 4 * fr; k = 0
    while k * per < n - 5:
        on[int(round(k * per + (0 if k * per < 180 * fr else 0.045 * fr)))] = 1.0; k += 1     # 45 ms slip at 180 s
    def bp(seg, fr, per, nb):                                  # same contract as deckpair.beat_phase: phase of the onset grid, ms
        pp = per * 1000; idx = np.nonzero(seg > 0)[0]
        if len(idx) < 8: return None
        z = np.exp(1j * 2 * np.pi * (idx / fr * 1000) / pp).mean(); return float(np.angle(z) / (2 * np.pi) * pp)
    W = TF.grid_windows(on, fr, bp); j = [w['jump_ms'] for w in W if w['jump_ms'] is not None]
    assert max(j) > 25 and sum(1 for x in j if x > 8) <= 3     # the slip fires; a 176 BPM grid does not fail everywhere (rigid 174 would fail ~every window)
