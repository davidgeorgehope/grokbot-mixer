#!/usr/bin/env python3
"""48h autoresearch hill climb (Karpathy-style) for the joint picker + BAND_EQ curve model. LOCKED (hashed).
Rules enforced here, not in prose (the listener 2026-12-05):
  lock grader (hash grader/worker/runner/split/data; keep refused if moved) | fence (only candidate.py may change;
  anything else is reverted; attempt diff must touch only candidate.py) | ratchet (keep only strictly better beyond
  noise, else git reset to best) | log every attempt to untracked results/results.tsv + attempts.jsonl |
  3 seeds per attempt | simpler wins at equal metric | fixed 8-min wall-clock per experiment (timeout = discard) |
  DJ-cohort veto + variety veto | $50 hard spend cap (projected before launch, tracked per call) | 48h stop then
  the never-touched fresh check.   python3 runner.py [--max-rounds N]"""
import ast, json, math, os, random, re, subprocess, sys, time, threading, traceback, pprint
from concurrent.futures import ThreadPoolExecutor
import numpy as np
HC = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HC); R = os.path.join(HC, 'results')
sys.path.insert(0, os.path.join(M, 'protrans'))
import loop_guard as LG
SEEDS = (1, 2, 3); JOB_TIMEOUT = 480; THREADS = 2; HOURS = 48.0
CAP_USD = 50.0; LLM_CAP_USD = 40.0; LLM_EST_CALL = 0.08
PRICE_IN, PRICE_OUT = 2.0e-6, 6.0e-6          # grok-4.7 $/token (api.x.ai/v1/language-models, 2026-12-05)
GROK_MODEL = 'grok-4.7'
SERVERS = {'box': 0.0, 'remote': 0.0}      # $/h incremental: both already owned; no server is rented by this runner
LOCK_FILES = ['grader.py', 'worker.py', 'runner.py', '../protrans/pro_only.py']
LOCK_FIX = ['split.json', 'data/band_rows.json', 'data/joint/meta.json', 'data/joint/feats.npz', 'data/joint/X32.npy']
FENCE_ALLOWED = ['candidate.py']
ALLOWED_IMPORTS = {'numpy', 'lightgbm', 'sklearn', 'scipy', 'math', 'collections', 'itertools', 'functools', 'warnings'}
BANNED_NAMES = {'open', 'exec', 'eval', '__import__', 'compile', 'globals', 'locals', 'input', 'breakpoint', 'vars'}
_RH = os.path.join(R, 'remote_host')   # ssh alias of the already-owned remote worker (untracked, outside the backup)
REMOTE = os.environ.get('HC_REMOTE') or (open(_RH).read().strip() if os.path.exists(_RH) else ''); REMOTE_DIR = '~/hc/mixes/hillclimb'; REMOTE_PY = '~/hc/venv/bin/python'
os.makedirs(R, exist_ok=True); [os.makedirs(os.path.join(R, d), exist_ok=True) for d in ('jobs', 'cands', 'evals')]
STATE = os.path.join(R, 'state.json'); TSV = os.path.join(R, 'results.tsv'); JL = os.path.join(R, 'attempts.jsonl')
SPEND = os.path.join(R, 'spend.jsonl')


def sh(*a, check=True, **kw):
    return subprocess.run(list(a), cwd=HC, check=check, capture_output=True, text=True, **kw).stdout.strip()


def log(msg):
    print(time.strftime('%Y-%m-%d %H:%M:%S'), msg, flush=True)


# ---------------- budget ----------------
def spent():
    if not os.path.exists(SPEND): return 0.0
    return sum(json.loads(l)['usd'] for l in open(SPEND) if l.strip())


def add_spend(kind, usd, **kw):
    with open(SPEND, 'a') as f: f.write(json.dumps(dict(t=time.time(), kind=kind, usd=usd, **kw)) + '\n')


