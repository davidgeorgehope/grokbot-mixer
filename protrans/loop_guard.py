"""Shared guards for every improve-and-measure loop (the listener's standing rule, 2026-12-05).

Enforced in code, not prompts:
  1. LOCK THE GRADER   hash the scoring scripts + fixtures when the loop starts; refuse a keep if the hash moved.
  2. FENCE THE SCOPE   each candidate names the files it may touch; any other diff in the watched code is
                       reverted (the changed bytes are quarantined, never lost) and the candidate is discarded.
  3. RATCHET           keep only if strictly better than the current best on the held-out metric, else discard
                       (rules.json is untouched / restored). Every attempt is appended to an UNTRACKED results
                       file: protrans/results/loop_attempts.jsonl (excluded from the git backup).
  4. NOISE             a gain must beat measured noise: leave-one-mix-out splits (and any replicate seeds) must all
                       stay positive and the mean gain must exceed K x the jackknife standard error.
  5. SIMPLER WINS      equal metric + strictly less complexity (rule keys + changed code lines) is a keep.
  6. PROS ONLY        (2026-12-05) start/judge rows pass protrans/pro_only.check_rows: no listener ratings/verdicts.
The pre-existing held-out overfit check (held-out mean may not drop, no new render fails) stays, and runs first.

rules.json is written ONLY by LoopGuard.commit_rules (tests/test_loop_guard.py lints for any other writer).
There is no git in /workspace/mixes, so "git reset" = Fence.revert()/not committing; the backup clone holds history.

Usage in a loop:
    g = LG.LoopGuard('daily'); g.start(base_rows)
    g.begin(name, allowed=())            # before running the candidate
    v = g.judge(name, trial_rules, rows) # after; v.keep / v.reason
    if v.keep: g.commit_rules(trial_rules)
"""
from __future__ import annotations
import contextlib, hashlib, json, math, os, shutil, time

HERE = os.path.dirname(os.path.abspath(__file__))
MIXES = os.path.abspath(os.path.join(HERE, '..'))
EPS = 1e-9
NOISE_K = float(os.environ.get('LOOP_NOISE_K', '1.0'))
MIN_GROUPS = 3          # fewer mixes than this -> every pair is its own group
SMALL = 4 * 1024 * 1024  # files above this are hashed by size + mtime + head/tail samples

# ---- what counts as the grader / the watched code (relative to the mixes root) ---------------------------------
GRADER_FILES = ['protrans/score.py', 'protrans/promotion_judge.py', 'protrans/admit.py', 'protrans/st_pin.py',
                'protrans/loop_guard.py', 'protrans/pro_only.py']
GRADER_FIXTURES = ['protrans/results/admitted.json']
GRADER_DIRS = [('protrans/clips', 'pro.wav'), ('src2/st', '.wav')]       # (dir, filename suffix)
WATCH_DIRS = [('protrans', '.py'), ('protrans/replica', '.py'), ('src2', '.py'), ('src', '.py'),
              ('src2_pin_n1121', '.py')]                                   # non-recursive, code only
RULES_REL = 'protrans/rules.json'


def _sha(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def file_digest(path: str) -> str:
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return 'MISSING'
    if st.st_size <= SMALL:
        with open(path, 'rb') as f:
            return _sha(f.read())
    h = hashlib.sha1(f'{st.st_size}:{st.st_mtime_ns}'.encode())
    with open(path, 'rb') as f:
        h.update(f.read(65536)); f.seek(max(0, st.st_size - 65536)); h.update(f.read(65536))
    return h.hexdigest()


def _walk(root: str, rel: str, suffix: str, recursive: bool):
    d = os.path.join(root, rel)
    if not os.path.isdir(d):
        return
    if recursive:
        for dp, dn, fn in os.walk(d):
            dn[:] = sorted(x for x in dn if x != '__pycache__')
            for n in sorted(fn):
                if n.endswith(suffix):
                    yield os.path.join(dp, n)
    else:
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n)
            if n.endswith(suffix) and os.path.isfile(p):
                yield p


def grader_parts(root=MIXES, files=None, fixtures=None, dirs=None, funcs=()) -> dict:
    files = GRADER_FILES if files is None else files
    fixtures = GRADER_FIXTURES if fixtures is None else fixtures
    dirs = GRADER_DIRS if dirs is None else dirs
    parts = {}
    for rel in list(files) + list(fixtures):
        parts[rel] = file_digest(os.path.join(root, rel))
    for rel, suffix in dirs:
        for p in _walk(root, rel, suffix, True):
            parts[os.path.relpath(p, root)] = file_digest(p)
    import inspect
    for fn in funcs:                                  # metric functions that live inside loop scripts
        parts[f'func:{fn.__module__}.{fn.__name__}'] = _sha(inspect.getsource(fn).encode())
    return parts


