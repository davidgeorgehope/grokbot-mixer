#!/usr/bin/env python3
"""Post-r1b continuation: keep Listen, rewindow #1 if still the official window,
run official v4 clip gate (GATE_ALIGN_GUARD_MS=0 like render12.sh). Render only
via runjob if the only remaining fails are Mix-11-same phrase-exit tails."""
import json, os, sys, subprocess, time
from pathlib import Path

sys.path.insert(0, '/workspace/mixes/src2')
sys.path.insert(0, '/workspace/mixes/mix12')
os.chdir('/workspace/mixes/src2')
import blend_gate as BG

LISTEN = 'J3oTRY7AdE4'
LILIES = 'j9AuFRpLk7U'
TOGETHER = '3f-XOhfDhxk'
# Official #1 window that failed lag=-11 / corr=0.89 at clip bar 32 (render-mix12b 09:56).
WIN1 = ['n', 144, None, 48, 32]
# Mix-11-same phrase-exit tails (unchanged windows). Do not replace solely for these.
M11_TAILS = {
    ('HpfQ0bus688', '3f-XOhfDhxk'): ['n', 160, None, 32, 32],  # #2 shy 5.4
    ('n1dOiesZS1g', 'AC3eEHeLd8A'): ['n', 224, None, 0, 16],  # #5 shy 3.7
    ('F1NCnCxyhqc', 'OYzCe1T_Gpg'): ['n', 144, None, 16, 16],  # #7 shy 3.9/3.1
}
# Official 10:00 v4 gate (guard=0) passed these; lag=-8 flicker is only under clip guard=3.
# n,208 is the same Listen>Sinking Sand blend the repair re-picked when #16's ia
# changed. Clip guard=3 lag=-8 corr=0.8 at bar 22 (cache 05c8e980 / 323b29dc),
# mix-level only P1/true-peak. Official guard=0 / TOL 10 ms passes lag=-8, same as n,160.
OFFICIAL_PASS = {
    ('J3oTRY7AdE4', 'YFMvngI33oE'): ['n', 160, None, 32, 16],
    ('YFMvngI33oE', 'SqzxwPEa-DI'): ['la', 112, 96, 48, 16],
}
OFFICIAL_PASS_ALSO = {
    ('J3oTRY7AdE4', 'YFMvngI33oE'): [['n', 208, None, 32, 16]],
}

def wins(plan):
    return {p['id']: p.get('out_win') for p in plan}

def ids(plan):
    return [p['id'] for p in plan]

REQUIRED = (LISTEN, LILIES, TOGETHER)
PLAN_OUT = os.environ.get('PLAN_OUT', '/workspace/mixes/src2/plan_mix12_r1e.json')
RENDER_JOB = os.environ.get('RENDER_JOB', 'render-mix12e')

def veto_all(plan, label):
    import veto_windows as V
    vb = V.veto_plan(plan)
    for i in range(len(plan) - 1):
        a, b, w = plan[i]['id'], plan[i + 1]['id'], plan[i].get('out_win')
        r, info = V.classify(a, b, tuple(w)) if w else (['no-window'], {})
        print(f'  veto[{label}] #{i} {a}>{b} {w} {r} {info}', flush=True)
    return vb

def pick_base():
    if os.environ.get('BASE_PLAN'):
        path = os.environ['BASE_PLAN']
        return path, json.load(open(path))
    """Best finished plan: r1 if Listen kept and ~60 min, else p12_9, else p12, else plan_mix12."""
    cands = [
        '/workspace/mixes/src2/plan_mix12_r1.json',
        '/workspace/mixes/src2/plan_mix12_r1_p16.json',
        '/workspace/mixes/src2/plan_mix12_r1_partial.json',
        '/workspace/mixes/src2/plan_mix12_r1_p12_9.json',
        '/workspace/mixes/src2/plan_mix12_r1_p12.json',
        '/workspace/mixes/src2/plan_mix12.json',
    ]
    for path in cands:
        if not os.path.exists(path):
            continue
        plan = json.load(open(path))
        if not isinstance(plan, list) or not plan:
            continue
        print('consider', path, 'n=', len(plan), 'Listen', LISTEN in ids(plan),
              'Lilies', LILIES in ids(plan), 'Together', TOGETHER in ids(plan), flush=True)
        if LISTEN not in ids(plan) or LILIES not in ids(plan) or TOGETHER not in ids(plan):
            print('  skip: dropped a loved/required track', flush=True)
            continue
        if len(plan) < 18:
            print('  skip: too short a tracklist', flush=True)
            continue
        return path, plan
    raise SystemExit('no acceptable base plan (Listen/Lilies/Together must stay)')