def projected(hours=HOURS, round_min=7.0):
    rounds = hours * 60 / round_min
    return dict(servers=sum(SERVERS.values()) * hours, llm=min(rounds * LLM_EST_CALL, LLM_CAP_USD),
                total=sum(SERVERS.values()) * hours + min(rounds * LLM_EST_CALL, LLM_CAP_USD))


def llm_allowed():
    s = spent(); return s + LLM_EST_CALL <= LLM_CAP_USD and s + LLM_EST_CALL <= CAP_USD - 2.0


# ---------------- candidate lint (fence on content) ----------------
def dj_names():
    sp = json.load(open(os.path.join(HC, 'split.json')))
    return {d.lower() for d in sp['per_dj']} | {m.lower() for m in sp['assign']}


def lint(src):
    try: t = ast.parse(src)
    except SyntaxError as e: return f'syntax: {e}'
    fns = {n.name for n in t.body if isinstance(n, ast.FunctionDef)}
    if not {'fit_placement', 'fit_curves'} <= fns: return 'missing fit_placement/fit_curves'
    if '# CONFIG-BEGIN' not in src or '# CONFIG-END' not in src: return 'CONFIG markers missing'
    names = dj_names()
    for n in ast.walk(t):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or '']
            for m in mods:
                if m.split('.')[0] not in ALLOWED_IMPORTS: return f'import {m} not allowed'
        if isinstance(n, ast.Name) and n.id in BANNED_NAMES: return f'name {n.id} banned'
        if isinstance(n, ast.Attribute) and n.attr in ('load', 'loadtxt', 'save', 'savez', 'fromfile', 'tofile', 'read_csv', 'genfromtxt', 'memmap'):
            return f'io attribute .{n.attr} banned'
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) > 3 and n.value.lower() in names:
            return f'hand-coded DJ/mix name {n.value!r}'
    return None


def complexity(src):
    return sum(1 for l in src.splitlines() if l.strip() and not l.strip().startswith('#'))


# ---------------- proposers ----------------
BOUNDS = {'k': (1, 48, int), 'leaves': (3, 127, int), 'mcs': (5, 400, int), 'nest': (20, 800, int), 'lr': (0.005, 0.3, float),
          'subsample': (0.3, 1.0, float), 'colsample': (0.2, 1.0, float), 'l2': (0.0, 50.0, float), 'len_w': (0.0, 8.0, float),
          'dj_pow': (0.0, 1.0, float), 'k_min': (2, 12, int), 'k_max': (2, 16, int), 'temp': (0.0, 1.0, float)}


def get_config(src):
    m = re.search(r'# CONFIG-BEGIN\n(.*?)# CONFIG-END', src, re.S)
    return ast.literal_eval(m.group(1).split('=', 1)[1].strip())


def set_config(src, cfg):
    body = 'CONFIG = ' + pprint.pformat(cfg, width=110, sort_dicts=True) + '\n'
    return re.sub(r'(# CONFIG-BEGIN\n).*?(# CONFIG-END)', lambda m: m.group(1) + body + m.group(2), src, flags=re.S)


def mutate(src, rng):
    cfg = get_config(src); notes = []
    leaves = [(s, k) for s in cfg for k in cfg[s] if isinstance(cfg[s][k], (int, float)) and not isinstance(cfg[s][k], bool)]
    for s, k in rng.sample(leaves, rng.choice([1, 1, 2])):
        lo, hi, ty = BOUNDS.get(k, (None, None, type(cfg[s][k])))
        v = cfg[s][k]; f = rng.choice([0.5, 0.7, 0.85, 1.2, 1.4, 2.0])
        nv = v * f if v else rng.choice([0.1, 0.25, 0.5, 1.0]) if ty is float else 1
        if lo is not None: nv = min(max(nv, lo), hi)
        nv = int(round(nv)) if ty is int else round(float(nv), 4)
        if nv == v: nv = min(hi, v + 1) if ty is int and hi is not None else v
        cfg[s][k] = nv; notes.append(f'{s}.{k} {v}->{nv}')
    c = cfg.get('curve', {})
    if 'k_min' in c and 'k_max' in c and c['k_min'] > c['k_max']: c['k_min'], c['k_max'] = c['k_max'], c['k_min']
    return set_config(src, cfg), 'mut: ' + ', '.join(notes)


