#!/usr/bin/env python3
"""48h autoresearch hill climb (Karpathy-style) for the joint picker + BAND_EQ curve model. LOCKED (hashed).
Rules enforced here, not in prose (the listener 2026-12-05):
  lock grader (hash grader/worker/runner/split/data; keep refused if moved) | fence (only candidate.py may change;
  anything else is reverted; attempt diff must touch only candidate.py) | ratchet (keep only strictly better beyond
  noise, else git reset to best) | log every attempt to untracked results/results.tsv + attempts.jsonl |
  3 seeds per attempt | simpler wins at equal metric | per-seed budget from budget.json (60 min, time.monotonic(); timeout = discard) |
  DJ-cohort veto + variety veto | $50 hard spend cap (projected before launch, tracked per call) | 48h stop then
  the never-touched fresh check.   python3 runner.py [--max-rounds N]"""
import glob, ast, json, math, os, random, re, subprocess, sys, time, threading, traceback, pprint
from concurrent.futures import ThreadPoolExecutor
import numpy as np
HC = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HC); R = os.path.join(HC, 'results')
sys.path.insert(0, os.path.join(M, 'protrans'))
import loop_guard as LG
import neon_llm
SEEDS = (1, 2, 3); THREADS = 2; REMOTE_SLOTS = 2   # remote: 4 cores / 2 threads per worker
BUDGET_JSON = os.path.join(HC, 'budget.json')


def budget_s(rung=0):
    """per-seed budget in seconds: budget.json 'rungs' (minutes per rung, for a successive-halving schedule) if set, else 'seed_budget_min'"""
    b = json.load(open(BUDGET_JSON)); r = b.get('rungs')
    return int(60 * (r[min(rung, len(r) - 1)] if r else b['seed_budget_min']))


def budget_cfg():
    return json.load(open(BUDGET_JSON))


def math_threads():
    return max(1, int(budget_cfg().get('threads', THREADS)))


def n_proposals():
    """ideas per round (budget.json n_proposals, default 3): seed-1 screening frees slots, target ~3 ideas an hour."""
    return max(1, int(budget_cfg().get('n_proposals', 3)))


def screen_margin():
    """seed-1 screen: run seeds 2 and 3 only if s1 >= current_best - this margin (budget.json screen_margin, default 0.15 ~ one seed sd)."""
    return float(budget_cfg().get('screen_margin', 0.15))


def screened(s1, best_sim, margin=None):
    """True iff seed 1 is below the promotion line (strictly < best - margin). Equal to the line still spends seeds 2 and 3."""
    return float(s1) < float(best_sim) - float(screen_margin() if margin is None else margin)


JOB_TIMEOUT = budget_s()   # monotonic seconds per seed; a hard stop truncates it (run_job)
STOP_ET = '2026-12-07 02:00'   # hard stop (the listener t820u), box clock is ET
DEADLINE = time.mktime(time.strptime(STOP_ET, '%Y-%m-%d %H:%M'))
HOURS = max(0.0, (DEADLINE - time.time()) / 3600.0)
CAP_USD = 50.0; LLM_CAP_USD = 40.0; LLM_EST_CALL = 0.08   # the $50 cap counts every dollar spent so far, including the first $0.52 on a provider that was removed
SERVERS = {'box': 0.0, 'remote': 0.0}      # $/h incremental: both already owned; no server is rented by this runner
LOCK_FILES = ['grader.py', 'worker.py', 'runner.py', 'overlay.py', 'overlay_feats.py', 'band_eq_frozen.py', 'target_fix.py', 'render_checks.py', 'calibrate_render_checks.py', '../protrans/pro_only.py']
LOCK_FIX = ['budget.json', 'split.json', 'data/band_rows.json', 'data/joint/meta.json', 'data/joint/feats.npz', 'data/joint/X32.npy', 'data/target_shift.json', 'data/render_calib.json']
LOCK_DIRS = [('data/overlay', '.npz'), ('data/overlay', '.json')]   # overlay audio features (pro clips + sources), pairs, validation
FENCE_ALLOWED = ['candidate.py', 'train_lib/*.py']
in_scope = lambda k: k == 'candidate.py' or (k.startswith('train_lib/') and k.endswith('.py') and k.count('/') == 1)
AUDIT_RE = re.compile(r'm[i]ni|E[D]T\b|het[z]ner|tail[s]cale|/Use[r]s/|/home/[a-z]|@gm[a]il|gh[p]_|sk-[A-Za-z0-9]{20}', re.I)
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
    print(time.strftime('%Y-%m-%d %H:%M:%S'), msg, flush=True); beat()


# ---------------- budget ----------------
def prior_spent():
    """every dollar of earlier runs this weekend (results/archive/*/spend.jsonl) counts against the same $50 cap"""
    return sum(json.loads(l)['usd'] for p in sorted(glob.glob(os.path.join(R, 'archive', '*', 'spend.jsonl'))) for l in open(p) if l.strip())


def spent():
    cur = sum(json.loads(l)['usd'] for l in open(SPEND) if l.strip()) if os.path.exists(SPEND) else 0.0
    return cur + prior_spent()


def add_spend(kind, usd, **kw):
    with open(SPEND, 'a') as f: f.write(json.dumps(dict(t=time.time(), kind=kind, usd=usd, **kw)) + '\n')


def projected(hours=HOURS, round_min=30.0):
    """1.5 proposals per round (~6k tokens in, ~5k out incl. thinking, at the conservative neon price) + a grounded literature
    call every LIT_EVERY_H hours (~$0.25). Rounds take 30-60 min under the 60-min per-seed budget. Hard-capped at LLM_CAP_USD in code."""
    rounds = hours * 60 / round_min; calls = rounds * n_proposals() * (1 - PARAM_SHARE)
    llm_c = calls * (6000 * PRICE_IN + 5000 * PRICE_OUT) + hours / LIT_EVERY_H * 0.25
    return dict(servers=sum(SERVERS.values()) * hours, llm_uncapped=round(llm_c, 2), llm=round(min(llm_c, LLM_CAP_USD), 2),
                already_spent=round(spent(), 2), total=round(sum(SERVERS.values()) * hours + min(llm_c, LLM_CAP_USD) + spent(), 2))