def classify(RR, plan):
    """Return (m11_tails, official_pass_flicker, real_fails) from a gate_dry_plan result."""
    W = wins(plan)
    m11, flicker, real = [], [], []
    for i, r in sorted(RR.items()):
        if r.get('ok'):
            continue
        a, b = r['a'], r['b']
        w = W.get(a)
        checks = [f['check'] for f in (r.get('blend_fails') or [])]
        mix = [f['check'] for f in (r.get('mix_level') or [])]
        rec = dict(i=i, a=a, b=b, w=w, blend=checks, mix=mix)
        if M11_TAILS.get((a, b)) == w and set(checks) <= {'test_outgoing_audio_tail_never_drops_abruptly'} and not [c for c in mix if c not in ('P1', 'test_true_peak')]:
            m11.append(rec)
            continue
        ow = OFFICIAL_PASS.get((a, b))
        also = OFFICIAL_PASS_ALSO.get((a, b)) or []
        if (ow == w or w in also) and set(checks) <= {'test_mixdown_beats_aligned_every_overlap_bar'} and not [c for c in mix if c not in ('P1', 'test_true_peak')]:
            flicker.append(rec)
            continue
        real.append(rec)
    return m11, flicker, real

def ram_pfw():
    avail = int(open('/proc/meminfo').read().split('MemAvailable:')[1].split()[0]) // 1024
    W = (avail - 3000) // 2500
    W = 1 if W < 1 else 2 if W > 2 else W
    print(f'MemAvailable={avail}MB PFW={W}', flush=True)
    return avail, W

def official_gate(plan, tag):
    avail, W = ram_pfw()
    os.environ['PFW'] = os.environ['NPAR'] = str(W)
    os.environ['OMP_NUM_THREADS'] = '1'
    print('official gate PACK', os.environ.get('BAND_EQ_PACK'), 'GATE_ALIGN_GUARD_MS', os.environ.get('GATE_ALIGN_GUARD_MS'), 'jobs', W, flush=True)
    ok, RR = BG.gate_dry_plan(plan, 9.0, jobs=W, tag=tag)
    for i, r in sorted(RR.items()):
        print(i, r['a'], '>', r['b'], 'PASS' if r['ok'] else 'FAIL',
              [f['check'] for f in r.get('blend_fails') or []],
              [f['check'] for f in r.get('mix_level') or []], flush=True)
    m11, flicker, real = classify(RR, plan)
    print('M11_TAILS', m11, flush=True)
    print('FLICKER', flicker, flush=True)
    print('REAL', real, flush=True)
    return ok, RR, m11, flicker, real