def parts_hash(parts: dict) -> str:
    return _sha(json.dumps(parts, sort_keys=True).encode())


class GraderMoved(RuntimeError):
    pass


class RulesMoved(RuntimeError):
    pass


class GraderLock:
    def __init__(self, **spec):
        self.spec = spec
        self.parts = grader_parts(**spec)
        self.hash = parts_hash(self.parts)

    def moved(self) -> list:
        now = grader_parts(**self.spec)
        return sorted(k for k in set(now) | set(self.parts) if now.get(k) != self.parts.get(k))

    def verify(self):
        m = self.moved()
        if m:
            raise GraderMoved('grader moved since the loop started: ' + ', '.join(m[:6]))


# ---- scope fence ------------------------------------------------------------------------------------------------
class Fence:
    """Snapshot the watched code; anything that changes outside `allowed` is reverted."""
    def __init__(self, root=MIXES, watch=None, allowed=(), quarantine=None):
        self.root = root
        self.allowed = {os.path.normpath(a) for a in allowed}
        self.quarantine = quarantine or os.path.join(root, 'protrans', 'results', 'loop_guard', 'quarantine')
        self.snap = {}
        for rel, suffix in (WATCH_DIRS if watch is None else watch):
            for p in _walk(root, rel, suffix, False):
                with open(p, 'rb') as f:
                    self.snap[os.path.relpath(p, root)] = f.read()
        self._dirs = [(rel, suffix) for rel, suffix in (WATCH_DIRS if watch is None else watch)]

    def _now(self) -> dict:
        out = {}
        for rel, suffix in self._dirs:
            for p in _walk(self.root, rel, suffix, False):
                with open(p, 'rb') as f:
                    out[os.path.relpath(p, self.root)] = f.read()
        return out

    def diff(self) -> dict:
        now = self._now()
        ch = {k for k in now if k in self.snap and now[k] != self.snap[k]}
        add = {k for k in now if k not in self.snap}
        gone = {k for k in self.snap if k not in now}
        return dict(changed=sorted(ch), added=sorted(add), deleted=sorted(gone), now=now)

    def violations(self) -> list:
        d = self.diff()
        return [k for k in d['changed'] + d['added'] + d['deleted'] if os.path.normpath(k) not in self.allowed]

    def loc_delta(self) -> int:
        """non-blank line count change over the allowed files (negative = simpler)."""
        n = 0
        now = self._now()
        for k in self.allowed:
            a = now.get(k, b'').decode('utf8', 'replace').splitlines()
            b = self.snap.get(k, b'').decode('utf8', 'replace').splitlines()
            n += sum(1 for x in a if x.strip()) - sum(1 for x in b if x.strip())
        return n

    def revert(self, bad=None) -> list:
        d = self.diff()
        bad = self.violations() if bad is None else bad
        qdir = os.path.join(self.quarantine, time.strftime('%Y%m%d-%H%M%S'))
        for k in bad:
            p = os.path.join(self.root, k)
            if k in d['now']:                                  # keep what was written, never lose it
                q = os.path.join(qdir, k); os.makedirs(os.path.dirname(q), exist_ok=True)
                with open(q, 'wb') as f:
                    f.write(d['now'][k])
            if k in self.snap:
                with open(p, 'wb') as f:
                    f.write(self.snap[k])
            elif os.path.exists(p):
                os.remove(p)
        return bad


# ---- noise gate -------------------------------------------------------------------------------------------------
def _sc(row):
    s = row['score']
    return s['score'] if isinstance(s, dict) else float(s)


def _mix(row):
    return row.get('mix') or row.get('mix_id') or (row['id'].rsplit('__', 1)[0] if row.get('id') else row.get('id'))


def paired_deltas(base_rows, cand_rows, split='test') -> list:
    B = {r['id']: r for r in base_rows if r.get('split') == split and r.get('score') and not r.get('error')}
    C = {r['id']: r for r in cand_rows if r.get('split') == split and r.get('score') and not r.get('error')}
    return [(_mix(B[i]), i, _sc(C[i]) - _sc(B[i])) for i in sorted(set(B) & set(C))]


def split_stats(deltas) -> dict | None:
    """gain, jackknife SE and leave-one-mix-out gains over (mix, id, delta) triples."""
    if not deltas:
        return None
    groups = {}
    for m, i, d in deltas:
        groups.setdefault(m, []).append(d)
    if len(groups) < MIN_GROUPS:
        groups = {i: [d] for _, i, d in deltas}
    n_items = sum(len(v) for v in groups.values())
    gain = sum(sum(v) for v in groups.values()) / n_items
    loo = []
    for g in groups:
        rest = [d for k, v in groups.items() if k != g for d in v]
        loo.append(sum(rest) / len(rest) if rest else gain)
    k = len(loo)
    mean_loo = sum(loo) / k
    se = math.sqrt((k - 1) / k * sum((x - mean_loo) ** 2 for x in loo)) if k > 1 else float('inf')
    return dict(gain=gain, se=se, loo_min=min(loo), n_groups=k, n_items=n_items)


