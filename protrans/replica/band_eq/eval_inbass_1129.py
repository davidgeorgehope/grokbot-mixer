#!/usr/bin/env python3
"""BAND_EQ v4 + incoming-bass-timed outgoing cut (2026-11-29).

Renders the new timing (pack_v4, default + joint) at 16 and 32 bars on dev27 and fresh18.
Off arms are reused (code only changes when BAND_EQ is on). 32-bar windows keep the same
exit/cue and stretch length to 32, same as x32_arm.py.
"""
from __future__ import annotations
import json, os, sys, copy, time, traceback
sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans']
import measure_sx_1128 as SX
M = SX.M
OUT = '/workspace/mixes/protrans/replica/joint_work'
KEEP = '/workspace/mixes/protrans/replica/band_eq/ab_src_inbass'
PK = '/workspace/mixes/protrans/replica/band_eq/pack_v4'
BEQ = {'BAND_EQ': 1, 'BAND_EQ_PACK': PK}
os.makedirs(KEEP, exist_ok=True)
os.makedirs(OUT, exist_ok=True)


def _keep(prefix):
    os.system(f'cp /tmp/protrans_bench/{prefix}* {KEEP}/ 2>/dev/null')


def _stretch(win, X=32):
    w = list(win)
    w[4] = X
    return w


def _write(name, picks, summ, rows):
    path = f'{OUT}/measure_dev27_{name}.json'
    json.dump(dict(picks=picks, summary=summ, rows=rows), open(path, 'w'), indent=1, default=str)
    print('WROTE', path, json.dumps(summ), flush=True)
    return path


def dev16(name, delta, only_n=None):
    """Current default-length placements (mostly 16-bar), new BAND_EQ timing."""
    pairs = list(M.DEV_PAIRS)
    if only_n:
        pairs = pairs[:int(only_n)]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(int(os.environ.get('PFW', 2))) as ex:
        picks = dict(ex.map(SX._pick, [(p, i, delta) for i, p in enumerate(pairs)]))
    ok = {k: v for k, v in picks.items() if 'error' not in v}
    print('picks', name, len(ok), 'errors', {k: v['error'] for k, v in picks.items() if 'error' in v}, flush=True)
    M.W = OUT
    summ, rows = M.run_arm(name, delta, [p for p in pairs if p['id'] in ok], ok)
    _write(name, picks, summ, rows)
    _keep(f'n28{name[:6]}')
    return summ


def dev32(name, delta, src_picks, only_n=None):
    """Same exit/cue as src_picks, length stretched to 32. rg cleared so BAND_EQ_PICK is not a stale 16-bar record."""
    picks = {}
    for i, p in src_picks.items():
        if 'error' in p:
            continue
        w = list(p['win']); assert w[0] == 'n', w
        picks[i] = dict(fam=p.get('fam'), win=_stretch(w, 32), rg=None)
    pairs = [p for p in M.DEV_PAIRS if p['id'] in picks]
    if only_n:
        keep = {p['id'] for p in M.DEV_PAIRS[:int(only_n)]}
        picks = {k: v for k, v in picks.items() if k in keep}
        pairs = [p for p in pairs if p['id'] in picks]
    M.W = OUT
    summ, rows = M.run_arm(name, delta, pairs, picks)
    _write(name, picks, summ, rows)
    _keep(f'n28{name[:6]}')
    return summ


def _fresh_recs():
    import eval_gate as EG
    only = os.environ.get('ONLY') or ','.join(
        p['id'] for p in json.load(open('/workspace/mixes/protrans/replica/nightly_1126_work/picker_1126_fresh.json'))['per_pair']
    )
    want = set(only.split(','))
    return [r for r in EG.pairs() if r['id'] in want]


def _fresh_picks_from_jsonl(path):
    picks = {}
    for line in open(path):
        r = json.loads(line)
        if r.get('error') or 'win' not in r:
            continue
        picks[r['id']] = dict(id=r['id'], win=r['win'], a=None, b=None)
    return picks


