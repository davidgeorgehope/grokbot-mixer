"""BASS_ENTRY_SHIFT (research 2026-12-02, off by default): switch-point / incoming-bass-entry cue shift at pick time.
protrans/replica/bass_entry_shift.py. No defaults, rules.json or thresholds are touched."""
import os, sys, json
import pytest
ROOT = '/workspace/mixes'
sys.path[:0] = [f'{ROOT}/protrans/replica', f'{ROOT}/protrans', f'{ROOT}/src2']
import bass_entry_shift as S


def test_off_by_default(monkeypatch):
    monkeypatch.delenv('BASS_ENTRY_SHIFT', raising=False)
    assert not S.flag_on({}) and not S.flag_on(None)
    assert S.flag_on({'BASS_ENTRY_SHIFT': '1'})
    assert not S.flag_on({'BASS_ENTRY_SHIFT': '1', 'BASS_ENTRY_SHIFT_OFF': '1'})
    rules = json.load(open(f'{ROOT}/protrans/rules.json'))
    assert 'BASS_ENTRY_SHIFT' not in rules


def test_bins():
    assert S.bin_of('already', 0.0, 16) == 'already'
    assert S.bin_of('never', None, 16) == 'never'
    assert S.bin_of('first', 1, 16) == 'f0' and S.bin_of('first', 5, 16) == 'f1'
    assert S.bin_of('first', 9, 16) == 'f2' and S.bin_of('first', 13, 16) == 'f3'
    assert S.bin_of('first', 14, 16) == 'late' and S.bin_of('first', 22, 16) == 'late'
    assert S.bin_of('first', 27, 32) == 'f3' and S.bin_of('first', 28, 32) == 'late' and S.bin_of('first', 30, 32) == 'late'


def test_prior_present_and_normalised():
    p = S.prior()
    assert set(p['share']) == set(S.BINS) and abs(sum(p['share'].values()) - 1) < 1e-6 and p['n'] >= 100


def test_wrapper_passes_through_when_off(monkeypatch):
    import ridegate_live as R
    monkeypatch.delenv('BASS_ENTRY_SHIFT', raising=False)
    calls = []
    def fake(pack, sa, sb, default_win, cs, a_yt=None, b_yt=None, pid='live', env=None, **kw):
        calls.append(1); return None, {'is_default': True}, False
    monkeypatch.setattr(R, 'maybe_apply', fake)
    monkeypatch.setattr(S, '_ORIG', None)
    S.install(); S.install()   # idempotent
    out = R.maybe_apply(None, {}, {}, ['n', 128, None, 32, 16], [], a_yt='x', b_yt='y', env={})
    assert out == (None, {'is_default': True}, False) and calls == [1]


@pytest.mark.skipif(not all(os.path.exists(f'{ROOT}/src2/st/{t}.json') for t in ('MoYkYkoeb84', '5196v8VY1LI')),
                    reason='Mix 11 Daydreaming/Haven grids not on this box')
def test_haven_late_window_moves_to_pro_class(monkeypatch):
    """#53: Haven cue 32 lands first bass at rel 14 of 16 ('late'); the shift keeps exit + length and moves the cue."""
    import sections as SEC, ride_preview as RP
    monkeypatch.setattr(RP, 'lock_preview_on', lambda: False); monkeypatch.setattr(RP, 'pump_preview_on', lambda: False)
    cwd = os.getcwd(); os.chdir(f'{ROOT}/src2')
    try:
        k, at = S.entry('5196v8VY1LI', ['n', 128, None, 32, 16])
        assert (k, at) == ('first', 14.0)
        w, info = S.shift(SEC.get('MoYkYkoeb84'), SEC.get('5196v8VY1LI'), ['n', 128, None, 32, 16], 'MoYkYkoeb84', '5196v8VY1LI')
    finally:
        os.chdir(cwd)
    assert info['applied'] and w[1] == 128 and w[4] == 16 and w[3] != 32 and info['new_bin'] != 'late'
