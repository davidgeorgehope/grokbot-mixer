#!/usr/bin/env python3
"""Render + hard-check eval of JOINT_V24LB (joint_pack_v24lb) vs the current default.

Current default: BAND_EQ pack_v4 + incoming-bass-timed cut, issue #51 guardrails
(no 3 dB/bar or 3 dB/beat fader cap). JOINT_V24LB stays off by default; this script
turns it on only for the v24lb arm.

  python3 eval_v24lb_1129.py oof     # decision-level out-of-fold dev27 (no render)
  python3 eval_v24lb_1129.py smoke   # 1 dev + 1 fresh render
  python3 eval_v24lb_1129.py all     # oof (if needed) + dev27 + fresh18 renders

Workers: PFW (default 2). Cleans temporary wav/mp3 after scoring; keeps compact JSON only.
"""
from __future__ import annotations
import collections, glob, json, os, shutil, sys, time, traceback
sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans']
import measure_sx_1128 as SX
M = SX.M
OUT = '/workspace/mixes/protrans/replica/joint_work_v24'
os.makedirs(OUT, exist_ok=True)
DELTA = {'JOINT_PICKER': 1, 'JOINT_V24LB': 1, 'BAND_EQ': 1, 'HARD_FALLBACK': 0}
AUDIO_EXT = ('.wav', '.mp3', '.flac', '.m4a', '.ogg', '.npy')


def _scrub(*patterns):
    n = 0
    for pat in patterns:
        for fp in glob.glob(pat):
            try:
                if os.path.isdir(fp):
                    shutil.rmtree(fp, ignore_errors=True)
                else:
                    os.remove(fp)
                n += 1
            except OSError:
                pass
    return n


def _scrub_tag(tag):
    return _scrub(f'/tmp/protrans_bench/{tag}*', f'/tmp/protrans_work/{tag}*')


def _bucket(x):
    x = int(x or 16)
    return 8 if x <= 11 else 16 if x <= 23 else 32


def _len_mix(wins):
    c = collections.Counter(_bucket(w[4]) for w in wins if w)
    n = sum(c.values()) or 1
    return {str(k): round(c[k] / n, 3) for k in (8, 16, 32)}, {str(k): c[k] for k in (8, 16, 32)}


def _eval_one(args):
    """Render one pair, score it, then delete the audio."""
    p, pick_info, env_delta, tag, idx = args
    import st_pin
    os.environ['PROTRANS_SRC2'] = st_pin.ensure_shadow()
    import paths, recreate, score, score_v2 as S2, hardcheck as HC, blend_diag as BD, blend_bench as BB, lows_hole as LH
    from engine import BS
    os.chdir(paths.SRC2)
    BB.SCR = '/tmp/protrans_bench'
    os.makedirs(BB.SCR, exist_ok=True)
    os.environ['RIDEGATE_WIN'] = json.dumps(list(pick_info['win']))
    _m = (pick_info.get('rg') or {}).get('band_eq_by_win') or {}
    key = json.dumps([int(v) if isinstance(v, (int, float)) else v for v in pick_info['win']])
    rec = _m.get(key)
    if rec:
        os.environ['BAND_EQ_PICK'] = json.dumps({f"{p['a']['yt']}>{p['b']['yt']}": rec})
    else:
        os.environ.pop('BAND_EQ_PICK', None)
    rules = recreate.load_rules(); rules['HARD_FALLBACK'] = 0; rules.update(env_delta)
    env = recreate.apply_rules(rules)
    t_tag = f'{tag}_{idx}'
    try:
        c = dict(fam=pick_info.get('fam') or 'ridegate_live', win=pick_info['win'], env=env)
        dk, meta = BB.render(c, p['a']['yt'], p['b']['yt'], t_tag)
        ours = f'{BB.SCR}/{t_tag}.mp3'
        meta_p = f'{BB.SCR}/{t_tag}_meta.json'
        json.dump(meta, open(meta_p, 'w'), default=str)
        v1 = score.score(p['pro_clip'], ours, src_a=p['sa'], src_b=p['sb'], use_demucs=False, cache=paths.CACHE)
        v2 = S2.score_v2(p['pro_clip'], ours, p['sa'], p['sb'], v1=v1, use_demucs=False, cache=paths.CACHE)
        hc = HC.check(meta_p)
        t = meta['trans'][0]
        s0, A, B = BD.crop_decks(meta, 0)
        n = int(round(len(A) / BS))
        s, e = max(0, int(float(t['start_bar']) - s0)), min(n, int(float(t['end_bar']) - s0))
        hole = LH.measure_sumlo(A, B, n, BS, s, e)
        bass = None
        try:
            bass = ((v1.get('breakdown') or {}).get('stems') or {}).get('bass')
        except Exception:
            bass = None
        out = dict(id=p['id'], v1=float(v1['score']), v2=float(v2['official_v2']),
                   bass_stem=None if bass is None else float(bass),
                   hc=dict(hard_fail=bool(hc.get('hard_fail')), beat_clash=bool(hc.get('beat_clash')),
                           bass_hole=bool(hc.get('bass_hole')), pumping=bool(hc.get('pumping')),
                           pump_db=hc.get('pump_db'), lows_dip_db=hc.get('lows_dip_db')),
                   lows_hole=hole['lows_hole'], lows_hole_flag=bool(hole['lows_hole_flag']),
                   se=[float(t['start_bar']), float(t['end_bar'])],
                   fam=pick_info.get('fam'), win=list(pick_info['win']), X=int(pick_info['win'][4]))
    except Exception as ex:
        out = dict(id=p['id'], error=f'{type(ex).__name__}: {ex}'[-300:], tb=traceback.format_exc()[-400:])
    finally:
        _scrub_tag(t_tag)
    return out


