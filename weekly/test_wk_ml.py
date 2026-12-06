"""DJ-49 ML-run hooks in wk.py: ml_env reads the PORT file, use_ml needs a done ml stage with a plan and no fallback, run.json skip/drive env."""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wk

N = 9099


def _run(tmp, port=None, **kw):
    D = wk.ddir(N); shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
    pp = os.path.join(tmp, 'PORT.json')
    if port: json.dump(port, open(pp, 'w'))
    elif os.path.exists(pp): os.remove(pp)
    json.dump(dict(n=N, deadline='2026-12-07 07:30', start='2026-12-05 21:00', ml=dict(port=pp, port_wait_until='2026-12-07 03:00', chain_until='2026-12-07 04:45'), **kw),
              open(f'{D}/run.json', 'w'))
    return wk.Run(N)


def test_ml_env_and_use_ml(tmp_path):
    try:
        r = _run(str(tmp_path), port=dict(joint_pack='/x/joint', band_eq_pack='/x/beq'))
        assert wk.ml_env(r) == {'JOINT_PACK': '/x/joint', 'WK_BAND_EQ_PACK': '/x/beq'}
        assert not wk.use_ml(r)
        plan = os.path.join(r.D, 'plan_ml.json'); json.dump([], open(plan, 'w'))
        S = r.status(); S['notes']['ml'] = dict(plan=plan); wk.dump(f'{r.D}/STATUS.json', S); r.set_stage('ml', 'done')
        assert wk.use_ml(r)
        S = r.status(); S['notes']['ml']['fallback'] = 'x'; wk.dump(f'{r.D}/STATUS.json', S)
        assert not wk.use_ml(r)   # a fallback is never rendered as ML
        r2 = _run(str(tmp_path))
        assert wk.ml_env(r2) == {}  # no port: live packs (reported LOUD by st_ml)
    finally:
        shutil.rmtree(wk.ddir(N), ignore_errors=True)


def test_ml_stage_in_order():
    assert wk.STAGES.index('ladder') < wk.STAGES.index('ml') < wk.STAGES.index('render')


def test_run_env_refuses_pack_v5():
    import subprocess
    p = subprocess.run(['bash', os.path.join(wk.WK, 'run_env.sh'), 'true'], env={**os.environ, 'WK_BAND_EQ_PACK': '/a/pack_v5_adaptive'}, capture_output=True, text=True)
    assert p.returncode != 0 and 'pack_v5' in p.stdout
    p = subprocess.run(['bash', os.path.join(wk.WK, 'run_env.sh'), 'bash', '-c', 'echo $BAND_EQ_PACK'], env={**os.environ, 'WK_BAND_EQ_PACK': '/a/hc2'}, capture_output=True, text=True)
    assert p.stdout.strip() == '/a/hc2'


def test_stall_clock_is_monotonic_not_wall(tmp_path):
    """a wall-clock step (mtime far in the past) must not look like a stalled job; only monotonic non-growth does"""
    log = tmp_path / 'j.log'; log.write_text('x'); old = wk.time.time() - 7200; os.utime(log, (old, old))
    j = {}; age, run_s = wk.mono_age(j, str(log))
    assert age < 5 and run_s < 5          # mtime says 2 h, monotonic says now
    j['seen_mono'] -= 1800; age, _ = wk.mono_age(j, str(log)); assert 1700 < age < 1900   # no growth for 30 monotonic minutes = stalled
    log.write_text('xy'); age, _ = wk.mono_age(j, str(log)); assert age < 5               # growth resets it
