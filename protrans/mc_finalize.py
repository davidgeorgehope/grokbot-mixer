#!/usr/bin/env python3
"""After the corpus scan: retry failed downloads once, merge, quarantine, exclusions (built INACTIVE), re-aggregate pro pass rates with MC exclusion, review pack, report doc.
usage: mc_finalize.py [--now]   (--now = do not wait for the scan to finish; for dry runs)"""
import os, sys, json, glob, time, subprocess, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(H); sys.path.insert(0, H)
import mc_dip, mc_dip_corpus as M, pro_anomaly, pro_exclusions
V = M.vids()
if '--now' not in sys.argv:
    t = time.time()
    while len(glob.glob(os.path.join(M.PARTS, '*.json'))) < len(V) and time.time() - t < 5400: time.sleep(30)
    subprocess.run(['pkill', '-f', 'mc_dip.py corpus']); time.sleep(2)
    for f in glob.glob(os.path.join(M.PARTS, '*.json')):
        if 'err' in json.load(open(f)): os.remove(f)
    for v in V:
        try: M.one(v)
        except Exception as e: print('retry ERR', v, e)
M.merge(); mix = json.load(open(mc_dip.OUT))['mixes']; ok = {k: v for k, v in mix.items() if 'err' not in v}
unscanned = sorted(set(V) - set(ok))
q = pro_anomaly.quarantine(ok); json.dump(q, open(os.path.join(H, 'results', 'quarantine.json'), 'w'), indent=1)
cnt = pro_exclusions.build()
env = dict(os.environ, AGG_MC='1')
subprocess.run([sys.executable, os.path.join(ROOT, 'he', 'aggregate.py')], env=env, capture_output=True); subprocess.run([sys.executable, os.path.join(ROOT, 'he', 'aggregate.py')], capture_output=True)
subprocess.run([sys.executable, os.path.join(ROOT, 'he', 'g1t_summary.py')], capture_output=True)
import pro_pass
before = pro_pass.rates(); b = {k: v.get('pro_fail_rate') for k, v in before.items() if not k.startswith('_')}
R = pro_pass.build_rates()
try:
    import quarantine_review; quarantine_review.main()
except Exception as e: print('review pack failed', repr(e))
S1 = json.load(open(os.path.join(ROOT, 'he', 'summary.json')))['pro']; S2 = json.load(open(os.path.join(ROOT, 'he', 'summary_mc.json')))['pro']
nd = sum(len(v['dips']) for v in ok.values()); L = ['# Pro mixes: MC dips excluded, anomalies quarantined, pro pass rates re-run (2026-11-28)', '',
  f"Scanned {len(ok)} of {len(V)} pro mixes ({len(unscanned)} could not be scanned: {', '.join(unscanned) or 'none'}). MC dips found: {nd} in {sum(1 for v in ok.values() if v['dips'])} mixes.", '',
  '## Corpus transitions dropped (blend window = t_b +-40 s; MC dip +5 s pad)', '', '| source | total | MC dip | quarantined mix | unscanned | kept |', '|---|---|---|---|---|---|']
for s, c in cnt.items(): L.append(f"| {s} | {c['total']} | {c['mc_dip']} | {c['quarantine']} | {c['unscanned']} | {c['total'] - c['mc_dip'] - c['quarantine'] - c['unscanned']} |")
L += ['', 'Exclusions are built INACTIVE (`results/mc_excluded.json` active=false) so no run in flight changes inputs. Switch on with `python3 protrans/pro_exclusions.py activate` when dl-eval-1128 is done.', '',
  '## Quarantined whole', '', f"Rule: alerts per clean hour or per 5 minutes above max(pro p95, Q3+3*IQR) of the pro mixes. Density fence {q['fence_density']}/h (median {q['median_density']}, p95 {q['p95_density']}), burst fence {q['fence_burst']}/5 min. Quarantined (detector + the listener's verdicts): {', '.join(q['quarantined']) or 'none'}. Reinstated by listener: {', '.join(q.get('reinstated', {})) or 'none'}. E2 counts toward anomaly density only below {q.get('e2_floor_lufs')} LUFS (10 dB under the E2 line). Review list with clip + PNG per mix: `docs/PRO_QUARANTINE_REVIEW_2026-11-28.md`.", '',
  '## Pro fail rate per check, before and after', '', '| check | before | after |', '|---|---|---|']
for k, r in R.items():
    if k.startswith('_') or r.get('pro_fail_rate') is None: continue
    bb = r.get('rate_before_mc_exclusion', b.get(k)); L.append(f"| {k} | {'' if bb is None else f'{100*bb:.1f}%'} | {100*r['pro_fail_rate']:.1f}% {'SUSPECT' if r['suspect'] else ''} |")
L += ['', '## Recalibration to the pro p95 (proposal; nothing changed)', '', '| metric | pro p95 before | pro p95 after MC exclusion | current limit |', '|---|---|---|---|']
for m, lim in (('E1', 6), ('E4', 8), ('N1_window', 3.83), ('energy_drop', 12.2), ('abrupt_cut', 15)):
    a1 = S1['window_metric'].get(m, {}).get('p95'); a2 = S2['window_metric'].get(m, {}).get('p95'); L.append(f'| {m} | {a1} | {a2} | {lim} |')
for k in ('step_at', 'max_pm1bar'): L.append(f"| N1 exact ({k}) | {S1['n1_exact'][k]['p95']} | {S2['n1_exact'][k]['p95']} | 3.83 |")
_tail = os.path.join(ROOT, 'protrans', 'results', 'doc_tail.md')
open(os.path.join(ROOT, 'docs', 'PRO_MC_EXCLUSION_2026-11-28.md'), 'w').write('\n'.join(L) + '\n' + (open(_tail).read() if os.path.exists(_tail) else '')); print('\n'.join(L))