def _summarize(name, rows, t0, wins=None):
    ok = [r for r in rows if 'error' not in r]
    def m(xs):
        return None if not xs else round(float(sum(xs) / len(xs)), 2)
    mix, counts = _len_mix(wins or [r.get('win') for r in ok])
    return dict(
        name=name, n=len(ok), err=len(rows) - len(ok), sec=round(time.time() - t0, 1),
        v1=m([r['v1'] for r in ok if r.get('v1') is not None]),
        v2=m([r['v2'] for r in ok if r.get('v2') is not None]),
        bass_stem=m([r['bass_stem'] for r in ok if r.get('bass_stem') is not None]),
        fade_err=m([r['fade_err'] for r in ok if r.get('fade_err') is not None]),
        hf=sum(1 for r in ok if (r.get('hc') or r.get('hard') or {}).get('hard_fail')),
        clash=sum(1 for r in ok if (r.get('hc') or r.get('hard') or {}).get('beat_clash')),
        hole=sum(1 for r in ok if (r.get('hc') or r.get('hard') or {}).get('bass_hole')),
        pump=sum(1 for r in ok if (r.get('hc') or r.get('hard') or {}).get('pumping')),
        lows_hole_flags=sum(1 for r in ok if r.get('lows_hole_flag')),
        hf_ids=[r['id'] for r in ok if (r.get('hc') or r.get('hard') or {}).get('hard_fail')],
        pump_ids=[r['id'] for r in ok if (r.get('hc') or r.get('hard') or {}).get('pumping')],
        hole_ids=[r['id'] for r in ok if r.get('lows_hole_flag') or (r.get('hc') or r.get('hard') or {}).get('bass_hole')],
        len_mix=mix, len_counts=counts,
    )


def _write(name, picks, summ, rows):
    path = os.path.join(OUT, f'measure_{name}.json')
    json.dump(dict(picks=picks, summary=summ, rows=rows), open(path, 'w'), indent=1, default=str)
    print('WROTE', path, json.dumps(summ), flush=True)
    return path


def _workers():
    return int(os.environ.get('PFW') or os.environ.get('WORKERS') or 2)


