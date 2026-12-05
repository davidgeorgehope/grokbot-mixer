#!/usr/bin/env python3
"""Idempotent install of the audio-overlay grader term: pause runner -> install -> tests -> rescore baseline+best (3 seeds,
new grader) -> set best -> resume with --relock. Each step leaves a marker in stage/steps/ so a rerun resumes."""
import json, os, sys, time, shutil, subprocess, signal, glob
HO = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HO); HC = os.path.join(M, 'hillclimb'); R = os.path.join(HC, 'results')
ST = os.path.join(HO, 'stage', 'steps'); os.makedirs(ST, exist_ok=True)
done = lambda k: os.path.exists(os.path.join(ST, k))
mark = lambda k, v='ok': open(os.path.join(ST, k), 'w').write(str(v))
log = lambda m: print(time.strftime('%H:%M:%S'), m, flush=True)
REASON = 'audio overlay term added to PRO SIMILARITY (the listener t818u): d=(d_param/4.3274+(d_band/5.742+d_mel/4.742)/2)/2'

while subprocess.run(['pgrep', '-f', 'prep2.py fresh'], capture_output=True).returncode == 0:
    log('waiting for fresh overlay prep'); time.sleep(30)

if not done('paused'):
    open(os.path.join(R, 'PAUSE'), 'w').write('overlay relock ' + time.strftime('%c'))
    try:
        pid = int(open(os.path.join(R, 'runner.pid')).read())
        if os.path.exists(f'/proc/{pid}') and b'runner.py' in open(f'/proc/{pid}/cmdline', 'rb').read():
            os.killpg(os.getpgid(pid), signal.SIGTERM); log(f'runner {pid} stopped')
            for _ in range(30):
                if not os.path.exists(f'/proc/{pid}'): break
                time.sleep(1)
    except Exception as e: log(f'pause: {e!r}')
    subprocess.run(['git', 'reset', '-q', '--hard', json.load(open(os.path.join(R, 'state.json')))['best']], cwd=HC)
    subprocess.run(['git', 'clean', '-qfd', 'train_lib'], cwd=HC)
    mark('paused')

if not done('installed'):
    for f in ('grader.py', 'runner.py', 'relaunch.sh', 'program.md', 'overlay.py', 'overlay_feats.py', 'band_eq_frozen.py', 'test_overlay.py'):
        if os.path.exists(os.path.join(HC, f)) and not os.path.exists(os.path.join(HO, 'stage', 'orig_' + f)):
            shutil.copy2(os.path.join(HC, f), os.path.join(HO, 'stage', 'orig_' + f))
        shutil.copy2(os.path.join(HO, 'stage', f), os.path.join(HC, f))
    dst = os.path.join(HC, 'data', 'overlay'); shutil.rmtree(dst, ignore_errors=True); os.makedirs(dst)
    for d in ('pro', 'src'): shutil.copytree(os.path.join(HO, 'data', d), os.path.join(dst, d))
    shutil.copy2(os.path.join(HO, 'data', 'pairs.json'), dst)
    v = json.load(open(os.path.join(HO, 'logs', 'validate_full.json'))); json.dump(v, open(os.path.join(dst, 'VALIDATION.json'), 'w'), indent=1)
    mark('installed')

if not done('remote_synced'):
    rh = open(os.path.join(R, 'remote_host')).read().strip()
    r = subprocess.run(['rsync', '-a', '--delete', 'grader.py', 'overlay.py', 'overlay_feats.py', 'band_eq_frozen.py', 'runner.py', 'worker.py',
                        f'{rh}:hc/mixes/hillclimb/'], cwd=HC)
    r2 = subprocess.run(['rsync', '-a', '--delete', 'data/overlay/', f'{rh}:hc/mixes/hillclimb/data/overlay/'], cwd=HC)
    log(f'remote sync rc {r.returncode} {r2.returncode}'); mark('remote_synced')

if not done('tests'):
    t = subprocess.run([sys.executable, '-m', 'pytest', '-q', 'test_overlay.py', 'test_hc.py'], cwd=HC, capture_output=True, text=True)
    log(t.stdout[-1500:]); open(os.path.join(HO, 'logs', 'tests.txt'), 'w').write(t.stdout + t.stderr)
    if t.returncode: sys.exit('tests failed: leaving runner PAUSED on the new grader; see logs/tests.txt')
    mark('tests')

sys.path.insert(0, HC); os.chdir(HC)
import runner as RN
st = json.load(open(RN.STATE)); base, best = st['baseline'], st.get('best_pre_relock', st['best'])
if not done('rescored'):
    old = os.path.join(R, 'evals_v1_param_only'); os.makedirs(old, exist_ok=True)
    for p in glob.glob(os.path.join(R, 'evals', '*.json')): shutil.move(p, os.path.join(old, os.path.basename(p)))
    for p in glob.glob(os.path.join(R, 'jobs', '*_s[123].json')): os.makedirs(os.path.join(old, 'jobs'), exist_ok=True); shutil.move(p, os.path.join(old, 'jobs', os.path.basename(p)))
    RN.check_remote()
    t0 = time.time(); rs = RN.run_attempts([base] + ([best] if best != base else []))
    for sha, rr in rs.items():
        if any('error' in r for r in rr): sys.exit(f'rescore failed for {sha}: ' + json.dumps([r.get('error') for r in rr])[:500])
        s = RN.summarize(rr)
        s['sim_param'] = sum(r['sim_param'] for r in rr) / len(rr); s['ovl_band'] = sum(r['ovl_band'] for r in rr) / len(rr)
        s['ovl_mel'] = sum(r['ovl_mel'] for r in rr) / len(rr); s['n_ovl'] = rr[0]['n_ovl']; s['secs'] = [r.get('secs') for r in rr]
        json.dump(s, open(os.path.join(R, 'evals', f'{sha}.json'), 'w'))
    log(f'rescore wall {time.time() - t0:.0f}s'); mark('rescored', f'{time.time() - t0:.0f}')

if not done('best_set'):
    B = json.load(open(os.path.join(R, 'evals', f'{base}.json')))
    unseen = set(json.load(open(os.path.join(HC, 'split.json')))['unseen_djs'])
    if best != base:
        K = json.load(open(os.path.join(R, 'evals', f'{best}.json')))
        ok, why, d = RN.judge(K, B, unseen, 1, 1)
    else: ok, why, d, K = False, 'best is baseline', {}, B
    st['best_pre_relock'] = best; st['best'] = best if ok else base
    st['relock_rescore'] = dict(baseline=B['sim'], baseline_sims=B['sims'], best=K['sim'], best_sims=K['sims'], kept=bool(ok), why=why, judge=d,
                                baseline_param=B['sim_param'], best_param=K['sim_param'])
    RN.save_state(st); log(json.dumps(st['relock_rescore'])); mark('best_set', st['best'])

if not done('resumed'):
    os.remove(os.path.join(R, 'PAUSE'))
    n = len(glob.glob(os.path.join(M, 'jobs', 'hillclimb-48h*.status'))); name = f'hillclimb-48h-r{n}'
    subprocess.Popen(['setsid', 'nohup', 'jobs/runjob.sh', name, 'python3', 'hillclimb/runner.py', '--relock', REASON], cwd=M,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    time.sleep(20); log(f'resumed as {name}'); mark('resumed', name)
