"""Plan step flag 'inject' (src2/joint_plan.py): a model-chosen out_win is offered to mix_simple as a candidate when legal, including
short (8-bar) windows, and the phrase-snapped bass swap places its handoff on purpose at POS*X for X < 12 instead of raising."""
import json, os, subprocess, sys, tempfile
import pytest
SRC2 = '/workspace/mixes/src2'
STEPS = [dict(id='PVa_LRlOqBE', tech='first', kw=dict(pre=16, build=True), anchor=False, out_win=['n', 168, None, 48, 8], inject=True),
         dict(id='GSzweUBnRYM', tech='blend', kw=dict(pre=16, build=True), anchor=False, out_win=['n', 176, None, 48, 8], inject=True),
         dict(id='3BOWFQBhzhU', tech='blend', kw=dict(pre=16, build=True), anchor=False)]


@pytest.mark.skipif(not all(os.path.exists(f'{SRC2}/st/{s["id"]}.wav') for s in STEPS), reason='source tracks not on this machine')
def test_injected_short_windows_render_as_planned():
    env = dict(os.environ, STRUCT='1', FADE='tail', LOOP32='0', SWAP_PHRASE='1', HIGH_SWAP='1', BASS_SWAP_BARS='3', HIGH_OFS='8', LX='0')
    with tempfile.TemporaryDirectory() as d:
        p = f'{d}/plan.json'; json.dump(STEPS, open(p, 'w'))
        r = subprocess.run([sys.executable, 'mix_simple.py', '--plan', p, '--out', '_t_inject', '--dry'], cwd=SRC2, env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-800:]
    M = json.load(open(f'{SRC2}/_t_inject_dry_meta.json')); os.remove(f'{SRC2}/_t_inject_dry_meta.json')
    for t, w in zip(M['trans'][:2], (STEPS[0]['out_win'], STEPS[1]['out_win'])):
        assert t['end_bar'] - t['start_bar'] == w[4] == 8, t          # the planned 8-bar window, not an engine 16/32
        assert t['swap_bar'] - t['start_bar'] == pytest.approx(0.35 * 8, abs=1.0) and t['swap_phrase'] is False   # POS*X placement