def pick_dev(delta, only_n=None):
    pairs = list(M.DEV_PAIRS)
    if only_n:
        pairs = pairs[:int(only_n)]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(_workers()) as ex:
        picks = dict(ex.map(SX._pick, [(p, i, delta) for i, p in enumerate(pairs)]))
    ok = {k: v for k, v in picks.items() if 'error' not in v}
    print('picks', len(ok), 'errors', {k: v['error'] for k, v in picks.items() if 'error' in v}, flush=True)
    return pairs, picks, ok


def render_dev(name, delta, only_n=None):
    pairs, picks, ok = pick_dev(delta, only_n)
    tasks = [(p, ok[p['id']], delta, f'v24lb_{name}', i)
             for i, p in enumerate(pairs) if p['id'] in ok]
    t0 = time.time()
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(_workers()) as ex:
        rows = list(ex.map(_eval_one, tasks))
    wins = [ok[r['id']]['win'] for r in rows if r['id'] in ok and 'error' not in r]
    summ = _summarize(name, rows, t0, wins)
    _write(name, picks, summ, rows)
    _scrub('/tmp/protrans_bench/v24lb_*', '/tmp/protrans_bench/sx27_*')
    return summ


def _fresh_recs():
    import eval_gate as EG
    path = '/workspace/mixes/protrans/replica/gate_ckpt/n1127f_joint_r1fix.jsonl'
    want = [json.loads(l)['id'] for l in open(path) if l.strip()]
    recs = [r for r in EG.pairs() if r['id'] in set(want)]
    miss = EG.missing_ids(want, recs)
    if miss:
        raise SystemExit(f'fresh18: {len(miss)} official id(s) not in eval_gate.pairs(): {miss[:8]} '
                         f'(issue #47: source audio lookup). Refusing to run with n=0.')
    return recs


def _fresh_eval_one(job):
    rec, win, delta, tag, rg = job
    import st_pin, paths, recreate, hardcheck as HC
    os.environ['PROTRANS_SRC2'] = st_pin.ensure_shadow()
    os.environ['RIDEGATE_WIN'] = json.dumps(win)
    _m = (rg or {}).get('band_eq_by_win') or {}
    key = json.dumps([int(v) if isinstance(v, (int, float)) else v for v in win])
    rec_beq = _m.get(key)
    if rec_beq:
        os.environ['BAND_EQ_PICK'] = json.dumps({f"{rec['a']}>{rec['b']}": rec_beq})
    else:
        os.environ.pop('BAND_EQ_PICK', None)
    try:
        rules = recreate.load_rules(); rules['HARD_FALLBACK'] = 0; rules.update(delta)
        info = recreate.recreate(rec['a'], rec['b'], rec['sa'], rec['sb'],
                                 hint_a_played_sec=rec['hint'], rules=rules, tag=tag)
        os.chdir(paths.SRC2)
        hc = HC.check(info['meta_path'])
        od = HC.ours_decisions(info['meta_path'], info['win'])
        row = dict(id=rec['id'], fam=info['fam'], win=info['win'], X=int(info['win'][4]),
                   hard=hc, fade_err=HC.fade_err(od, rec['pro']['curve_a'], rec['pro']['curve_b']),
                   err=dict(exit=abs(od['out_bar'] - rec['pro']['out_bar']),
                            cue=abs(od['in_bar'] - rec['pro']['in_bar'])))
        if rec.get('pro_clip') and info.get('ours'):
            import score, score_v2 as S2
            v1 = score.score(rec['pro_clip'], info['ours'], src_a=rec['sa'], src_b=rec['sb'],
                             use_demucs=False, cache=paths.CACHE)
            v2 = S2.score_v2(rec['pro_clip'], info['ours'], rec['sa'], rec['sb'], v1=v1,
                             use_demucs=False, cache=paths.CACHE)
            row['v1'] = float(v1['score']); row['v2'] = float(v2['official_v2'])
        return row
    except Exception as ex:
        return dict(id=rec['id'], error=f'{type(ex).__name__}: {ex}'[-300:], tb=traceback.format_exc()[-400:])
    finally:
        _scrub_tag(tag)