def fresh_arm(name, delta, wins, stretch=None, only_n=None):
    """Render fresh18 at given windows (optionally stretched). Scores hard checks + fade/swap error like eval_gate."""
    import paths, recreate, hardcheck as HC, eval_gate as EG
    recs = {r['id']: r for r in _fresh_recs()}
    jobs = []
    for i, (pid, pk) in enumerate(sorted(wins.items())):
        if pid not in recs:
            continue
        w = _stretch(pk['win'], stretch) if stretch else list(pk['win'])
        jobs.append((recs[pid], w, delta, f'f{name[:8]}_{i}'))
    if only_n:
        jobs = jobs[:int(only_n)]
    rows = []
    from concurrent.futures import ProcessPoolExecutor, as_completed

    def one(job):
        rec, win, delta, tag = job
        env_back = {}
        try:
            os.environ['RIDEGATE_WIN'] = json.dumps(win)
            os.environ.pop('BAND_EQ_PICK', None)  # never reuse a stale 16-bar joint record
            for k, v in delta.items():
                env_back[k] = os.environ.get(k)
                os.environ[k] = str(v)
            rules = recreate.load_rules(); rules['HARD_FALLBACK'] = 0; rules.update(delta)
            info = recreate.recreate(rec['a'], rec['b'], rec['sa'], rec['sb'], hint_a_played_sec=rec['hint'], rules=rules, tag=tag)
            os.chdir(paths.SRC2)
            hc = HC.check(info['meta_path'])
            od = HC.ours_decisions(info['meta_path'], info['win'])
            row = dict(id=rec['id'], src=rec['src'], fam=info['fam'], win=info['win'], hard=hc,
                       ours={k: v for k, v in od.items() if not k.startswith('curve')},
                       fade_err=HC.fade_err(od, rec['pro']['curve_a'], rec['pro']['curve_b']),
                       meta=info['meta_path'], mp3=info.get('ours'),
                       err=dict(exit=abs(od['out_bar'] - rec['pro']['out_bar']),
                                cue=abs(od['in_bar'] - rec['pro']['in_bar']),
                                overlap=None if od['overlap'] is None or rec['pro']['overlap'] is None else abs(od['overlap'] - rec['pro']['overlap']),
                                swap=None if od['swap_after_entry'] is None or rec['pro']['swap_after_entry'] is None else abs(od['swap_after_entry'] - rec['pro']['swap_after_entry'])))
            if rec['pro_clip']:
                import score
                sc = score.score(rec['pro_clip'], info['ours'], src_a=rec['sa'], src_b=rec['sb'], use_demucs=False, cache=paths.CACHE)
                row['v2'] = sc['score']
        except Exception as ex:
            row = dict(id=rec['id'], error=f'{type(ex).__name__}: {ex}'[-300:], tb=traceback.format_exc()[-400:])
        finally:
            os.environ.pop('RIDEGATE_WIN', None)
            os.environ.pop('BAND_EQ_PICK', None)
            for k, old in env_back.items():
                if old is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old
        return row

    # Process pool: each worker needs a fresh env; run sequentially-per-worker via executor
    W = int(os.environ.get('WORKERS', os.environ.get('PFW', 2)))
    with ProcessPoolExecutor(max_workers=W) as ex:
        futs = [ex.submit(_fresh_worker, job) for job in jobs]
        for fut in as_completed(futs):
            row = fut.result(); rows.append(row)
            if row.get('error'):
                print('FRESH ERR', name, row['id'], row['error'], flush=True)
            else:
                print('FRESH', name, row['id'], row.get('win'), 'hard', 'FAIL' if row['hard']['hard_fail'] else 'ok',
                      'pump', (row['hard'] or {}).get('pump_db'), 'fade', row.get('fade_err'), flush=True)
    ok = [r for r in rows if 'error' not in r]
    def m(xs):
        xs = [x for x in xs if x is not None]
        return None if not xs else round(float(sum(xs) / len(xs)), 2)
    summ = dict(name=name, n=len(ok), err=len(rows) - len(ok),
                fade_err=m([r.get('fade_err') for r in ok]),
                swap_err=m([r.get('err', {}).get('swap') for r in ok]),
                v2=m([r.get('v2') for r in ok]),
                hf=sum(1 for r in ok if r['hard']['hard_fail']),
                pump=sum(1 for r in ok if r['hard']['pumping']),
                hole=sum(1 for r in ok if r['hard'].get('bass_hole')),
                hf_ids=[r['id'] for r in ok if r['hard']['hard_fail']],
                pump_ids=[r['id'] for r in ok if r['hard']['pumping']])
    path = f'{OUT}/measure_fresh18_{name}.json'
    json.dump(dict(summary=summ, rows=rows), open(path, 'w'), indent=1, default=str)
    print('WROTE', path, json.dumps(summ), flush=True)
    _keep(f'f{name[:8]}')
    return summ


