#!/usr/bin/env bash
# 48h hill climb status: elapsed/remaining, attempts, keeps, best vs baseline (seed spread), spend vs cap, liveness.
cd "$(dirname "$0")" && python3 - <<'PY'
import json, os, time, subprocess
R = 'results'; st = json.load(open(f'{R}/state.json')) if os.path.exists(f'{R}/state.json') else None
if not st: print('not started'); raise SystemExit
import runner as RN
ev = lambda s: json.load(open(f'{R}/evals/{s}.json')) if os.path.exists(f'{R}/evals/{s}.json') else None
b, k = ev(st['baseline']), ev(st['best'])
now = time.time(); pid = open(f'{R}/runner.pid').read().strip() if os.path.exists(f'{R}/runner.pid') else ''
alive = bool(pid) and os.path.exists(f'/proc/{pid}') and 'runner.py' in open(f'/proc/{pid}/cmdline').read()
age = (now - os.path.getmtime(f'{R}/state.json')) / 60
w = subprocess.run(['pgrep', '-fc', 'worker.py .*results/cands'], capture_output=True, text=True).stdout.strip()
fmt = lambda e: 'n/a' if not e else f"{e['sim']:.3f} (seeds {', '.join(f'{x:.2f}' for x in e['sims'])}; sd {e['sd']:.3f}; place {e['place']:.3f} curve {e['curve']:.3f})"
print(f"elapsed {(now - st['start']) / 3600:.1f}h, remaining {max(0, st['deadline'] - now) / 3600:.1f}h (stop {time.strftime('%a %b %d %I:%M %p ET', time.localtime(st['deadline']))})")
print(f"attempts {st['n']}, keeps {st['keeps']}")
print(f"baseline {st['baseline']}: {fmt(b)}\nbest     {st['best']}: {fmt(k)}")
if b and k: print(f"gain {k['sim'] - b['sim']:+.3f} pro-similarity points")
print(f"spend ${RN.spent():.2f} of ${RN.CAP_USD:.0f} cap (projected ${st['projected']['total']:.2f}; servers $0/h: box + already-owned remote)")
print(f"runner {'ALIVE pid ' + pid if alive else 'DEAD'}; state updated {age:.0f} min ago; local workers {w}; remote {'DOWN: ' + open(f'{R}/REMOTE_DOWN').read()[:120] if os.path.exists(f'{R}/REMOTE_DOWN') else 'ok'}")
print('DONE' if os.path.exists(f'{R}/DONE') else 'running' if alive else 'needs relaunch')
if b and k:   # per-DJ / seen-vs-unseen cohorts, best minus baseline (pairs >= 5)
    un = set(json.load(open('split.json'))['unseen_djs'])
    co = RN.cohorts(b['meta'], un)
    print('cohorts (baseline -> best, n pairs):', '; '.join(f"{c} {sum(b['per'][i] for i in v) / len(v):.2f}->{sum(k['per'][i] for i in v) / len(v):.2f} (n={len(v)})" for c, v in sorted(co.items())))
if os.path.exists(f'{R}/final.json'): print('FINAL fresh:', open(f'{R}/final.json').read())
if os.path.exists(f'{R}/results.tsv'):
    print('last attempts:'); [print(' ', l.rstrip()[:220]) for l in open(f'{R}/results.tsv').readlines()[-6:]]
PY