def _pick_fresh(args):
    rec, i, delta = args
    p = dict(id=rec['id'], a={'yt': rec['a']}, b={'yt': rec['b']}, sa=rec['sa'], sb=rec['sb'], hint=rec['hint'])
    return SX._pick((p, 1000 + i, delta))


def render_fresh(name, delta, only_n=None):
    recs = {r['id']: r for r in _fresh_recs()}
    # Picks: one recreate per pair with JOINT_V24LB on (window comes from the live picker).
    jobs = []
    from concurrent.futures import ProcessPoolExecutor
    items = list(recs.values())
    if only_n:
        items = items[:int(only_n)]
    with ProcessPoolExecutor(_workers()) as ex:
        picks = dict(ex.map(_pick_fresh, [(rec, i, delta) for i, rec in enumerate(items)]))
    ok = {k: v for k, v in picks.items() if 'error' not in v}
    print('fresh picks', len(ok), 'errors', {k: v['error'] for k, v in picks.items() if 'error' in v}, flush=True)
    tasks = []
    for i, rec in enumerate(items):
        if rec['id'] not in ok:
            continue
        pk = ok[rec['id']]
        tasks.append((rec, list(pk['win']), delta, f'v24lb_f_{i}', pk.get('rg')))
    t0 = time.time()
    with ProcessPoolExecutor(_workers()) as ex:
        rows = list(ex.map(_fresh_eval_one, tasks))
    wins = [r.get('win') for r in rows if 'error' not in r]
    summ = _summarize(name, rows, t0, wins)
    _write(name, picks, summ, rows)
    _scrub('/tmp/protrans_bench/v24lb_f_*', '/tmp/protrans_bench/sx27_*')
    return summ


def oof():
    """Decision-level leave-DJ-out scores on dev27 for the v24lb training recipe. No renders."""
    import joint_picker as J, measure_prefs_v24 as MP
    work = os.path.join(J.H, 'joint_work_v24')
    oof_p = os.path.join(work, 'cv_oof_v24lb.json')
    if not os.path.exists(oof_p):
        print('training 5-fold DJ-grouped OOF for v24lb (no render)', flush=True)
        os.environ.update(JOINT_K='32', JOINT_LEAVES='7', JOINT_MCS='100', JOINT_NEST='150',
                          JOINT_L2='5', JOINT_LEN_W='4', JOINT_LEN_BAL='1', JOINT_DJ_BAL='1',
                          JOINT_TAG='_v24lb', JOINT_WORKERS=str(_workers()), JOINT_THREADS='1',
                          OMP_NUM_THREADS='1')
        J.cv(work)
    z, off = J._load(work)
    meta = json.load(open(os.path.join(work, 'meta.json')))
    oof = {int(k): __import__('numpy').array(v) for k, v in json.load(open(oof_p))['oof'].items()}
    dev27 = {p['id'] for p in json.load(open(os.path.join(J.H, 'nightly_1125_work/profade_fit/dev27_pairs.json')))}
    byid = {m['id']: g for g, m in enumerate(meta)}
    picks = {}
    for pid in dev27:
        g = byid.get(pid)
        if g not in oof:
            continue
        S = oof[g]; T = meta[g]['T']
        k = int(S.argmax()); picks[pid] = meta[g]['T'][k]['win']
    wins = list(picks.values())
    # compare to in-sample full-ensemble v24lb and live, already measured
    from numpy import mean, array
    def place(meta_g, w):
        pr = meta_g['pro']
        if not pr or pr[0] is None:
            return None
        e, ib, X = int(w[1]), int(w[3]), int(w[4])
        return abs((e - X + 1) - pr[0]) + abs((ib + 1) - pr[1])
    errs = []
    for pid, w in picks.items():
        e = place(meta[byid[pid]], w)
        if e is not None:
            errs.append(e)
    mix, counts = _len_mix(wins)
    summ = dict(n=len(picks), place=None if not errs else round(float(mean(errs)), 2),
                len_mix=mix, len_counts=counts, how='dev27 out-of-fold, v24lb recipe')
    path = os.path.join(OUT, 'measure_dev27_oof_v24lb.json')
    json.dump(dict(summary=summ, picks=picks), open(path, 'w'), indent=1)
    print('WROTE', path, json.dumps(summ), flush=True)
    return summ


