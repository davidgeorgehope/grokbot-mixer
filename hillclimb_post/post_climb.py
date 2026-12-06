#!/usr/bin/env python3
"""DJ-49 post-climb chain (the listener, t820u 2026-12-05). Run as runjob 'hc2-post' (setsid nohup); resumable: every step is idempotent and
hillclimb_post/relaunch.sh (hourly watch) restarts it if it died. Writes hillclimb_post/state/PORT.json, which Mix 14's 'ml' stage waits for.
  1 rolling port: until the runner writes results/FINAL, port its current best every 10 min (port.py, nice 10) so the stop-time port is ready.
  2 at FINAL (the runner's last round ended at the hard stop, best fixed), or HARD_PORT_ET at the latest: port that best -> PORT.json.
    The climb's best ships whatever the fresh verdict says (t820u (b): best-of-climb anyway, reported honestly).
  3 wait for results/final.json (the runner's fresh-set check, baseline vs best) until VERDICT_BY_ET; verdict -> PORT.json['verdict'].
     holds = gain >= 0 and no cohort below -max(2 jk_se, 0.5) (the climb's own cohort-veto rule)."""
import json, os, subprocess, sys, time
HC = '/workspace/mixes/hillclimb'; R = f'{HC}/results'; HERE = os.path.dirname(os.path.abspath(__file__))
ST = f'{HERE}/state'; PORTS = f'{ST}/ports'; PORT_JSON = f'{ST}/PORT.json'
HARD_PORT_ET = os.environ.get('HC_HARD_PORT_ET', '2026-12-07 02:40'); VERDICT_BY_ET = os.environ.get('HC_VERDICT_BY_ET', '2026-12-07 05:00')
ts = lambda s: time.mktime(time.strptime(s, '%Y-%m-%d %H:%M'))
log = lambda m: print(time.strftime('%a %H:%M:%S ET'), m, flush=True)


def load(p, d=None):
    try: return json.load(open(p))
    except (FileNotFoundError, json.JSONDecodeError): return d


def dump(p, o):
    json.dump(o, open(p + '.tmp', 'w'), indent=1); os.replace(p + '.tmp', p)


def port_timeout():
    """a port refits the candidate on all pro groups, i.e. about one per-seed budget: derived from budget.json, never a fixed number"""
    b = json.load(open(f'{HC}/budget.json')); r = b.get('rungs')
    return int(60 * ((max(r) if r else b['seed_budget_min']) + 15))


def write_interim(base):
    """PORT_INTERIM.json = the baseline's own port: what Mix 14's ml stage falls back to (loudly) if no final PORT.json exists by its deadline"""
    pk = port(base, base)
    if pk and not os.path.exists(f'{ST}/PORT_INTERIM.json'): dump(f'{ST}/PORT_INTERIM.json', dict(pk, interim=True, note='baseline port: nothing from the climb arrived in time'))


def port(sha, base):
    pj = f'{PORTS}/{sha}/PORT_PACK.json'
    if os.path.exists(pj): return load(pj)
    log(f'port {sha} (baseline {base})')
    rc = subprocess.run(['nice', '-n', '10', sys.executable, f'{HERE}/port.py', sha, PORTS, base], timeout=port_timeout()).returncode
    if rc: log(f'LOUD port {sha} failed rc={rc}'); return None
    return load(pj)


def verdict(F):
    if not F: return dict(status='pending', note='runner final.json (fresh check) not written yet')
    lim = -max(2 * float(F.get('jk_se') or 0), 0.5); bad = {k: v for k, v in (F.get('cohorts') or {}).items() if v < lim}
    holds = F['gain'] >= 0 and not bad
    return dict(status='holds' if holds else 'does_not_hold', baseline=F['baseline'], best=F['best'], gain=round(F['gain'], 3), jk_se=F.get('jk_se'),
                cohort_floor=round(lim, 3), vetoed_cohorts=bad, cohorts=F.get('cohorts'), n=F.get('n'), best_commit=F['best_commit'], baseline_commit=F['baseline_commit'],
                note='best == baseline (no keeps)' if F['best_commit'] == F['baseline_commit'] else ('the climb best holds up on the fresh set' if holds else
                     'the climb best did NOT hold up on the fresh set; shipping it anyway (t820u: best-of-climb, reported honestly)'))


def main():
    os.makedirs(PORTS, exist_ok=True)
    while True:
        P = load(PORT_JSON)
        if P and P.get('verdict', {}).get('status') != 'pending': log('PORT.json complete: ' + json.dumps(P['verdict'])[:400]); return 0
        st = load(f'{R}/state.json') or {}
        if not st: log('no runner state yet'); time.sleep(60); continue
        best, base = st['best'], st['baseline']; write_interim(base); final = os.path.exists(f'{R}/FINAL'); late = time.time() >= ts(HARD_PORT_ET)
        if P is None:
            if final or late:
                pk = port(best, base)
                if pk is None and best != base:
                    log(f'LOUD best {best} failed to port; porting the baseline {base} instead (reported)'); pk = port(base, base); pk and pk.update(port_note=f'best {best} failed to port')
                if pk is None: log('LOUD no port possible; Mix 14 runs on the live pack'); time.sleep(300); continue
                P = dict(pk, best=best, baseline=base, at=time.strftime('%Y-%m-%d %H:%M'), trigger='FINAL' if final else f'hard {HARD_PORT_ET} (runner had not reached FINAL)',
                         verdict=verdict(load(f'{R}/final.json')))
                dump(PORT_JSON, P); log('PORT.json written: ' + json.dumps({k: P[k] for k in ('best', 'joint_pack', 'band_eq_pack', 'trigger')})); continue
            port(best, base); time.sleep(600); continue
        F = load(f'{R}/final.json')
        if F or time.time() >= ts(VERDICT_BY_ET):
            v = verdict(F)
            if not F: v = dict(status='unknown', note=f'runner final.json missing at {VERDICT_BY_ET}: the fresh check did not finish; shipped the best unverified')
            elif F['best_commit'] != P['best']: v['note'] += f" (WARNING: final.json best {F['best_commit']} != ported {P['best']})"
            P['verdict'] = v; dump(PORT_JSON, P); log('verdict: ' + json.dumps(v)[:600]); return 0
        time.sleep(60)


if __name__ == '__main__':
    sys.exit(main())