def llm_allowed():
    if os.path.exists(NO_LLM): return False
    s = spent(); return s + LLM_EST_CALL <= LLM_CAP_USD and s + LLM_EST_CALL <= CAP_USD - 2.0


# ---------------- candidate lint (fence on content) ----------------
def dj_names():
    sp = json.load(open(os.path.join(HC, 'split.json')))
    return {d.lower() for d in sp['per_dj']} | {m.lower() for m in sp['assign']}


def lint(src, lib=None):
    """src = candidate.py text; lib = {'train_lib/x.py': text}. Returns None if OK else the reason."""
    for k, s in (lib or {}).items():
        if not in_scope(k): return f'{k} outside the fence'
        bad = _lint_one(s, k)
        if bad: return bad
    try: t = ast.parse(src)
    except SyntaxError as e: return f'syntax: {e}'
    fns = {n.name for n in t.body if isinstance(n, ast.FunctionDef)}
    if not {'fit_placement', 'fit_curves'} <= fns: return 'missing fit_placement/fit_curves'
    if '# CONFIG-BEGIN' not in src or '# CONFIG-END' not in src: return 'CONFIG markers missing'
    return _lint_one(src, 'candidate.py')


def _lint_one(src, where):
    try: t = ast.parse(src)
    except SyntaxError as e: return f'{where} syntax: {e}'
    if AUDIT_RE.search(src): return f'{where}: backup-audit word {AUDIT_RE.search(src).group(0)!r}'
    names = dj_names()
    for n in ast.walk(t):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            if isinstance(n, ast.ImportFrom) and (n.level or (n.module or '').split('.')[0] == 'train_lib'): continue
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or '']
            for m in mods:
                if m.split('.')[0] not in ALLOWED_IMPORTS: return f'{where}: import {m} not allowed'
        if isinstance(n, ast.Name) and n.id in BANNED_NAMES: return f'{where}: name {n.id} banned'
        if isinstance(n, ast.Attribute) and n.attr in ('load', 'loadtxt', 'save', 'savez', 'fromfile', 'tofile', 'read_csv', 'genfromtxt', 'memmap'):
            return f'{where}: io attribute .{n.attr} banned'
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) > 3 and n.value.lower() in names:
            return f'{where}: hand-coded DJ/mix name {n.value!r}'
    return None


def complexity(src):
    return sum(1 for l in src.splitlines() if l.strip() and not l.strip().startswith('#'))


# ---------------- proposers ----------------
BOUNDS = {'k': (1, 48, int), 'leaves': (3, 127, int), 'mcs': (5, 400, int), 'nest': (20, 800, int), 'lr': (0.005, 0.3, float),
          'subsample': (0.3, 1.0, float), 'colsample': (0.2, 1.0, float), 'l2': (0.0, 50.0, float), 'len_w': (0.0, 8.0, float),
          'dj_pow': (0.0, 1.0, float), 'len_bal': (0, 1, int), 'k_min': (2, 12, int), 'k_max': (2, 16, int), 'temp': (0.0, 1.0, float)}


def get_config(src):
    m = re.search(r'# CONFIG-BEGIN\n(.*?)# CONFIG-END', src, re.S)
    return ast.literal_eval(m.group(1).split('=', 1)[1].strip())


def set_config(src, cfg):
    body = 'CONFIG = ' + pprint.pformat(cfg, width=110, sort_dicts=True) + '\n'
    return re.sub(r'(# CONFIG-BEGIN\n).*?(# CONFIG-END)', lambda m: m.group(1) + body + m.group(2), src, flags=re.S)


DISCRETE = {('curve', 'family'): ['length_medians', 'per_pair_gbm']}


def mutate(src, rng):
    cfg = get_config(src); notes = []
    leaves = [(s, k) for s in cfg for k in cfg[s] if isinstance(cfg[s][k], (int, float)) and not isinstance(cfg[s][k], bool)]
    leaves += [k for k in DISCRETE if k[0] in cfg and k[1] in cfg[k[0]] and cfg[k[0]][k[1]] in DISCRETE[k]]   # a family outside the known list (a kept structural change) is never flipped back by a mutation
    for s, k in rng.sample(leaves, rng.choice([1, 1, 2])):
        v = cfg[s][k]
        if (s, k) in DISCRETE:
            nv = rng.choice([x for x in DISCRETE[(s, k)] if x != v] or [v])
        else:
            lo, hi, ty = BOUNDS.get(k, (None, None, type(v)))
            f = rng.choice([0.5, 0.7, 0.85, 1.2, 1.4, 2.0])
            nv = v * f if v else (rng.choice([0.1, 0.25, 0.5, 1.0]) if ty is float else 1)
            if lo is not None: nv = min(max(nv, lo), hi)
            nv = int(round(nv)) if ty is int else round(float(nv), 4)
            if nv == v and ty is int and hi is not None: nv = min(hi, v + 1) if v < hi else max(lo, v - 1)
        cfg[s][k] = nv; notes.append(f'{s}.{k} {v}->{nv}')
    return set_config(src, cfg), 'mut: ' + ', '.join(notes)


# ---------------- LLM proposer + literature: Google API primary, OpenRouter fallback only ----------------
# (the listener 2026-12-05 2:21 PM: only these two providers. Keys are read from env files and never printed or logged.)
OR_KEYFILE = os.path.expanduser('~/.config/openrouter/credentials.env'); G_KEYFILE = os.path.expanduser('~/.config/cyber/google.env')
MODEL = neon_llm.MODEL_ID     # standing rule (the listener via Sonic, 2026-12-05 2:22 PM): Neon 4 for all LLM text work, Google API primary
PRICE_IN, PRICE_OUT = 3e-6, 15e-6   # $/token. Conservative: OpenRouter's list price for this model; no separate published Neon-API price was found
OR_MAX_USD = 4.0          # fallback only: this climb's share of the shared OpenRouter balance
OR_MIN_BALANCE = 3.0      # never draw the shared OpenRouter balance below this
NO_LLM = os.path.join(R, 'NO_LLM')   # kill switch: while this file exists no LLM call is made (parametric proposals only)