def _fresh_worker(job):
    """Child process: set env, render one fresh pair."""
    rec, win, delta, tag = job
    import os, json, traceback, sys
    sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans']
    import paths, recreate, hardcheck as HC
    os.environ['RIDEGATE_WIN'] = json.dumps(win)
    os.environ.pop('BAND_EQ_PICK', None)
    for k, v in delta.items():
        os.environ[k] = str(v)
    try:
        rules = recreate.load_rules(); rules['HARD_FALLBACK'] = 0; rules.update(delta)
        info = recreate.recreate(rec['a'], rec['b'], rec['sa'], rec['sb'], hint_a_played_sec=rec['hint'], rules=rules, tag=tag)
        os.chdir(paths.SRC2)
        hc = HC.check(info['meta_path'])
        od = HC.ours_decisions(info['meta_path'], info['win'])
        row = dict(id=rec['id'], src=rec['src'], fam=info['fam'], win=info['win'], hard=hc,
                   ours={k: v for k, v in od.items() if not k.startswith('curve')},
                   fade_err=HC.fade_err(od, rec['pro']['curve_a'], rec['pro']['curve_b']),
                   meta=info['meta_path'], mp3=info.get('ours'))
        p = rec['pro']
        row['err'] = dict(exit=abs(od['out_bar'] - p['out_bar']), cue=abs(od['in_bar'] - p['in_bar']),
                          overlap=None if od['overlap'] is None or p['overlap'] is None else abs(od['overlap'] - p['overlap']),
                          swap=None if od['swap_after_entry'] is None or p['swap_after_entry'] is None else abs(od['swap_after_entry'] - p['swap_after_entry']))
        if rec.get('pro_clip'):
            import score
            sc = score.score(rec['pro_clip'], info['ours'], src_a=rec['sa'], src_b=rec['sb'], use_demucs=False, cache=paths.CACHE)
            row['v2'] = sc['score']
        return row
    except Exception as ex:
        return dict(id=rec['id'], error=f'{type(ex).__name__}: {ex}'[-300:], tb=traceback.format_exc()[-400:])


def pair_fresh(a_name, b_name):
    A = json.load(open(f'{OUT}/measure_fresh18_{a_name}.json'))
    B = json.load(open(f'{OUT}/measure_fresh18_{b_name}.json'))
    ra, rb = ({r['id']: r for r in D['rows'] if 'error' not in r} for D in (A, B))
    ids = sorted(set(ra) & set(rb))
    def flag(get):
        fa, fb = {i for i in ids if get(ra[i])}, {i for i in ids if get(rb[i])}
        return dict(a=len(fa), b=len(fb), fixed=sorted(fa - fb), new=sorted(fb - fa))
    fade = [(ra[i].get('fade_err'), rb[i].get('fade_err')) for i in ids if ra[i].get('fade_err') is not None and rb[i].get('fade_err') is not None]
    swap = [(ra[i].get('err', {}).get('swap'), rb[i].get('err', {}).get('swap')) for i in ids
            if ra[i].get('err', {}).get('swap') is not None and rb[i].get('err', {}).get('swap') is not None]
    out = dict(n=len(ids),
               fade_err=dict(n=len(fade), a=round(sum(x for x, _ in fade) / len(fade), 2) if fade else None,
                             b=round(sum(y for _, y in fade) / len(fade), 2) if fade else None,
                             better=sum(y < x - 0.25 for x, y in fade), worse=sum(y > x + 0.25 for x, y in fade)),
               swap_err=dict(n=len(swap), a=round(sum(x for x, _ in swap) / len(swap), 2) if swap else None,
                             b=round(sum(y for _, y in swap) / len(swap), 2) if swap else None,
                             better=sum(y < x - 0.25 for x, y in swap), worse=sum(y > x + 0.25 for x, y in swap)),
               hard=flag(lambda r: r['hard']['hard_fail']),
               pump=flag(lambda r: r['hard']['pumping']))
    json.dump(out, open(f'/workspace/mixes/protrans/replica/band_eq/paired_fresh_{a_name}_{b_name}.json', 'w'), indent=1)
    print('FRESH PAIR', a_name, b_name, json.dumps(out), flush=True)
    return out


