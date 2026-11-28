"""repair.audio_dry (Mix 11, 2026-11-28): a candidate plan that passes the metadata dry but fails a blend's clip audio gate must not count as passing."""
import os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'src2'))
import repair as R


def _install(monkeypatch, dry_res, gate):
    ps = types.ModuleType('plan_search'); ps.dry = lambda P, tag: dict(dry_res)
    bg = types.ModuleType('blend_gate'); bg.gate_dry_plan = lambda P, g, jobs=3, tag='': gate
    monkeypatch.setitem(sys.modules, 'plan_search', ps); monkeypatch.setitem(sys.modules, 'blend_gate', bg)
    monkeypatch.setenv('BLEND_AUDIO_GATE', '1')


def test_audio_failure_turns_a_passing_dry_into_a_failing_candidate_naming_the_pair(monkeypatch):
    _install(monkeypatch, dict(all_ok=True, len_min=61, tests={}),
             (False, {0: dict(ok=True, a='A', b='B'), 1: dict(ok=False, a='B', b='C', blend_fails=[dict(check='test_no_bass_gap_in_overlaps')])}))
    res = R.audio_dry([], 't')
    assert not R.passes(res) and ('B', 'C', 'bassgap') in R.dry_culprits(res)


def test_clean_audio_keeps_the_dry_verdict(monkeypatch):
    _install(monkeypatch, dict(all_ok=True, len_min=61, tests={}), (True, {}))
    assert R.passes(R.audio_dry([], 't'))


def test_audio_gate_is_skipped_when_the_flag_is_off(monkeypatch):
    _install(monkeypatch, dict(all_ok=True, len_min=61, tests={}), (False, {}))
    monkeypatch.setenv('BLEND_AUDIO_GATE', '0')
    assert R.passes(R.audio_dry([], 't'))