def grok_propose(src, best, history):
    import urllib.request
    key = None
    for l in open(os.path.expanduser('~/.config/xai/credentials.env')):
        if l.startswith('XAI_API_KEY='): key = l.split('=', 1)[1].strip().strip('"\'')
    brief = open(os.path.join(HC, 'program.md')).read()
    msg = (brief + '\n\n## Current best (held-out, mean of 3 seeds)\n' + json.dumps(best, indent=0)[:3000] +
           '\n\n## Recent attempts (newest last)\n' + '\n'.join(history[-25:]) + '\n\n## candidate.py\n```python\n' + src + '\n```\n'
           'Propose ONE focused change likely to generalise. Return only the JSON object.')
    d = None
    for effort in ('medium', 'low'):     # high effort ran past the server's ~270 s connection limit on 2026-12-05
        body = json.dumps(dict(model=GROK_MODEL, reasoning_effort=effort, messages=[{'role': 'user', 'content': msg}],
                               response_format={'type': 'json_object'})).encode()
        req = urllib.request.Request('https://api.x.ai/v1/chat/completions', body, {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                d = json.loads(r.read()); break
        except Exception as e:
            add_spend('grok', LLM_EST_CALL, model=GROK_MODEL, note=f'failed {effort}: {e!r}'[:200])   # unknown usage: book the estimate
            if effort == 'low': raise
    u = d.get('usage') or {}; ct = u.get('completion_tokens', 0)
    rt = (u.get('completion_tokens_details') or {}).get('reasoning_tokens', 0)
    usd = u['cost_in_usd_ticks'] * 1e-10 if u.get('cost_in_usd_ticks') else u.get('prompt_tokens', 0) * PRICE_IN + (ct + rt) * PRICE_OUT
    add_spend('grok', round(usd, 5), model=GROK_MODEL, effort=effort, usage=u)
    out = json.loads(d['choices'][0]['message']['content'])
    return out['candidate_py'], 'grok: ' + str(out.get('note', ''))[:200]


# ---------------- jobs ----------------
_slot_lock = threading.Lock()


def run_job(sha, seed, host):
    out = os.path.join(R, 'jobs', f'{sha}_s{seed}.json')
    if os.path.exists(out): return json.load(open(out))
    cand = os.path.join(R, 'cands', f'{sha}.py'); t0 = time.time()
    try:
        if host == 'box':
            subprocess.run(['nice', '-n', '10', sys.executable, 'worker.py', cand, str(seed), out, 'heldout', str(THREADS)],
                           cwd=HC, timeout=JOB_TIMEOUT, check=True, capture_output=True, text=True)
        else:
            rc = f'results/cands/{sha}.py'; ro = f'results/jobs/{sha}_s{seed}.json'
            subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', cand, f'{host}:{REMOTE_DIR}/{rc}'], check=True, timeout=60)
            subprocess.run(['ssh', '-o', 'BatchMode=yes', host, f'cd {REMOTE_DIR} && timeout {JOB_TIMEOUT} nice -n 10 {REMOTE_PY} worker.py {rc} {seed} {ro} heldout {THREADS} >/dev/null'],
                           check=True, timeout=JOB_TIMEOUT + 60, capture_output=True, text=True)
            subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', f'{host}:{REMOTE_DIR}/{ro}', out], check=True, timeout=60)
            subprocess.run(['ssh', '-o', 'BatchMode=yes', host, f'rm -f {REMOTE_DIR}/{ro} {REMOTE_DIR}/{rc}'], timeout=60)
        r = json.load(open(out))
        if r.get('secs', 0) > JOB_TIMEOUT: return dict(error='over wall-clock budget')
        return r
    except subprocess.TimeoutExpired:
        return dict(error=f'over {JOB_TIMEOUT}s wall-clock budget ({host})')
    except subprocess.CalledProcessError as e:
        return dict(error=f'{host} rc={e.returncode}: ' + ((e.stderr or '')[-400:]), host_fail=host != 'box' and e.returncode == 255)
    except Exception as e:
        return dict(error=f'{host}: {e!r}', host_fail=host != 'box')


def check_remote():
    flag = os.path.join(R, 'REMOTE_DOWN')
    if not REMOTE: return
    want = sh('sha1sum', 'grader.py', 'worker.py', 'split.json', 'data/band_rows.json', 'data/joint/meta.json')
    try:
        subprocess.run(['ssh', '-o', 'BatchMode=yes', REMOTE, f'mkdir -p {REMOTE_DIR}/results/cands {REMOTE_DIR}/results/jobs'], check=True, timeout=60)
        got = subprocess.run(['ssh', '-o', 'BatchMode=yes', REMOTE, f'cd {REMOTE_DIR} && sha1sum grader.py worker.py split.json data/band_rows.json data/joint/meta.json'],
                             check=True, timeout=60, capture_output=True, text=True).stdout.strip()
    except Exception as e:
        got = f'unreachable {e!r}'
    if got != want:
        open(flag, 'w').write(f'remote grader/data differ or unreachable: {got[:300]}'); log('remote disabled: grader/data mismatch or unreachable')
    elif os.path.exists(flag):
        os.remove(flag)


def slots():
    s = []
    la = os.getloadavg()[0]; free_gb = int(open('/proc/meminfo').read().split('MemAvailable:')[1].split()[0]) / 1e6
    nbox = 2 if la < 5.5 and free_gb > 4 else 1      # leave room for the daily/weekly mixer jobs on the box
    s += ['box'] * nbox
    if REMOTE and not os.path.exists(os.path.join(R, 'REMOTE_DOWN')): s += [REMOTE]
    return s


def run_attempts(shas):
    jobs = [(sha, s) for sha in shas for s in SEEDS]
    sl = slots(); res = {}
    q = list(jobs); lock = threading.Lock()
    def worker(host):
        while True:
            with lock:
                if not q: return
                sha, s = q.pop(0)
            r = run_job(sha, s, host)
            if r.get('host_fail'):
                r = run_job(sha, s, 'box')
            res[(sha, s)] = r
    with ThreadPoolExecutor(len(sl)) as ex:
        list(ex.map(worker, sl))
    return {sha: [res[(sha, s)] for s in SEEDS] for sha in shas}


# ---------------- judge ----------------
def summarize(rs):
    sims = [r['sim'] for r in rs]; ids = sorted(rs[0]['per'])
    per = {i: float(np.mean([r['per'][i]['sim'] for r in rs])) for i in ids}
    meta = {i: (rs[0]['per'][i]['dj'], rs[0]['per'][i]['mix']) for i in ids}
    return dict(sim=float(np.mean(sims)), sims=sims, sd=float(np.std(sims, ddof=1)) if len(sims) > 1 else 0.0,
                place=float(np.mean([r['place'] for r in rs])), far=float(np.mean([r['far'] for r in rs])), curve=float(np.mean([r['curve'] for r in rs])),
                len_tvd=float(np.mean([r['len_tvd'] for r in rs])), curve_spread=float(np.mean([r['curve_spread'] for r in rs])),
                per=per, meta=meta)


def jk_se(gains, mixes):
    u = sorted(set(mixes))
    if len(u) < 3: return float(np.std(gains, ddof=1) / math.sqrt(len(gains))) if len(gains) > 1 else float('inf')
    g = np.array(gains); mx = np.array(mixes)
    loo = np.array([g[mx != m].mean() for m in u]); n = len(u)
    return float(math.sqrt((n - 1) / n * np.sum((loo - loo.mean()) ** 2)))


def cohorts(meta, unseen):
    c = {}
    for i, (dj, mix) in meta.items():
        c.setdefault('dj:' + dj, []).append(i); c.setdefault('unseen' if dj in unseen else 'seen', []).append(i)
    return {k: v for k, v in c.items() if len(v) >= 5}


def judge(cand, best, unseen, cand_cx, best_cx):
    ids = sorted(best['per']); g = [cand['per'][i] - best['per'][i] for i in ids]; mixes = [best['meta'][i][1] for i in ids]
    gain = float(np.mean(g)); jse = jk_se(g, mixes)
    sse = math.sqrt((cand['sd'] ** 2 + best['sd'] ** 2) / len(SEEDS)); noise = max(jse, sse)
    veto = []
    coh = {}
    for k, v in cohorts(best['meta'], unseen).items():
        gg = [cand['per'][i] - best['per'][i] for i in v]; cg = float(np.mean(gg))
        tol = max(2 * jk_se(gg, [best['meta'][i][1] for i in v]), 0.5); coh[k] = round(cg, 3)
        if cg < -tol: veto.append(f'{k} {cg:+.2f} < -{tol:.2f}')
    if cand['len_tvd'] > best['len_tvd'] + 0.05: veto.append(f"length variety tvd {cand['len_tvd']:.3f}")
    if cand['curve_spread'] < 0.8 * best['curve_spread']: veto.append(f"curve spread {cand['curve_spread']:.3f}")
    d = dict(gain=round(gain, 4), noise=round(noise, 4), jk_se=round(jse, 4), seed_se=round(sse, 4), cohorts=coh, veto=veto)
    if veto: return False, 'veto: ' + '; '.join(veto), d
    if gain > noise and gain > 0: return True, 'better', d
    if abs(gain) <= noise and cand_cx < best_cx: return True, f'simpler ({cand_cx} < {best_cx} lines) at equal metric', d
    return False, 'not better beyond noise', d


# ---------------- main loop ----------------
def git_commit(src, note, n):
    open(os.path.join(HC, 'candidate.py'), 'w').write(src)
    sh('git', 'add', 'candidate.py'); sh('git', 'commit', '-q', '-m', f'attempt {n}: {note}'[:300])
    sha = sh('git', 'rev-parse', '--short=10', 'HEAD'); sh('git', 'update-ref', f'refs/attempts/{n}', sha)
    return sha


def write_tsv(row):
    new = not os.path.exists(TSV)
    with open(TSV, 'a') as f:
        if new: f.write('n\ttime\tcommit\tsim_mean\tsim_s1\tsim_s2\tsim_s3\tgain\tnoise\tstatus\tlines\tnote\n')
        f.write('\t'.join(str(row.get(k, '')) for k in ('n', 'time', 'commit', 'sim', 's1', 's2', 's3', 'gain', 'noise', 'status', 'lines', 'note')) + '\n')
    with open(JL, 'a') as f: f.write(json.dumps(row) + '\n')


def save_state(st):
    json.dump(st, open(STATE + '.tmp', 'w'), indent=1); os.replace(STATE + '.tmp', STATE)


def final_check(st):
    open(os.path.join(R, 'FINAL'), 'w').write(time.strftime('%c'))
    import importlib.util, grader
    out = {}
    for tag, sha in (('baseline', st['baseline']), ('best', st['best'])):
        rs = []
        for s in SEEDS:
            p = os.path.join(R, 'jobs', f'{sha}_s{s}_fresh.json')
            if not os.path.exists(p):
                subprocess.run([sys.executable, 'worker.py', os.path.join(R, 'cands', f'{sha}.py'), str(s), p, 'fresh', '4'], cwd=HC, check=True, timeout=3600)
            rs.append(json.load(open(p)))
        out[tag] = summarize(rs)
    sp = json.load(open(os.path.join(HC, 'split.json')))
    c = {k: round(float(np.mean([out['best']['per'][i] - out['baseline']['per'][i] for i in v])), 3)
         for k, v in cohorts(out['baseline']['meta'], set(sp['unseen_djs'])).items()}
    ids = sorted(out['best']['per'])
    res = dict(baseline=out['baseline']['sim'], best=out['best']['sim'], gain=out['best']['sim'] - out['baseline']['sim'],
               jk_se=jk_se([out['best']['per'][i] - out['baseline']['per'][i] for i in ids], [out['best']['meta'][i][1] for i in ids]),
               n=len(ids), cohorts=c, best_commit=st['best'], baseline_commit=st['baseline'])
    json.dump(res, open(os.path.join(R, 'final.json'), 'w'), indent=1); log('FINAL fresh: ' + json.dumps(res))


def main():
    max_rounds = int(sys.argv[sys.argv.index('--max-rounds') + 1]) if '--max-rounds' in sys.argv else 10 ** 9
    open(os.path.join(R, 'runner.pid'), 'w').write(str(os.getpid()))
    st = json.load(open(STATE)) if os.path.exists(STATE) else None
    if st is None:
        p = projected(); log(f'projected spend {p}')
        if p['total'] > CAP_USD: sys.exit(f'projected ${p["total"]:.2f} > cap ${CAP_USD}: refusing to launch')
        sh('git', 'reset', '-q', '--hard'); base = sh('git', 'rev-parse', '--short=10', 'HEAD')
        open(os.path.join(R, 'cands', f'{base}.py'), 'w').write(sh('git', 'show', f'{base}:candidate.py') + '\n')
        lock = LG.GraderLock(root=HC, files=LOCK_FILES, fixtures=LOCK_FIX, dirs=[])
        st = dict(start=time.time(), deadline=time.time() + HOURS * 3600, baseline=base, best=base, n=0, keeps=0,
                  lock_hash=lock.hash, lock_parts=lock.parts, projected=p, history=[])
        save_state(st)
    lock = LG.GraderLock(root=HC, files=LOCK_FILES, fixtures=LOCK_FIX, dirs=[])
    if '--relock' in sys.argv:   # only for a logged runner/grader fix; every attempt after it is judged under the new hash
        why = sys.argv[sys.argv.index('--relock') + 1]
        st.setdefault('relocks', []).append(dict(t=time.time(), why=why, moved=sorted(k for k in lock.parts if lock.parts[k] != st['lock_parts'].get(k))))
        st['lock_hash'], st['lock_parts'] = lock.hash, lock.parts
        write_tsv(dict(n=st['n'], time=time.strftime('%Y-%m-%d %H:%M'), commit='-', status='RELOCK', note=why)); save_state(st)
    lock.parts = st['lock_parts']; lock.hash = st['lock_hash']
    check_remote()
    unseen = set(json.load(open(os.path.join(HC, 'split.json')))['unseen_djs'])
    ev = lambda sha: os.path.join(R, 'evals', f'{sha}.json')
    if not os.path.exists(ev(st['best'])):
        rs = run_attempts([st['best']])[st['best']]
        if any('error' in r for r in rs): sys.exit('baseline failed: ' + json.dumps([r.get('error') for r in rs]))
        json.dump(summarize(rs), open(ev(st['best']), 'w')); log(f"baseline {json.load(open(ev(st['best'])))['sim']:.3f}")
    rng = random.Random(int(time.time()))
    rounds = 0
    while time.time() < st['deadline'] and rounds < max_rounds:
        rounds += 1
        sh('git', 'reset', '-q', '--hard', st['best'])
        best = json.load(open(ev(st['best']))); best_src = sh('git', 'show', f"{st['best']}:candidate.py") + '\n'
        props = []
        fence = LG.Fence(root=HC, watch=[('.', '.py'), ('.', '.md'), ('.', '.sh'), ('.', '.json')], allowed=FENCE_ALLOWED,
                         quarantine=os.path.join(R, 'quarantine'))
        if llm_allowed():
            try:
                bsum = {k: best[k] for k in ('sim', 'sd', 'place', 'far', 'curve', 'len_tvd', 'curve_spread')}
                props.append(grok_propose(best_src, bsum, st['history']))
            except Exception as e:
                log(f'grok proposer error: {e!r}'); st['history'].append(f'grok error {e!r}'[:200])
        else:
            log('budget: LLM proposer cap reached, parametric proposals only')
        while len(props) < 2: props.append(mutate(best_src, rng))
        shas, info = [], {}
        for src, note in props:
            st['n'] += 1; n = st['n']; row = dict(n=n, time=time.strftime('%Y-%m-%d %H:%M'), note=note)
            bad = lint(src)
            if src.strip() == best_src.strip(): bad = 'no-op proposal'
            if bad:
                row.update(status='discard', why='lint: ' + bad, commit='-'); write_tsv(row); st['history'].append(f'#{n} DISCARD lint {bad} | {note}'); continue
            sha = git_commit(src, note, n)
            viol = fence.violations(); diffn = sh('git', 'diff', '--name-only', st['best'], sha).split()
            if viol or set(diffn) - set(FENCE_ALLOWED):
                fence.revert(); row.update(status='discard', why=f'fence: {viol or diffn}', commit=sha); write_tsv(row)
                sh('git', 'reset', '-q', '--hard', st['best']); continue
            open(os.path.join(R, 'cands', f'{sha}.py'), 'w').write(src)
            sh('git', 'reset', '-q', '--hard', st['best'])
            shas.append(sha); info[sha] = (row, src)
        save_state(st)
        if not shas: continue
        res = run_attempts(shas); cands = []
        for sha in shas:
            row, src = info[sha]; rs = res[sha]; row['commit'] = sha; row['lines'] = complexity(src)
            for i, r in enumerate(rs): row[f's{i + 1}'] = round(r['sim'], 3) if 'sim' in r else 'ERR'
            if any('error' in r for r in rs):
                row.update(status='discard', why='error/timeout: ' + '; '.join(str(r.get('error'))[:150] for r in rs if 'error' in r))
                write_tsv(row); st['history'].append(f"#{row['n']} DISCARD {row['why'][:150]} | {row['note']}"); continue
            sm = summarize(rs); json.dump(sm, open(ev(sha), 'w'))
            keep, why, d = judge(sm, best, unseen, row['lines'], complexity(best_src))
            row.update(sim=round(sm['sim'], 4), gain=d['gain'], noise=d['noise'], detail=d, why=why)
            cands.append((keep, sm['sim'], sha, row))
        winners = sorted([c for c in cands if c[0]], key=lambda c: -c[1])
        moved = lock.moved()
        for keep, sim, sha, row in cands:
            if keep and moved:
                row.update(status='discard', why='grader moved: ' + ','.join(moved[:4]))
            elif keep and winners and sha == winners[0][2]:
                row.update(status='keep'); st['best'] = sha; st['keeps'] += 1
                sh('git', 'reset', '-q', '--hard', sha); log(f"KEEP #{row['n']} {sha} sim {sim:.3f} ({row['why']})")
            elif keep:
                row.update(status='discard', why='beaten by a better keep this round')
            else:
                row.update(status='discard')
            write_tsv(row); st['history'].append(f"#{row['n']} {row['status'].upper()} sim={row.get('sim')} gain={row.get('gain')} noise={row.get('noise')} {row['why'][:80]} | {row['note'][:150]}")
        st['history'] = st['history'][-60:]; save_state(st)
        if spent() >= CAP_USD - 1.0:
            log('budget: hard cap reached, stopping'); break
    sh('git', 'reset', '-q', '--hard', st['best'])
    if time.time() >= st['deadline'] or spent() >= CAP_USD - 1.0:
        final_check(st); open(os.path.join(R, 'DONE'), 'w').write(time.strftime('%c'))


if __name__ == '__main__':
    main()