def _env(path, name):
    for l in open(path):
        if l.startswith(name + '='): return l.split('=', 1)[1].strip().strip('"\'')


def _post(url, body, headers, timeout):
    import urllib.request
    req = urllib.request.Request(url, json.dumps(body).encode(), dict(headers, **{'Content-Type': 'application/json'}))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def spent_on(provider):
    return sum(json.loads(l)['usd'] for l in open(SPEND) if l.strip() and json.loads(l).get('provider') == provider) if os.path.exists(SPEND) else 0.0


def or_balance_ok():
    p = os.path.join(R, 'or_balance.json')
    try:
        if time.time() - os.path.getmtime(p) < 600: return json.load(open(p))['left'] >= OR_MIN_BALANCE
    except OSError: pass
    try:
        import urllib.request
        req = urllib.request.Request('https://openrouter.ai/api/v1/credits', headers={'Authorization': 'Bearer ' + _env(OR_KEYFILE, 'OPENROUTER_API_KEY')})
        d = json.loads(urllib.request.urlopen(req, timeout=20).read())['data']; left = d['total_credits'] - d['total_usage']
        json.dump(dict(left=left, t=time.time()), open(p, 'w')); return left >= OR_MIN_BALANCE
    except Exception: return False


def final_url(u):
    try:
        p = subprocess.run(['curl', '-sIL', '-m', '20', '-o', '/dev/null', '-w', '%{url_effective}', '-A', 'Mozilla/5.0', u], capture_output=True, text=True, timeout=30)
        return p.stdout.strip()
    except Exception:
        return ''