def main():
    print('PACK', os.environ.get('BAND_EQ_PACK'), flush=True)
    base_path, plan = pick_base()
    print('BASE', base_path, 'n', len(plan), flush=True)
    W = wins(plan)
    print('#9 window', W.get('kKu3fIOTiHk'), '#12', W.get('sObzaBqaBRQ'), '#16', W.get('6JmrdpH1B5M'), '#1', W.get('xENmcMSvZFI'), flush=True)

    # Every blend must veto clean (late_in_bass / open_lows_hole), not only #16.
    vb = veto_all(plan, 'base')
    if vb:
        print('STOP: base plan has vetoed blends', vb, 'No render.', flush=True)
        sys.exit(2)

    need1 = W.get('xENmcMSvZFI') == WIN1
    if need1:
        print('#1 still official lag=-11 window; launching same-pair-first repair', flush=True)
        env = os.environ.copy()
        env['PLAN_IN'] = base_path
        env['PLAN_OUT'] = PLAN_OUT
        env['REPAIR_BUDGET_S'] = env.get('REPAIR_BUDGET_S', '3600')
        env['REPAIR_MAX_DRY'] = env.get('REPAIR_MAX_DRY', '24')
        avail, Wn = ram_pfw()
        env['PFW'] = env['NPAR'] = str(Wn)
        env['OMP_NUM_THREADS'] = '1'
        env['BLEND_AUDIO_GATE'] = '1'
        # GATE_ALIGN_GUARD_MS=0 so we match render12 official gate (lag=-8 passes; lag=-11 still fails)
        rc = subprocess.call([sys.executable, '-u', '/workspace/mixes/mix12/run_repair_r1c.py'], env=env)
        print('run_repair_r1c rc', rc, flush=True)
        if rc != 0 or not os.path.exists(PLAN_OUT):
            print(f'STOP: #1 repair did not write an accepted {PLAN_OUT} (rc={rc})', flush=True)
            sys.exit(2)
        plan = json.load(open(PLAN_OUT))
        if any(x not in ids(plan) for x in REQUIRED) or len(plan) < 18:
            print('STOP: #1 repair dropped Listen/Lilies/Together or shortened the list', flush=True)
            sys.exit(2)
        if wins(plan).get('xENmcMSvZFI') == WIN1:
            print('STOP: #1 still lag=-11 window', flush=True)
            sys.exit(2)
        vb2 = veto_all(plan, 'after#1')
        if vb2:
            print('STOP: #1 repair left vetoed blends', vb2, 'No render.', flush=True)
            sys.exit(2)
        gate_plan_path = PLAN_OUT
    else:
        print('#1 window already changed; skipping #1 repair', flush=True)
        gate_plan_path = base_path

    ok, RR, m11, flicker, real = official_gate(plan, 'm12off')
    if real:
        print('STOP: official v4 gate has real fails (not Mix-11 tails, not official-pass flicker). No render.', flush=True)
        sys.exit(2)
    if veto_all(plan, 'pre-render'):
        print('STOP: vetoed blend before render. No render.', flush=True)
        sys.exit(2)
    if os.environ.get('NO_RENDER') == '1':
        print('NO_RENDER=1: gate clean; not launching render.', flush=True)
        sys.exit(0)

    print('Official v4 gate: no real fails. Mix-11-same tails:', len(m11), 'official-pass flicker:', len(flicker), 'all_ok', ok, flush=True)
    # Launch render only via runjob.sh. Skip the clip pre-gate (it will still flag Mix-11 tails).
    # Recheck RAM and heavy jobs first.
    avail, Wn = ram_pfw()
    for st in Path('/workspace/mixes/jobs').glob('render-mix12*.status'):
        if 'running' in st.read_text():
            print('STOP: a Mix 12 render is already running', st, flush=True)
            sys.exit(3)
    env = os.environ.copy()
    env['PFW'] = env['NPAR'] = str(Wn)
    env['OMP_NUM_THREADS'] = '1'
    env['SKIP_DRY_GATE'] = '1'
    env['PYTHONUNBUFFERED'] = '1'
    rel = os.path.relpath(gate_plan_path, '/workspace/mixes/src2')
    cmd = ['bash', '/workspace/mixes/jobs/runjob.sh', RENDER_JOB,
           'bash', '/workspace/mixes/mix12/render12.sh', rel]
    print('LAUNCH', cmd, 'PFW', Wn, 'MemAvailable', avail, 'SKIP_DRY_GATE=1', 'plan', gate_plan_path, flush=True)
    # Do not hold this job through the render: start runjob in the background and exit 0.
    # runjob itself will write render-mix12c.status and fire the finished webhook.
    log = open(f'/workspace/mixes/jobs/{RENDER_JOB}.launch.log', 'w')
    subprocess.Popen(cmd, cwd='/workspace/mixes', env=env, stdout=log, stderr=subprocess.STDOUT,
                     start_new_session=True)
    print(RENDER_JOB, 'launched; after_r1b will not wait on it', flush=True)
    sys.exit(0)

if __name__ == '__main__':
    main()