def smoke():
    print('SMOKE dev16 one pair', flush=True)
    dev16('sm16ib', BEQ, only_n=1)
    print('SMOKE dev32 one pair', flush=True)
    b0 = json.load(open(f'{OUT}/measure_dev27_sx_b0.json'))['picks']
    dev32('sm32ib', BEQ, b0, only_n=1)
    print('SMOKE OK', flush=True)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if mode == 'smoke':
        smoke(); return
    b0 = json.load(open(f'{OUT}/measure_dev27_sx_b0.json'))['picks']
    j0 = json.load(open(f'{OUT}/measure_dev27_sx_j0b.json'))['picks']
    if mode in ('all', 'dev16'):
        dev16('d16v4ib', BEQ)
        dev16('j16v4ib', dict(BEQ, JOINT_PICKER=1))
    if mode in ('all', 'dev32'):
        dev32('z32v4ib', BEQ, b0)
        dev32('z32joff', {'JOINT_PICKER': 1}, j0)
        dev32('z32j4ib', dict(BEQ, JOINT_PICKER=1), j0)
    if mode in ('all', 'fresh16', 'fresh'):
        os.environ.setdefault('EXTRA_SRC', '/tmp/ridegate_fresh_src')
        # reuse off from n1128f if present; still render the on arms
        w_d = _fresh_picks_from_jsonl('/workspace/mixes/protrans/replica/gate_ckpt/n1128f_beq0.jsonl')
        w_j = _fresh_picks_from_jsonl('/workspace/mixes/protrans/replica/gate_ckpt/n1128f_beqj0.jsonl')
        if mode != 'fresh16':
            pass
        fresh_arm('d16off', {}, w_d)          # re-render off so scores are from the same scorer (cheap vs stale path mix)
        fresh_arm('d16v4ib', BEQ, w_d)
        fresh_arm('j16off', {'JOINT_PICKER': 1}, w_j)
        fresh_arm('j16v4ib', dict(BEQ, JOINT_PICKER=1), w_j)
        pair_fresh('d16off', 'd16v4ib')
        pair_fresh('j16off', 'j16v4ib')
    if mode in ('all', 'fresh32', 'fresh'):
        os.environ.setdefault('EXTRA_SRC', '/tmp/ridegate_fresh_src')
        w_d = _fresh_picks_from_jsonl('/workspace/mixes/protrans/replica/gate_ckpt/n1128f_beq0.jsonl')
        w_j = _fresh_picks_from_jsonl('/workspace/mixes/protrans/replica/gate_ckpt/n1128f_beqj0.jsonl')
        fresh_arm('d32off', {}, w_d, stretch=32)
        fresh_arm('d32v4ib', BEQ, w_d, stretch=32)
        fresh_arm('j32off', {'JOINT_PICKER': 1}, w_j, stretch=32)
        fresh_arm('j32v4ib', dict(BEQ, JOINT_PICKER=1), w_j, stretch=32)
        pair_fresh('d32off', 'd32v4ib')
        pair_fresh('j32off', 'j32v4ib')
    print('ALLDONE', flush=True)


if __name__ == '__main__':
    main()
