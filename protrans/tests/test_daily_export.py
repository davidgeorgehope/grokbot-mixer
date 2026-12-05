"""Daily blind-clip export: render span must cover the listen window; never pad or ship silence.

Regression for the 2026-12-05 clip B fault: the joint engine picked an 8-bar window,
blend_bench cropped PRE=8 + 8-bar blend + POST=8 (33.1 s), and cut() padded the last
7.9 s of the 40 s clip (which starts 10 s before the blend) with digital silence.
"""
import os, sys, tempfile
import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), 'src2'))

import daily_export as DE
import blend_bench as BB

_BB_ENV = ('BB_PRE', 'BB_POST', 'BB_MIN_BEFORE_BLEND_S', 'BB_MIN_AFTER_BLEND_S')


@pytest.fixture(autouse=True)
def _restore_bb_span_env():
    snap = {k: os.environ.get(k) for k in _BB_ENV}
    yield
    for k, v in snap.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v




BAR_174 = 240 / 174  # 1.379310... s, the Dec 5 pair's bar length
# Dec 5 joint (8-bar) and default (16-bar) windows
JOINT_T = dict(start_bar=96, end_bar=104)
DEFAULT_T = dict(start_bar=176, end_bar=192)


def _tone(n, sr=44100, hz=220.0, amp=0.2):
    t = np.arange(n) / sr
    y = (amp * np.sin(2 * np.pi * hz * t)).astype(np.float32)
    return np.stack([y, y], axis=1)


def test_cut_refuses_to_pad_short_source():
    sr = 44100
    # Same geometry as 2026-12-05 joint: 33.1 s render, blend at 8 bars (~11.03 s)
    y = _tone(int(round(33.103447 * sr)), sr)
    t0 = 8 * BAR_174
    with pytest.raises(RuntimeError, match='Refusing to pad with silence'):
        DE.cut(y, sr, t0)


def test_cut_ok_when_source_covers_window():
    sr = 44100
    t0 = 8 * BAR_174
    # 8 pre + 16 blend + 8 post = 32 bars ≈ 44.14 s, the Dec 5 default render
    y = _tone(int(round(32 * BAR_174 * sr)), sr)
    sl, tick = DE.cut(y, sr, t0)
    assert len(sl) == int(round(DE.DUR * sr))
    assert tick == pytest.approx(10.0, abs=0.02)


def test_cut_raises_on_actual_joint_render():
    path = '/tmp/protrans_bench/dx1205j_master.wav'
    if not os.path.exists(path):
        pytest.skip('dx1205j_master.wav not on this box')
    import soundfile as sf
    y, sr = sf.read(path)
    assert len(y) / sr == pytest.approx(33.103, abs=0.02)
    with pytest.raises(RuntimeError, match='Refusing to pad with silence'):
        DE.cut(y, sr, 8 * BAR_174)


def test_check_shippable_flags_trailing_silence():
    sr = 44100
    y = _tone(int(40 * sr), sr)
    y[int(32.07 * sr):] = 0
    with pytest.raises(RuntimeError, match='digital silence over 0.5s'):
        DE.check_shippable(y, sr, label='B')


def test_check_shippable_flags_internal_silence():
    sr = 44100
    y = _tone(int(40 * sr), sr)
    y[int(12.0 * sr):int(12.0 * sr + 0.6 * sr)] = 0
    with pytest.raises(RuntimeError, match=r'digital silence over 0.5s at 12\.00-12\.60s'):
        DE.check_shippable(y, sr, label='internal')


def test_check_shippable_allows_short_gap():
    sr = 44100
    y = _tone(int(40 * sr), sr)
    y[int(12.0 * sr):int(12.0 * sr + 0.4 * sr)] = 0
    DE.check_shippable(y, sr, source_n=len(y), label='short-gap')


def test_check_shippable_flags_shorter_than_source():
    sr = 44100
    y = _tone(int(40 * sr), sr)
    with pytest.raises(RuntimeError, match='shorter than its source slice'):
        DE.check_shippable(y[: int(30 * sr)], sr, source_n=len(y), label='short')


def test_check_shippable_accepts_full_audio():
    sr = 44100
    y = _tone(int(40 * sr), sr)
    DE.check_shippable(y, sr, source_n=len(y), label='ok')


def test_pre_ship_rejects_dec5_clip_b_accepts_a_and_c():
    base = '/workspace/mixes/deliver/protrans'
    b = os.path.join(base, 'daily_2026-12-05_B.mp3')
    if not os.path.exists(b):
        pytest.skip('Dec 5 daily clips not on this box')
    with pytest.raises(RuntimeError, match='digital silence over 0.5s'):
        DE.check_shippable_file(b, label='B')
    for L in 'A', 'C':
        DE.check_shippable_file(os.path.join(base, f'daily_2026-12-05_{L}.mp3'), label=L)


def test_check_shippable_file_on_wav():
    sr = 44100
    y = _tone(int(8 * sr), sr)
    y[int(6 * sr):] = 0
    fd, path = tempfile.mkstemp(suffix='.wav')
    os.close(fd)
    try:
        import soundfile as sf
        sf.write(path, y, sr)
        with pytest.raises(RuntimeError, match='digital silence over 0.5s'):
            DE.check_shippable_file(path, label='wav')
    finally:
        os.remove(path)


def test_snippet_post_grows_for_short_joint_window():
    """8-bar blend + POST=8 is 22 s after the start; a 40 s / 10 s-pre-roll clip needs 30 s + margin."""
    pre, post = BB.snippet_pre_post(JOINT_T, BAR_174)
    assert (pre, post) == (8, 8)
    after = (JOINT_T['end_bar'] - JOINT_T['start_bar'] + post) * BAR_174
    assert after < 30  # the Dec 5 shortfall

    DE.require_clip_span()
    pre2, post2 = BB.snippet_pre_post(
        JOINT_T, BAR_174,
        min_before_s=float(os.environ['BB_MIN_BEFORE_BLEND_S']),
        min_after_s=float(os.environ['BB_MIN_AFTER_BLEND_S']),
    )
    assert pre2 == 8
    after2 = (JOINT_T['end_bar'] - JOINT_T['start_bar'] + post2) * BAR_174
    need = DE.DUR - DE.PRE + DE.CLIP_MARGIN_S
    assert after2 >= need
    # clip starts 10 s before the 8-bar pre-roll blend and must fit in the crop
    clip_end = (pre2 * BAR_174) - DE.PRE + DE.DUR
    span = (pre2 + (JOINT_T['end_bar'] - JOINT_T['start_bar']) + post2) * BAR_174
    assert span + 1e-9 >= clip_end


def test_snippet_post_unchanged_for_16bar_default():
    DE.require_clip_span()
    pre, post = BB.snippet_pre_post(
        DEFAULT_T, BAR_174,
        min_before_s=float(os.environ['BB_MIN_BEFORE_BLEND_S']),
        min_after_s=float(os.environ['BB_MIN_AFTER_BLEND_S']),
    )
    assert (pre, post) == (8, 8)  # 16+8 bars after start already covers 31 s


def test_snippet_default_unchanged_without_env():
    pre, post = BB.snippet_pre_post(JOINT_T, BAR_174)
    assert (pre, post) == (8, 8)