def _baseline(path, label):
    if not os.path.exists(path):
        return dict(label=label, missing=path)
    d = json.load(open(path))
    s = dict(d.get('summary') or {})
    rows = d.get('rows') or []
    wins = [r.get('win') for r in rows if r.get('win')]
    if not s.get('len_mix') and wins:
        mix, counts = _len_mix(wins)
        s['len_mix'], s['len_counts'] = mix, counts
    s['label'] = label
    s['source'] = path
    return s


def compare():
    base = {
        'dev27_default': _baseline('/workspace/mixes/protrans/replica/joint_work/measure_dev27_d16v4ib.json', 'default engine, BAND_EQ v4+in-bass'),
        'dev27_joint_r1': _baseline('/workspace/mixes/protrans/replica/joint_work/measure_dev27_j16v4ib.json', 'joint r1 pack, BAND_EQ v4+in-bass'),
        'fresh18_default': _baseline('/workspace/mixes/protrans/replica/joint_work/measure_fresh18_d16v4ib.json', 'default engine, BAND_EQ v4+in-bass'),
        'fresh18_joint_r1': _baseline('/workspace/mixes/protrans/replica/joint_work/measure_fresh18_j16v4ib.json', 'joint r1 pack, BAND_EQ v4+in-bass'),
    }
    new = {}
    for name in ('dev27_v24lb', 'fresh18_v24lb'):
        p = os.path.join(OUT, f'measure_{name}.json')
        if os.path.exists(p):
            new[name] = json.load(open(p))['summary']
    oof_p = os.path.join(OUT, 'measure_dev27_oof_v24lb.json')
    oof_s = json.load(open(oof_p))['summary'] if os.path.exists(oof_p) else None
    res = dict(baseline=base, v24lb=new, oof_dev27=oof_s,
               flag='JOINT_V24LB=1 (off by default; live pack unchanged)',
               rollback='unset JOINT_V24LB or JOINT_V24LB_OFF=1')
    path = os.path.join(OUT, 'compare_v24lb_1129.json')
    json.dump(res, open(path, 'w'), indent=1)
    print('COMPARE', json.dumps(res, indent=1), flush=True)
    return res


def smoke():
    print('SMOKE dev', render_dev('dev27_v24lb_smoke', DELTA, only_n=1), flush=True)
    print('SMOKE fresh', render_fresh('fresh18_v24lb_smoke', DELTA, only_n=1), flush=True)
    _scrub('/tmp/protrans_bench/v24lb_*')
    print('SMOKEOK', flush=True)


def main():
    print('eval_v24lb_1129 workers', _workers(), 'delta', DELTA, flush=True)
    try:
        oof()
    except Exception as ex:
        print('OOF failed (continuing to renders):', type(ex).__name__, ex, flush=True)
        traceback.print_exc()
    print('DEV27', render_dev('dev27_v24lb', DELTA), flush=True)
    print('FRESH18', render_fresh('fresh18_v24lb', DELTA), flush=True)
    compare()
    n = _scrub('/tmp/protrans_bench/v24lb_*', '/tmp/protrans_bench/sx27_*', '/tmp/protrans_bench/*v24lb*')
    print('ALLDONE cleaned', n, 'tmp files', flush=True)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if cmd == 'oof':
        oof()
    elif cmd == 'smoke':
        smoke()
    elif cmd == 'all':
        main()
    elif cmd == 'fresh18':
        print('eval_v24lb_1129 fresh18 workers', _workers(), 'delta', DELTA, flush=True)
        print('FRESH18', render_fresh('fresh18_v24lb', DELTA), flush=True)
        compare()
        n = _scrub('/tmp/protrans_bench/v24lb_*', '/tmp/protrans_bench/sx27_*', '/tmp/protrans_bench/*v24lb*')
        print('ALLDONE cleaned', n, 'tmp files', flush=True)
    else:
        raise SystemExit(f'unknown cmd {cmd}')