def noise_check(replicates, split='test', k=None) -> dict:
    """replicates: list of (base_rows, cand_rows) from independent runs/seeds (>=1).
    Passes only if EVERY replicate and every leave-one-mix-out split keeps a positive gain and the mean gain
    exceeds k x max(jackknife SE, sd of replicate gains)."""
    k = NOISE_K if k is None else k
    stats = [split_stats(paired_deltas(b, c, split)) for b, c in replicates]
    if any(s is None for s in stats):
        return dict(passed=False, why='no paired held-out scores')
    gains = [s['gain'] for s in stats]
    mean_gain = sum(gains) / len(gains)
    rep_sd = (math.sqrt(sum((g - mean_gain) ** 2 for g in gains) / (len(gains) - 1)) if len(gains) > 1 else 0.0)
    se = max(max(s['se'] for s in stats), rep_sd)
    loo_min = min(s['loo_min'] for s in stats)
    why = []
    if min(gains) <= EPS:
        why.append(f'a seed/replicate shows no gain (min {min(gains):+.3f})')
    if min(gains) > EPS and loo_min <= EPS:
        why.append(f'one mix carries the gain (leave-one-mix-out min {loo_min:+.3f})')
    if mean_gain <= k * se:
        why.append(f'gain {mean_gain:+.3f} within noise (k*SE = {k * se:.3f})')
    return dict(passed=not why, gain=round(mean_gain, 4), noise=round(se, 4), loo_min=round(loo_min, 4),
                n_replicates=len(replicates), n_groups=stats[0]['n_groups'], why='; '.join(why))