def llm(prompt, web=False, timeout=240):
    """One LLM call -> (text, grounded_urls). Google API first (Google Search grounding when web=True), OpenRouter only if it errors.
    Cost booked from usageMetadata x PRICE_*, or OpenRouter's usage.cost."""
    if os.path.exists(NO_LLM): raise RuntimeError('NO_LLM kill switch is set')
    errs = []
    try:
        body = dict(contents=[{'parts': [{'text': prompt}]}], generationConfig=dict(maxOutputTokens=20000, thinkingConfig={'thinkingLevel': 'low'}, **({} if web else {'responseMimeType': 'application/json'})))
        if web: body['tools'] = [{'google_search': {}}]
        d = _post(f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent', body, {'x-goog-api-key': _env(G_KEYFILE, 'GOOGLE_API_KEY')}, timeout)
        u = d.get('usageMetadata') or {}
        usd = u.get('promptTokenCount', 0) * PRICE_IN + (u.get('candidatesTokenCount', 0) + u.get('thoughtsTokenCount', 0)) * PRICE_OUT + (0.035 if web else 0)
        add_spend('llm', round(usd, 5), provider='google', model=MODEL, estimated_price=True, web=web,
                  tokens=[u.get('promptTokenCount'), u.get('candidatesTokenCount'), u.get('thoughtsTokenCount')])
        cand = d['candidates'][0]
        urls = [final_url(c['web']['uri']) for c in (cand.get('groundingMetadata') or {}).get('groundingChunks', [])[:25] if c.get('web')] if web else []
        return ''.join(p.get('text', '') for p in cand['content']['parts']), [x for x in urls if x]
    except Exception as e:
        errs.append(f'google {type(e).__name__}'); add_spend('llm', 0.01, provider='google', model=MODEL, note=f'failed {e!r}'[:160])
    if spent_on('openrouter') < OR_MAX_USD and or_balance_ok():
        try:
            body = dict(model='google/' + MODEL, messages=[{'role': 'user', 'content': prompt}], usage={'include': True}, max_tokens=14000)
            if web: body['plugins'] = [{'id': 'web', 'max_results': 8}]
            else: body['response_format'] = {'type': 'json_object'}
            d = _post('https://openrouter.ai/api/v1/chat/completions', body, {'Authorization': 'Bearer ' + _env(OR_KEYFILE, 'OPENROUTER_API_KEY')}, timeout)
            u = d.get('usage') or {}; m = d['choices'][0]['message']
            add_spend('llm', round(float(u.get('cost') or 0.05), 5), provider='openrouter', model=MODEL, fallback=True, tokens=[u.get('prompt_tokens'), u.get('completion_tokens')], web=web)
            return m['content'] or '', [a['url_citation']['url'] for a in m.get('annotations', []) if a.get('url_citation')]
        except Exception as e:
            errs.append(f'openrouter {type(e).__name__}'); add_spend('llm', 0.01, provider='openrouter', model=MODEL, note=f'failed {e!r}'[:160])
    raise RuntimeError('all LLM providers failed: ' + '; '.join(errs))


def parse_json(txt):
    t = txt.strip()
    m = re.search(r'```(?:json)?\s*(\{.*\})\s*```', t, re.S)
    if m: t = m.group(1)
    elif not t.startswith('{'):
        m = re.search(r'\{.*\}', t, re.S); t = m.group(0) if m else t
    return json.loads(t)


def lib_files(rev=None):
    if rev:
        names = [n for n in sh('git', 'ls-tree', '--name-only', f'{rev}:train_lib').split() if n.endswith('.py')]
        return {f'train_lib/{n}': sh('git', 'show', f'{rev}:train_lib/{n}') + '\n' for n in names}
    d = os.path.join(HC, 'train_lib')
    return {f'train_lib/{n}': open(os.path.join(d, n)).read() for n in sorted(os.listdir(d)) if n.endswith('.py')}


def propose(src, lib, best, history, idea):
    brief = open(os.path.join(HC, 'program.md')).read()
    files = '\n'.join(f'## {k}\n```python\n{v}\n```' for k, v in lib.items())
    it = (f"\n\n## Idea to try this attempt (from ideas.md, {idea['kind']}; source {idea['url']})\n{idea['id']}: {idea['idea']}\n"
          if idea else '\n\n## No queued idea: propose your own focused change.\n')
    msg = (brief + '\n\n## Current best (held-out, mean of 3 seeds)\n' + json.dumps(best)[:3000] +
           '\n\n## Recent attempts (newest last)\n' + '\n'.join(history[-25:]) + it +
           '\n\n## candidate.py\n```python\n' + src + '\n```\n' + files +
           '\nReturn only the JSON object. Include train_lib files only if you change or add them.')
    for _try in range(2):   # one retry on an unparsable reply
        try: out = parse_json(llm(msg)[0]); break
        except (ValueError, KeyError) as e:
            if _try: raise
    nl = dict(lib)   # models sometimes name files 'rank.py' instead of 'train_lib/rank.py'
    nl.update({(k if k.startswith('train_lib/') else 'train_lib/' + k.split('/')[-1]): v for k, v in (out.get('train_lib') or {}).items()})
    return out['candidate_py'], nl, f'{MODEL}: ' + str(out.get('note', ''))[:200]


IDEAS_JL = os.path.join(R, 'ideas.jsonl'); IDEAS_MD = os.path.join(R, 'ideas.md')   # hillclimb/ideas.md -> results/ideas.md
LIT_EVERY_H = 4.0; LIT_N = 10; WILD_SHARE = 1 / 3   # cross-domain wildcards: every third idea-driven attempt (the listener 2026-12-06: more radical)
N_PROPOSALS = 3            # fallback only; the live count is n_proposals() from budget.json (seed-1 screen, target ~3 ideas/hour)
PARAM_SHARE = 0.2          # parametric mutations are at most 20% of proposals (the listener 2026-12-06); the rest are bold structural LLM proposals


def ideas():
    return [json.loads(l) for l in open(IDEAS_JL)] if os.path.exists(IDEAS_JL) else []


def url_ok(url):
    """Citation must actually fetch (HTTP 2xx after redirects). Never cite what we could not fetch."""
    try:
        p = subprocess.run(['curl', '-sL', '-m', '25', '-o', '/dev/null', '-w', '%{http_code}', '-A', 'Mozilla/5.0', url],
                           capture_output=True, text=True, timeout=40)
        return p.stdout.strip().startswith('2')
    except Exception:
        return False


def literature_step(st):
    n_wild = max(1, round(LIT_N * WILD_SHARE)); have = ideas()
    prompt = (open(os.path.join(HC, 'program.md')).read() + '\n\n## Literature step\nSearch the web for papers and code. Return JSON '
              '{"ideas": [{"title": str, "url": str, "kind": "dj"|"ml"|"wildcard", "idea": str, "feasible_now": bool}]} with exactly '
              f'{LIT_N} ideas: {LIT_N - n_wild - LIT_N // 2} "dj" (automatic DJ mixing/transitions, DJ mix reverse engineering, '
              'learned crossfade/EQ, DJtransGAN-style, cue point estimation, beat/downbeat/structure, Mixcloud/1001tracklists '
              f'datasets), {LIT_N // 2} "ml" (SOTA ML: pretrained audio embeddings MERT/CLAP, transformers over bar sequences, '
              'listwise LTR losses, tuned GBMs, multi-task heads, augmentation, ensembling, calibration), and '
              f'{n_wild} "wildcard" from OUTSIDE the domain (speech/TTS splice points, score following, beat-synced video cuts, '
              'behaviour cloning / inverse RL from expert demos, optimal transport / DTW curve matching, recommender tricks, '
              'conformal/Bayesian uncertainty). url must be the exact page you read (arXiv abs, ACL/ISMIR anthology, GitHub). '
              'feasible_now = can be tried inside candidate.py/train_lib with ONLY the frozen features and a 60-minute-per-seed budget (real training is allowed). Prefer bold structural ideas: new architectures, new losses, new input representations. '
              'Skip anything already in this list: ' + '; '.join(i['title'][:60] for i in have[-80:]))
    txt, cited = llm(prompt, web=True, timeout=280)
    got = parse_json(txt).get('ideas', [])
    added = 0; seen = {i['url'] for i in have}
    for x in got:
        url = str(x.get('url', '')).strip()
        if not url.startswith('http') or url in seen or x.get('kind') not in ('dj', 'ml', 'wildcard'): continue
        if not url_ok(url):
            log(f'literature: dropped unfetchable citation {url}'); continue
        i = dict(id=f"I{len(have) + added + 1:03d}", title=str(x.get('title', ''))[:200], url=url, kind=x['kind'],
                 idea=str(x.get('idea', ''))[:600], in_search=url in cited, feasible=bool(x.get('feasible_now')), tries=0, t=time.strftime('%Y-%m-%d %H:%M'))
        with open(IDEAS_JL, 'a') as f: f.write(json.dumps(i) + '\n')
        added += 1; seen.add(url)
    write_ideas_md(); st['last_lit'] = time.time(); log(f'literature: +{added} ideas (verified URLs)')


def write_ideas_md():
    tries = idea_tries()
    with open(IDEAS_MD, 'w') as f:
        f.write('# Idea queue (runner-written; every URL was fetched before it was listed). Tags: dj | ml | wildcard.\n'
                '# Ideas are hypotheses; only the held-out ratchet decides. needs-refreeze = needs new eval-side features.\n\n')
        for i in ideas():
            f.write(f"- **{i['id']}** [{i['kind']}]{'' if i['feasible'] else ' [needs-refreeze]'} tries={tries.get(i['id'], 0)} "
                    f"{i['title']} <{i['url']}>\n  {i['idea']}\n")


START_FROM = os.path.join(R, 'START_FROM.json')   # {"sha": promoted start, "baseline": sha, "note": ..., "ideas": [ids already in the base]}


def idea_tries():
    """tries per idea across this run and every archived run; an attempt that only died to the clock-artifact/10-min cap ('wall-clock budget') is not a try"""
    tries = {}
    for p in [JL] + sorted(glob.glob(os.path.join(R, 'archive', '*', 'attempts.jsonl'))):
        if not os.path.exists(p): continue
        for l in open(p):
            a = json.loads(l)
            if 'wall-clock budget' in str(a.get('why')): continue
            tries[a.get('idea')] = tries.get(a.get('idea'), 0) + 1
    return tries


def plan_round(rng, n, llm_ok):
    """kinds of the n proposals of one round: 'llm' (bold, idea-driven) or 'param' (mutation, <= PARAM_SHARE in expectation; all 'param' only when the LLM is off, logged loudly)"""
    return ['llm' if llm_ok and rng.random() >= PARAM_SHARE else 'param' for _ in range(n)]


def pick_idea(call_no):
    """wildcards every 1/WILD_SHARE-th idea-driven attempt (enforced here); least-tried feasible idea first; ideas already in the promoted base are skipped."""
    tries = idea_tries(); done = set(json.load(open(START_FROM)).get('ideas', [])) if os.path.exists(START_FROM) else set()
    pool = [i for i in ideas() if i['feasible'] and i['id'] not in done]
    want_wild = call_no % round(1 / WILD_SHARE) == round(1 / WILD_SHARE) - 1
    sub = [i for i in pool if (i['kind'] == 'wildcard') == want_wild] or pool
    return min(sub, key=lambda i: (tries.get(i['id'], 0), i['id'])) if sub else None


# ---------------- jobs ----------------
def snapshot(sha):
    """results/cands/<sha>/ = candidate.py + train_lib/ exactly as committed (what the worker imports)."""
    d = os.path.join(R, 'cands', sha)
    if not os.path.exists(os.path.join(d, 'candidate.py')):
        os.makedirs(os.path.join(d, 'train_lib'), exist_ok=True)
        open(os.path.join(d, 'candidate.py'), 'w').write(sh('git', 'show', f'{sha}:candidate.py') + '\n')
        for k, v in lib_files(sha).items(): open(os.path.join(d, k), 'w').write(v)
    return d


def beat():
    """monotonic heartbeat for relaunch.sh (CLOCK_MONOTONIC is shared across processes; the wall clock steps by tens of minutes on this box)"""
    try:
        open(os.path.join(R, 'heartbeat.tmp'), 'w').write(json.dumps(dict(mono=time.monotonic(), boot=open('/proc/sys/kernel/random/boot_id').read().strip(), pid=os.getpid())))
        os.replace(os.path.join(R, 'heartbeat.tmp'), os.path.join(R, 'heartbeat'))
    except OSError:
        pass


def run_job(sha, seed, host):
    out = os.path.join(R, 'jobs', f'{sha}_s{seed}.json')
    if os.path.exists(out): return json.load(open(out))
    cand = os.path.join(snapshot(sha), 'candidate.py')
    eff = int(max(60, min(JOB_TIMEOUT, DEADLINE - time.time())))   # budget is monotonic seconds; the 02:00 hard stop truncates a late attempt (recorded as such)
    trunc = eff < JOB_TIMEOUT; why = f'hard stop {STOP_ET} (budget truncated to {eff}s)' if trunc else f'over {JOB_TIMEOUT}s monotonic budget'
    beat()
    try:
        th = math_threads(); pin = {k: str(th) for k in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS')}
        if host == 'box':
            env = dict(os.environ, **pin)
            subprocess.run(['nice', '-n', '10', sys.executable, 'worker.py', cand, str(seed), out, 'heldout', str(th)],
                           cwd=HC, timeout=eff, check=True, capture_output=True, text=True, env=env)   # subprocess timeouts run on time.monotonic()
        else:
            rc = f'results/cands/{sha}'; ro = f'results/jobs/{sha}_s{seed}.json'
            subprocess.run(['scp', '-q', '-r', '-o', 'BatchMode=yes', os.path.join(R, 'cands', sha), f'{host}:{REMOTE_DIR}/results/cands/'], check=True, timeout=120)
            export = ' '.join(f'{k}={v}' for k, v in pin.items())
            subprocess.run(['ssh', '-o', 'BatchMode=yes', host, f'cd {REMOTE_DIR} && {export} timeout {eff} nice -n 10 {REMOTE_PY} worker.py {rc}/candidate.py {seed} {ro} heldout {th} >/dev/null'],
                           check=True, timeout=eff + 120, capture_output=True, text=True)
            subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', f'{host}:{REMOTE_DIR}/{ro}', out], check=True, timeout=120)
            subprocess.run(['ssh', '-o', 'BatchMode=yes', host, f'rm -f {REMOTE_DIR}/{ro}'], timeout=60)   # the cand dir stays: two seeds of one attempt share it
        r = json.load(open(out)); beat()
        if r.get('secs', 0) > eff:
            os.replace(out, out + '.over'); return dict(error=f'{why} (worker monotonic secs {r.get("secs")})')
        return r
    except subprocess.TimeoutExpired:
        return dict(error=f'{why} ({host})')
    except subprocess.CalledProcessError as e:
        if host != 'box' and e.returncode == 124: return dict(error=f'{why} ({host})')
        return dict(error=f'{host} rc={e.returncode}: ' + ((e.stderr or '')[-400:]), host_fail=host != 'box' and e.returncode == 255)
    except Exception as e:
        return dict(error=f'{host}: {e!r}', host_fail=host != 'box')


def check_remote():
    flag = os.path.join(R, 'REMOTE_DOWN')
    if not REMOTE: return
    files = 'grader.py worker.py overlay.py overlay_feats.py band_eq_frozen.py target_fix.py render_checks.py data/render_calib.json split.json data/band_rows.json data/joint/meta.json data/joint/feats.npz data/target_shift.json data/overlay/pairs.json ../protrans/pro_only.py'
    ovl = "find data/overlay -name '*.npz' | LC_ALL=C sort | xargs cat | sha1sum"
    want = sh('sh', '-c', f'sha1sum {files}; {ovl}')
    try:
        subprocess.run(['ssh', '-o', 'BatchMode=yes', REMOTE, f'mkdir -p {REMOTE_DIR}/results/cands {REMOTE_DIR}/results/jobs'], check=True, timeout=60)
        got = subprocess.run(['ssh', '-o', 'BatchMode=yes', REMOTE, f'cd {REMOTE_DIR} && sha1sum {files}; {ovl}'],
                             check=True, timeout=60, capture_output=True, text=True).stdout.strip()
    except Exception as e:
        got = f'unreachable {e!r}'
    if got != want:
        open(flag, 'w').write(f'remote grader/data differ or unreachable: {got[:300]}'); log('remote disabled: grader/data mismatch or unreachable')
    elif os.path.exists(flag):
        os.remove(flag)


def _mem_avail_gb():
    return int(open('/proc/meminfo').read().split('MemAvailable:')[1].split()[0]) / 1e6


def box_ok():
    la = os.getloadavg()[0]; free_gb = _mem_avail_gb(); nproc = os.cpu_count() or 2
    return la < max(5.5, nproc - 2.5) and free_gb > 4   # leave room for the Mix ladder / daily jobs sharing the box


def n_box_slots():
    """box slots sized to free CPU and RAM, at least 1, at most 2 on this 8-core box (2 threads each; ~3 cores and 4 GB reserved for the Mix ladder)."""
    nproc = os.cpu_count() or 2; free_gb = _mem_avail_gb(); th = math_threads()
    cpu = max(1, (nproc - 3) // th); ram = max(1, int((free_gb - 4) / 2.0)) if free_gb > 6 else 1
    return int(min(2, cpu, ram))


def slots():
    """worker threads: one or two box slots (box+ waits for box_ok() before each job), REMOTE_SLOTS on the remote host"""
    s = ['box'] + ['box+'] * (n_box_slots() - 1)
    if REMOTE and not os.path.exists(os.path.join(R, 'REMOTE_DOWN')): s += [REMOTE] * REMOTE_SLOTS
    return s


def run_attempts(shas, best_sim=None):
    """If best_sim is set (a normal climb round): run seed 1 first, and only queue seeds 2 and 3 when s1 >= best_sim - screen_margin.
    A miss is recorded as error='screened' (discarded with that note; the 3-seed noise gate still applies to keeps). Start and final checks pass best_sim=None and always run 3 seeds."""
    sl = slots(); res = {}; lock = threading.Lock(); margin = screen_margin()
    if best_sim is None:
        q = [(sha, s) for sha in shas for s in SEEDS]; pending1 = set()
    else:
        q = [(sha, 1) for sha in shas]; pending1 = set(shas)

    def worker(host):
        while True:
            if host == 'box+':   # extra box slot: only while the box has room; the others drain the queue meanwhile
                while not box_ok():
                    with lock:
                        if not q and not pending1: return
                    beat(); time.sleep(30)
            with lock:
                if q:
                    sha, s = q.pop(0)
                elif pending1:
                    sha, s = None, None
                else:
                    return
            if sha is None:
                beat(); time.sleep(2); continue
            h = 'box' if host == 'box+' else host
            r = run_job(sha, s, h)
            if r.get('host_fail'): r = run_job(sha, s, 'box')
            with lock:
                res[(sha, s)] = r
                if best_sim is not None and s == 1:
                    pending1.discard(sha)
                    if 'sim' in r and not screened(r['sim'], best_sim, margin):
                        q.extend(((sha, 2), (sha, 3)))
                    elif 'sim' in r:
                        res[(sha, 2)] = res[(sha, 3)] = dict(error='screened', s1=r['sim'], best=best_sim, margin=margin)
                    else:
                        res[(sha, 2)] = res[(sha, 3)] = dict(error=r.get('error', 'seed 1 failed'))
    with ThreadPoolExecutor(len(sl)) as ex: list(ex.map(worker, sl))
    return {sha: [res[(sha, s)] for s in SEEDS] for sha in shas}


# ---------------- judge ----------------
def summarize(rs):
    sims = [r['sim'] for r in rs]; ids = sorted(rs[0]['per'])
    per = {i: float(np.mean([r['per'][i]['sim'] for r in rs])) for i in ids}
    meta = {i: (rs[0]['per'][i]['dj'], rs[0]['per'][i]['mix']) for i in ids}
    return dict(sim=float(np.mean(sims)), sims=sims, sd=float(np.std(sims, ddof=1)) if len(sims) > 1 else 0.0,
                place=float(np.mean([r['place'] for r in rs])), far=float(np.mean([r['far'] for r in rs])),
                curve=float(np.mean([r['curve'] for r in rs])),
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
    veto = []; coh = {}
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
def git_commit(src, lib, note, n):
    open(os.path.join(HC, 'candidate.py'), 'w').write(src)
    for k, v in lib.items(): open(os.path.join(HC, k), 'w').write(v)
    sh('git', 'add', 'candidate.py', 'train_lib'); sh('git', 'commit', '-q', '--allow-empty', '-m', f'attempt {n}: {note}'[:300])
    sha = sh('git', 'rev-parse', '--short=10', 'HEAD'); sh('git', 'update-ref', f'refs/attempts/{n}', sha)
    return sha


COLS = ('n', 'time', 'commit', 'sim', 's1', 's2', 's3', 'gain', 'noise', 'far', 'status', 'lines', 'idea', 'kind', 'source', 'note', 'why')


def write_tsv(row):
    new = not os.path.exists(TSV)
    with open(TSV, 'a') as f:
        if new: f.write('\t'.join(COLS) + '\n')
        f.write('\t'.join(str(row.get(k, '')).replace('\t', ' ').replace('\n', ' ') for k in COLS) + '\n')
    with open(JL, 'a') as f: f.write(json.dumps(row) + '\n')


def save_state(st):
    json.dump(st, open(STATE + '.tmp', 'w'), indent=1); os.replace(STATE + '.tmp', STATE)


def complexity_all(src, lib):
    return complexity(src) + sum(complexity(v) for v in lib.values())


def final_check(st):
    open(os.path.join(R, 'FINAL'), 'w').write(time.strftime('%c'))
    def one(a):
        tag, sha, sd = a; p = os.path.join(R, 'jobs', f'{sha}_s{sd}_fresh.json')
        if not os.path.exists(p):
            subprocess.run([sys.executable, 'worker.py', os.path.join(snapshot(sha), 'candidate.py'), str(sd), p, 'fresh', str(THREADS)], cwd=HC, check=True, timeout=JOB_TIMEOUT + 600)
        return json.load(open(p))
    jobs = [(tag, sha, sd) for tag, sha in (('baseline', st['baseline']), ('best', st['best'])) for sd in SEEDS]
    free_gb = int(open('/proc/meminfo').read().split('MemAvailable:')[1].split()[0]) / 1e6
    with ThreadPoolExecutor(6 if free_gb > 8 else 3) as ex: rs = list(ex.map(one, jobs))   # the fresh set is read here only; all six seeds in parallel so a slow best cannot eat the chain's clock
    out = {tag: summarize([r for (t, _, _), r in zip(jobs, rs) if t == tag]) for tag in ('baseline', 'best')}
    sp = json.load(open(os.path.join(HC, 'split.json')))
    c = {k: round(float(np.mean([out['best']['per'][i] - out['baseline']['per'][i] for i in v])), 3)
         for k, v in cohorts(out['baseline']['meta'], set(sp['unseen_djs'])).items()}
    ids = sorted(out['best']['per'])
    res = dict(baseline=out['baseline']['sim'], best=out['best']['sim'], gain=out['best']['sim'] - out['baseline']['sim'],
               far_baseline=out['baseline']['far'], far_best=out['best']['far'],
               jk_se=jk_se([out['best']['per'][i] - out['baseline']['per'][i] for i in ids], [out['best']['meta'][i][1] for i in ids]),
               n=len(ids), cohorts=c, best_commit=st['best'], baseline_commit=st['baseline'])
    json.dump(res, open(os.path.join(R, 'final.json'), 'w'), indent=1); log('FINAL fresh: ' + json.dumps(res))


def main():
    max_rounds = int(sys.argv[sys.argv.index('--max-rounds') + 1]) if '--max-rounds' in sys.argv else 10 ** 9
    open(os.path.join(R, 'runner.pid'), 'w').write(str(os.getpid()))
    tracked = sh('git', 'ls-files').split()
    if [k for k in tracked if not (in_scope(k) or k == '.gitignore')]:   # git reset must never be able to touch the harness
        sys.exit(f'candidate repo tracks harness files {tracked}: refusing to run')
    st = json.load(open(STATE)) if os.path.exists(STATE) else None
    if st is None:
        p = projected(); log(f'projected spend {p}')
        if p['total'] > CAP_USD: sys.exit(f'projected ${p["total"]:.2f} > cap ${CAP_USD}: refusing to launch')
        sf = json.load(open(START_FROM)) if os.path.exists(START_FROM) else None
        if sf:   # promoted start (the listener 2026-12-06): best = the full promoted tree (candidate.py + train_lib/*), baseline stays the original on record
            sh('git', 'reset', '-q', '--hard', sf['sha']); start_best = sh('git', 'rev-parse', '--short=10', 'HEAD'); base = sf['baseline']
            assert sh('git', 'cat-file', '-t', base) == 'commit'
        else:
            sh('git', 'reset', '-q', '--hard'); base = start_best = sh('git', 'rev-parse', '--short=10', 'HEAD')
        lock = LG.GraderLock(root=HC, files=LOCK_FILES, fixtures=LOCK_FIX, dirs=LOCK_DIRS)
        st = dict(start=time.time(), deadline=DEADLINE, baseline=base, best=start_best, n=0, keeps=0, llm_calls=0,
                  last_lit=0, lock_hash=lock.hash, lock_parts=lock.parts, projected=p, history=[])
        fix = open(os.path.join(R, 'FIX_COMMIT')).read().strip() if os.path.exists(os.path.join(R, 'FIX_COMMIT')) else '?'
        write_tsv(dict(n=0, time=time.strftime('%Y-%m-%d %H:%M'), commit=base, status='START',
                       note=f'fresh start (t819u/t830u/t838u): #80 target fix, render-check penalty RC_W={__import__("grader").RC_W} (pro-calibrated, data/render_calib.json), backup commit {fix}; grader hash {lock.hash[:16]}; stop {STOP_ET} ET; per-seed budget {JOB_TIMEOUT // 60} min monotonic; prior spend ${prior_spent():.2f}'))
        if sf:
            write_tsv(dict(n=0, time=time.strftime('%Y-%m-%d %H:%M'), commit=start_best, status='KEEP', note=sf['note'], why='manual promotion; re-measured below under the new budget'))
        save_state(st)
    lock = LG.GraderLock(root=HC, files=LOCK_FILES, fixtures=LOCK_FIX, dirs=LOCK_DIRS)
    if '--relock' in sys.argv:   # only for a logged runner/grader fix; every attempt after it is judged under the new hash
        why = sys.argv[sys.argv.index('--relock') + 1]
        st.setdefault('relocks', []).append(dict(t=time.time(), why=why, moved=sorted(k for k in lock.parts if lock.parts[k] != st['lock_parts'].get(k))))
        st['lock_hash'], st['lock_parts'] = lock.hash, lock.parts
        write_tsv(dict(n=st['n'], time=time.strftime('%Y-%m-%d %H:%M'), commit='-', status='RELOCK', note=why)); save_state(st)
    lock.parts = st['lock_parts']; lock.hash = st['lock_hash']
    check_remote()
    unseen = set(json.load(open(os.path.join(HC, 'split.json')))['unseen_djs'])
    ev = lambda sha: os.path.join(R, 'evals', f'{sha}.json')
    need = [x for x in dict.fromkeys([st['best'], st['baseline']]) if not os.path.exists(ev(x))]
    if need:   # best and baseline are both (re)measured under this run's grader and budget; the best's score is the ratchet's start
        got = run_attempts(need)
        for x in need:
            rs = got[x]
            if any('error' in r for r in rs): sys.exit(f'start eval of {x} failed: ' + json.dumps([r.get('error') for r in rs]))
            json.dump(summarize(rs), open(ev(x), 'w')); e = json.load(open(ev(x)))
            log(f"{'baseline' if x == st['baseline'] else 'start best'} {x} {e['sim']:.3f} seeds {[round(v, 3) for v in e['sims']]}")
            write_tsv(dict(n=0, time=time.strftime('%Y-%m-%d %H:%M'), commit=x, sim=round(e['sim'], 4), s1=round(e['sims'][0], 3), s2=round(e['sims'][1], 3), s3=round(e['sims'][2], 3), far=round(e['far'], 4),
                           status='BASELINE' if x == st['baseline'] else 'START_BEST', note=('original baseline kept on record for the final comparison' if x == st['baseline'] else 'promoted start re-measured under the new budget: the ratchet\'s current best')))
    rng = random.Random(int(time.time())); rounds = 0
    while time.time() < st['deadline'] - 600 and rounds < max_rounds:   # no round starts in the last 10 min; a late attempt's budget is truncated at the stop (run_job)
        rounds += 1
        sh('git', 'reset', '-q', '--hard', st['best'])
        if llm_allowed() and time.time() - st.get('last_lit', 0) > LIT_EVERY_H * 3600:
            try: literature_step(st)
            except Exception as e: log(f'literature step error: {e!r}'); st['last_lit'] = time.time() - LIT_EVERY_H * 3600 + 1800
            save_state(st)
        best = json.load(open(ev(st['best']))); best_src = sh('git', 'show', f"{st['best']}:candidate.py") + '\n'; best_lib = lib_files(st['best'])
        fence = LG.Fence(root=HC, watch=[('.', '.py'), ('.', '.sh'), ('.', '.json'), ('train_lib', '.py')], allowed=(),
                         quarantine=os.path.join(R, 'quarantine'))
        props = []; ok = llm_allowed()
        if not ok: log('LLM off (cap reached or NO_LLM set): parametric proposals only')
        for kind in plan_round(rng, n_proposals(), ok):
            done = False
            for _try in range(3 if kind == 'llm' else 0):   # a failed LLM call is retried with the next idea, not silently turned into a mutation
                if not llm_allowed(): break
                st['llm_calls'] = st.get('llm_calls', 0) + 1; idea = pick_idea(st['llm_calls'])
                try:
                    bsum = {k: best[k] for k in ('sim', 'sd', 'place', 'far', 'curve', 'len_tvd', 'curve_spread')}
                    src, lib, note = propose(best_src, best_lib, bsum, st['history'], idea)
                    props.append((src, lib, note, idea)); done = True; break
                except Exception as e:
                    log(f'llm proposer error: {e!r}'); st['history'].append(f'llm error {e!r}'[:200])
            if not done:
                src, note = mutate(best_src, rng); props.append((src, best_lib, note, None))
        shas, info = [], {}
        for src, lib, note, idea in props:
            st['n'] += 1; n = st['n']
            row = dict(n=n, time=time.strftime('%Y-%m-%d %H:%M'), note=note, idea=idea['id'] if idea else ('param' if note.startswith('mut') else 'free'),
                       kind=idea['kind'] if idea else ('param' if note.startswith('mut') else 'free'), source=idea['url'] if idea else '')
            bad = lint(src, lib)
            if not bad and src.strip() == best_src.strip() and all(lib.get(k, '').strip() == best_lib.get(k, '').strip() for k in set(lib) | set(best_lib)):
                bad = 'no-op proposal'
            if bad:
                row.update(status='discard', why='lint: ' + bad, commit='-'); write_tsv(row); st['history'].append(f'#{n} DISCARD lint {bad} | {note}'); continue
            sha = git_commit(src, lib, note, n)
            d = fence.diff(); viol = [k for k in d['changed'] + d['added'] + d['deleted'] if not in_scope(k)]
            diffn = sh('git', 'diff', '--name-only', st['best'], sha).split()
            if viol or [k for k in diffn if not in_scope(k)]:
                fence.revert(viol); row.update(status='discard', why=f'fence: {viol or diffn}', commit=sha); write_tsv(row)
                sh('git', 'reset', '-q', '--hard', st['best']); continue
            snapshot(sha); sh('git', 'reset', '-q', '--hard', st['best']); sh('git', 'clean', '-qfd', 'train_lib')
            shas.append(sha); info[sha] = (row, src, lib)
        save_state(st)
        if not shas: continue
        res = run_attempts(shas, best['sim']); cands = []
        for sha in shas:
            row, src, lib = info[sha]; rs = res[sha]; row['commit'] = sha; row['lines'] = complexity_all(src, lib)
            for i, r in enumerate(rs): row[f's{i + 1}'] = round(r['sim'], 3) if 'sim' in r else ('screened' if r.get('error') == 'screened' else 'ERR')
            if any(r.get('error') == 'screened' for r in rs):
                s1 = rs[0].get('sim'); row.update(status='discard', why=f"screened: s1 {None if s1 is None else round(s1, 3)} < best {round(best['sim'], 3)} - {screen_margin()}")
                write_tsv(row); st['history'].append(f"#{row['n']} DISCARD {row['why']} | {row['note']}"); continue
            if any('error' in r for r in rs):
                row.update(status='discard', why='error/timeout: ' + '; '.join(str(r.get('error'))[:150] for r in rs if 'error' in r))
                write_tsv(row); st['history'].append(f"#{row['n']} DISCARD {row['why'][:150]} | {row['note']}"); continue
            sm = summarize(rs); json.dump(sm, open(ev(sha), 'w'))
            keep, why, dd = judge(sm, best, unseen, row['lines'], complexity_all(best_src, best_lib))
            row.update(sim=round(sm['sim'], 4), far=round(sm['far'], 4), gain=dd['gain'], noise=dd['noise'], detail=dd, why=why)
            cands.append((keep, sm['sim'], sha, row))
        winners = sorted([c for c in cands if c[0]], key=lambda c: -c[1]); moved = lock.moved()
        for keep, sim, sha, row in cands:
            if keep and moved: row.update(status='discard', why='grader moved: ' + ','.join(moved[:4]))
            elif keep and sha == winners[0][2]:
                row.update(status='keep'); st['best'] = sha; st['keeps'] += 1
                sh('git', 'reset', '-q', '--hard', sha); log(f"KEEP #{row['n']} {sha} sim {sim:.3f} ({row['why']})")
            elif keep: row.update(status='discard', why='beaten by a better keep this round')
            else: row.update(status='discard')
            write_tsv(row)
            st['history'].append(f"#{row['n']} {row['status'].upper()} [{row['kind']}:{row['idea']}] sim={row.get('sim')} gain={row.get('gain')} noise={row.get('noise')} far={row.get('far')} {row['why'][:80]} | {row['note'][:150]}")
        st['history'] = st['history'][-60:]; save_state(st); write_ideas_md()
        if spent() >= CAP_USD - 1.0: log('budget: hard cap reached, stopping'); break
    sh('git', 'reset', '-q', '--hard', st['best'])
    if time.time() >= st['deadline'] or spent() >= CAP_USD - 1.0:
        final_check(st); open(os.path.join(R, 'DONE'), 'w').write(time.strftime('%c'))


if __name__ == '__main__':
    main()