def size_workers(cap=4, per_worker_mb=2500, reserve_mb=3000) -> int:
    """W = clamp((MemAvailable - reserve) / per_worker, 1, cap); size conservatively against live free RAM."""
    avail = 0
    for line in open('/proc/meminfo'):
        if line.startswith('MemAvailable'):
            avail = int(line.split()[1]) // 1024
    return max(1, min(cap, (avail - reserve_mb) // per_worker_mb))


# ---- the guard --------------------------------------------------------------------------------------------------
class Verdict:
    def __init__(self, keep, reason, **kw):
        self.keep, self.reason, self.info = bool(keep), reason, kw

    def __repr__(self):
        return f'Verdict(keep={self.keep}, {self.reason!r})'


def rules_complexity(rules) -> int:
    return len([k for k in (rules or {}) if k != 'note'])


def _default_summarize(rows):
    sys_path = HERE
    import sys
    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    import run_admitted_tune as T
    return T.summarize(rows)


class LoopGuard:
    def __init__(self, family, root=MIXES, summarize=None, cumulative=True, log_path=None, rules_path=None,
                 grader_funcs=None, **grader_spec):
        self.family, self.root, self.cumulative = family, root, cumulative
        self.summarize = summarize or _default_summarize
        self.rules_path = rules_path or os.path.join(root, RULES_REL)
        self.log_path = log_path or os.path.join(root, 'protrans', 'results', 'loop_attempts.jsonl')
        if grader_funcs is None and summarize is None:
            import sys
            sys.path.insert(0, HERE)
            import run_admitted_tune as T
            grader_funcs = [T.summarize]
        self.lock = GraderLock(root=root, funcs=tuple(grader_funcs or ()), **grader_spec)
        self.rules_sha = file_digest(self.rules_path)
        self.best_rows = self.best_sum = None
        self.best_complexity = 0
        self._fences = {}
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)

    # -- baseline / best
    def start(self, base_rows, base_rules=None, base_sum=None):
        import pro_only  # 6. PROS ONLY: a listener label in the rows a loop learns from raises NonProLabel
        pro_only.check_rows(base_rows, f'loop_guard[{self.family}].start')
        self.best_rows = base_rows
        self.best_sum = base_sum or self.summarize(base_rows)
        self.best_complexity = rules_complexity(base_rules if base_rules is not None else self._load_rules())
        self._log(dict(event='start', name='baseline', metric=self.best_sum.get('test_mean'), decision='baseline',
                       note=f'grader {self.lock.hash[:10]}, rules {self.rules_sha[:10]}'))
        return self

    def _load_rules(self):
        try:
            return json.load(open(self.rules_path))
        except Exception:
            return {}

    # -- fence
    def begin(self, name, allowed=()):
        self._fences[name] = Fence(self.root, allowed=allowed)

    def _candidate_id(self, rules, fence):
        return _sha((json.dumps(rules, sort_keys=True, default=str) + self.lock.hash +
                     _sha(b''.join(fence.snap[k] for k in sorted(fence.snap)) if fence else b'')).encode())[:12]

    # -- the decision
    def judge(self, name, rules, rows, summary=None, replicates=None, complexity=None, custom=None, note=''):
        """custom=(ok, why): a different explicit judge (e.g. promotion listening judge). The grader lock and the
        fence still apply; the ratchet/noise rules are replaced by it and the best is never advanced."""
        import pro_only
        pro_only.check_rows(rows, f'loop_guard[{self.family}].judge:{name}')
        fence = self._fences.pop(name, None)
        sm = summary or self.summarize(rows)
        best = self.best_sum or {}
        cid = self._candidate_id(rules, fence)
        v = self._decide(name, rules, rows, sm, best, fence, replicates, complexity, custom)
        if v.keep and not custom and self.cumulative:
            self.best_rows, self.best_sum = rows, sm
            self.best_complexity = complexity if complexity is not None else rules_complexity(rules)
        self._log(dict(event='attempt', name=name, commit=cid, metric=sm.get('test_mean'),
                       best=best.get('test_mean'), train=sm.get('train_mean'), n_fail=sm.get('n_fail'),
                       decision='keep' if v.keep else 'discard', note=(note + ' ' + v.reason).strip(), **v.info))
        return v

    def _decide(self, name, rules, rows, sm, best, fence, replicates, complexity, custom) -> Verdict:
        moved = self.lock.moved()
        if moved:                       # refuse; never auto-revert a grader change (it may be a legit repair: re-run the loop)
            return Verdict(False, 'grader moved: ' + ', '.join(moved[:4]), scope=[], grader_moved=moved)
        if fence:
            bad = fence.violations()
            if bad:
                fence.revert(bad)
                return Verdict(False, 'out-of-scope diff reverted: ' + ', '.join(bad[:4]), scope=bad)
        if custom is not None:
            return Verdict(bool(custom[0]), 'custom judge: ' + str(custom[1]))
        t, bt = sm.get('test_mean'), best.get('test_mean')
        if t is None or bt is None:
            return Verdict(False, 'no held-out scores')
        # existing held-out overfit check, unchanged in spirit: held-out may not drop, no new render fails
        if t + EPS < bt or sm.get('n_fail', 0) > best.get('n_fail', 0):
            return Verdict(False, f'overfit/regression: held-out {bt} -> {t}, fails {best.get("n_fail")} -> {sm.get("n_fail")}')
        cplx = complexity if complexity is not None else rules_complexity(rules) + (fence.loc_delta() if fence else 0)
        if t > bt + EPS:                                                   # ratchet: strictly better ...
            nc = noise_check(replicates or [(self.best_rows or [], rows)])  # ... and beats the noise
            if not nc['passed']:
                return Verdict(False, 'gain not beyond noise: ' + nc['why'], noise=nc)
            return Verdict(True, f'strictly better {bt} -> {t}, beats noise (gain {nc["gain"]}, noise {nc["noise"]})', noise=nc)
        # equal metric: simpler wins
        if (sm.get('train_mean') or -1e9) + EPS >= (best.get('train_mean') or -1e9) and cplx < self.best_complexity:
            return Verdict(True, f'equal held-out {t}, simpler ({self.best_complexity} -> {cplx})')
        return Verdict(False, f'not strictly better (held-out {bt} -> {t}) and not simpler')

    # -- the only writer of rules.json
    def commit_rules(self, rules, replay=False, reason=''):
        self.lock.verify()
        if not replay:
            cur = file_digest(self.rules_path)
            if cur != self.rules_sha:
                raise RulesMoved(f'rules.json changed under this loop ({self.rules_sha[:8]} -> {cur[:8]}); refusing to overwrite')
        tmp = self.rules_path + f'.tmp{os.getpid()}'
        with open(tmp, 'w') as f:
            json.dump(rules, f, indent=2)
        os.replace(tmp, self.rules_path)
        self.rules_sha = file_digest(self.rules_path)
        self._log(dict(event='commit_rules', name=reason or 'commit', decision='keep',
                       note=('replay of already-ratcheted decisions' if replay else 'ratchet keep'), rules_sha=self.rules_sha[:10]))

    def finish(self):
        self.lock.verify()

    def _log(self, row):
        row = dict(ts=time.strftime('%Y-%m-%d %H:%M:%S %Z'), family=self.family, grader=self.lock.hash[:10], **row)
        with open(self.log_path, 'a') as f:
            f.write(json.dumps(row, default=str) + '\n')
