#!/usr/bin/env python3
"""n1201 hill-climb: DATA_LIMITS=1 + SECTION_EXIT=1 (off by default) vs the live default, both engines, dev27 + fresh18.

Already-built pro-priced length / early drop-end exits / drop-timed cues (Nov 28 audit leftover).
This is a WINDOW change, not an EQ-curve change: each arm picks its own windows (do not reuse the
base picks). A pick-only pre-check must show at least one window change or the job aborts before
render, so this cannot silently become another no-op eval.

Copied from research_1201/eval_late_handoff.py; arms, paths, per-arm picks, and window-diff
accounting changed. Live defaults / rules.json are not written.

(original docstring follows) Render + hard-check eval of the candidate BAND_EQ pack_v5_adaptive (issue #27).

Compares pack_v5_adaptive (BAND_EQ_ADAPTIVE=1) against the live default
(pack_v4 + incoming-bass-timed cut + joint_pack_v24lb + #51 guardrails)
on dev27 + fresh18, in both engines. Windows are picked once per engine
with the live default pack, then both packs render those same windows so
the A/B isolates the EQ pack. BAND_EQ_PICK is cleared so each pack builds
its own curves. Temp wav/mp3 are deleted after scoring.

  python3 eval_v5_adaptive_1129.py smoke
  python3 eval_v5_adaptive_1129.py all

Workers: PFW (default 2). Live pack_v4 is not modified. Flag stays off by default.
"""
from __future__ import annotations
import collections, glob, json, os, shutil, sys, time, traceback
sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans']
import measure_sx_1128 as SX
M = SX.M
OUT = '/workspace/mixes/protrans/research_1201/eval_dlsx'
os.makedirs(OUT, exist_ok=True)
AUDIO_EXT = ('.wav', '.mp3', '.flac', '.m4a', '.ogg', '.npy')
TAG = 'dlsx'

BASE_D = {'BAND_EQ': 1, 'BAND_EQ_ADAPTIVE': 0, 'HARD_FALLBACK': 0}
CAND_D = {'BAND_EQ': 1, 'BAND_EQ_ADAPTIVE': 0, 'DATA_LIMITS': 1, 'SECTION_EXIT': 1, 'HARD_FALLBACK': 0}
BASE_J = {'BAND_EQ': 1, 'BAND_EQ_ADAPTIVE': 0, 'JOINT_PICKER': 1, 'JOINT_V24LB': 1, 'HARD_FALLBACK': 0}
CAND_J = {'BAND_EQ': 1, 'BAND_EQ_ADAPTIVE': 0, 'DATA_LIMITS': 1, 'SECTION_EXIT': 1, 'JOINT_PICKER': 1, 'JOINT_V24LB': 1, 'HARD_FALLBACK': 0}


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


def _workers():
    return int(os.environ.get('PFW') or os.environ.get('WORKERS') or 2)


def window_diff(base_ok, cand_ok):
    ids = sorted(set(base_ok) & set(cand_ok))
    changed = []
    for i in ids:
        wa, wb = base_ok[i].get('win'), cand_ok[i].get('win')
        fa, fb = base_ok[i].get('fam'), cand_ok[i].get('fam')
        if wa != wb or fa != fb:
            changed.append(dict(id=i, base_fam=fa, cand_fam=fb, base_win=wa, cand_win=wb))
    rec = dict(n=len(ids), changed=len(changed), ids=[c['id'] for c in changed], rows=changed)
    print('WINDOW_DIFF', json.dumps({k: rec[k] for k in ('n', 'changed', 'ids')}), flush=True)
    return rec


def _eval_one(args):
    p, pick_info, env_delta, tag, idx = args
    import st_pin
    os.environ['PROTRANS_SRC2'] = st_pin.ensure_shadow()
    import paths, recreate, score, score_v2 as S2, hardcheck as HC, blend_diag as BD, blend_bench as BB, lows_hole as LH
    from engine import BS
    os.chdir(paths.SRC2)
    BB.SCR = '/tmp/protrans_bench'
    os.makedirs(BB.SCR, exist_ok=True)
    os.environ['RIDEGATE_WIN'] = json.dumps(list(pick_info['win']))
    os.environ.pop('BAND_EQ_PICK', None)
    rules = recreate.load_rules(); rules['HARD_FALLBACK'] = 0; rules.update(env_delta)
    t_tag = f'{tag}_{idx}'
    try:
        env = recreate.apply_rules(rules)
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
                   fam=pick_info.get('fam'), win=list(pick_info['win']), X=int(pick_info['win'][4]),
                   in_bass=((t.get('band_eq') or {}).get('in_bass')))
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


def pick_dev(delta, only_n=None):
    pairs = list(M.DEV_PAIRS)
    if only_n:
        pairs = pairs[:int(only_n)]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(_workers()) as ex:
        picks = dict(ex.map(SX._pick, [(p, i, delta) for i, p in enumerate(pairs)]))
    ok = {k: v for k, v in picks.items() if 'error' not in v}
    print('dev picks', len(ok), 'errors', {k: v['error'] for k, v in picks.items() if 'error' in v}, flush=True)
    return pairs, picks, ok


def render_dev(name, delta, pairs, picks, ok):
    tasks = [(p, ok[p['id']], delta, f'{TAG}_{name}', i)
             for i, p in enumerate(pairs) if p['id'] in ok]
    t0 = time.time()
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(_workers()) as ex:
        rows = list(ex.map(_eval_one, tasks))
    wins = [ok[r['id']]['win'] for r in rows if r['id'] in ok and 'error' not in r]
    summ = _summarize(name, rows, t0, wins)
    _write(name, picks, summ, rows)
    _scrub(f'/tmp/protrans_bench/{TAG}_*')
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
    os.environ.pop('BAND_EQ_PICK', None)
    try:
        rules = recreate.load_rules(); rules['HARD_FALLBACK'] = 0; rules.update(delta)
        info = recreate.recreate(rec['a'], rec['b'], rec['sa'], rec['sb'],
                                 hint_a_played_sec=rec['hint'], rules=rules, tag=tag)
        os.chdir(paths.SRC2)
        hc = HC.check(info['meta_path'])
        _t0 = json.load(open(info['meta_path']))['trans'][0]
        od = HC.ours_decisions(info['meta_path'], info['win'])
        row = dict(id=rec['id'], fam=info['fam'], win=info['win'], X=int(info['win'][4]),
                   hard=hc, fade_err=HC.fade_err(od, rec['pro']['curve_a'], rec['pro']['curve_b']),
                   err=dict(exit=abs(od['out_bar'] - rec['pro']['out_bar']),
                            cue=abs(od['in_bar'] - rec['pro']['in_bar'])),
                   in_bass=((_t0.get('band_eq') or {}).get('in_bass')))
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
    return SX._pick((p, 2000 + i, delta))


def pick_fresh(delta, only_n=None):
    recs = {r['id']: r for r in _fresh_recs()}
    items = list(recs.values())
    if only_n:
        items = items[:int(only_n)]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(_workers()) as ex:
        picks = dict(ex.map(_pick_fresh, [(rec, i, delta) for i, rec in enumerate(items)]))
    ok = {k: v for k, v in picks.items() if 'error' not in v}
    print('fresh picks', len(ok), 'errors', {k: v['error'] for k, v in picks.items() if 'error' in v}, flush=True)
    return items, picks, ok, recs


def render_fresh(name, delta, items, picks, ok, recs):
    tasks = []
    for i, rec in enumerate(items):
        if rec['id'] not in ok:
            continue
        pk = ok[rec['id']]
        tasks.append((rec, list(pk['win']), delta, f'{TAG}_f_{name}_{i}', None))
    t0 = time.time()
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(_workers()) as ex:
        rows = list(ex.map(_fresh_eval_one, tasks))
    wins = [r.get('win') for r in rows if 'error' not in r]
    summ = _summarize(name, rows, t0, wins)
    _write(name, picks, summ, rows)
    _scrub(f'/tmp/protrans_bench/{TAG}_f_*')
    return summ


HI = ('v1', 'v2', 'bass_stem')  # higher is better; fade_err lower is better


def _pair(a_name, b_name):
    A = json.load(open(os.path.join(OUT, f'measure_{a_name}.json')))
    B = json.load(open(os.path.join(OUT, f'measure_{b_name}.json')))
    ra = {r['id']: r for r in A['rows'] if 'error' not in r}
    rb = {r['id']: r for r in B['rows'] if 'error' not in r}
    ids = sorted(set(ra) & set(rb))

    def flag(get):
        fa, fb = {i for i in ids if get(ra[i])}, {i for i in ids if get(rb[i])}
        return dict(a=len(fa), b=len(fb), fixed=sorted(fa - fb), new=sorted(fb - fa))

    def metric(key):
        xs = []
        for i in ids:
            va, vb = ra[i].get(key), rb[i].get(key)
            if va is not None and vb is not None:
                xs.append((float(va), float(vb)))
        if not xs:
            return {}
        return dict(n=len(xs), a=round(sum(x for x, _ in xs) / len(xs), 2),
                    b=round(sum(y for _, y in xs) / len(xs), 2),
                    better=(sum(y > x + 0.25 for x, y in xs) if key in HI else sum(y < x - 0.25 for x, y in xs)),
                    worse=(sum(y < x - 0.25 for x, y in xs) if key in HI else sum(y > x + 0.25 for x, y in xs)))

    def hc(r):
        return r.get('hc') or r.get('hard') or {}

    changed = [i for i in ids if ra[i].get('win') != rb[i].get('win') or ra[i].get('fam') != rb[i].get('fam')]
    out = dict(n=len(ids), v1=metric('v1'), v2=metric('v2'), bass_stem=metric('bass_stem'),
               fade_err=metric('fade_err'),
               hard=flag(lambda r: hc(r).get('hard_fail')),
               pump=flag(lambda r: hc(r).get('pumping')),
               hole=flag(lambda r: hc(r).get('bass_hole') or r.get('lows_hole_flag')),
               clash=flag(lambda r: hc(r).get('beat_clash')),
               windows=dict(changed=len(changed), ids=changed))
    path = os.path.join(OUT, f'paired_{a_name}_{b_name}.json')
    json.dump(out, open(path, 'w'), indent=1)
    print('PAIR', a_name, b_name, json.dumps(out), flush=True)
    return out


def compare():
    res = dict(
        note='DATA_LIMITS=1 + SECTION_EXIT=1 vs live default (pack_v4+in-bass). Each arm picks its own windows; defaults unchanged.',
        flag='DATA_LIMITS=1 SECTION_EXIT=1 (off by default)',
        rollback='unset DATA_LIMITS and SECTION_EXIT (or DATA_LIMITS_OFF=1)',
        pairs={},
    )
    for a, b in (('dev27_d_base', 'dev27_d_dlsx'), ('dev27_j_base', 'dev27_j_dlsx'),
                 ('fresh18_d_base', 'fresh18_d_dlsx'), ('fresh18_j_base', 'fresh18_j_dlsx')):
        pa, pb = (os.path.join(OUT, f'measure_{n}.json') for n in (a, b))
        if os.path.exists(pa) and os.path.exists(pb):
            res['pairs'][f'{a}__{b}'] = _pair(a, b)
    wchanged = sum((p.get('windows') or {}).get('changed', 0) for p in res['pairs'].values())
    res['windows_changed'] = wchanged
    if wchanged < 1 and res['pairs']:
        res['noop_eval'] = True
        res['verdict'] = ('NO-OP EVAL: DATA_LIMITS+SECTION_EXIT did not change any scored window. '
                          'Identical scores would not be a measured A/B. Do not promote.')
        print('DATA_LIMITS+SECTION_EXIT WARNING:', res['verdict'], flush=True)
    else:
        res['noop_eval'] = False
    path = os.path.join(OUT, 'compare_dlsx_1201.json')
    json.dump(res, open(path, 'w'), indent=1)
    print('COMPARE', json.dumps(res, indent=1), flush=True)
    return res



def smoke():
    print('SMOKE workers', _workers(), flush=True)
    pairs, bpicks, bok = pick_dev(BASE_D)
    _, cpicks, cok = pick_dev(CAND_D)
    wd = window_diff(bok, cok)
    if wd['changed'] < 1:
        raise SystemExit('SMOKE FAIL: DATA_LIMITS+SECTION_EXIT did not change any dev27 default window; aborting rather than render a no-op')
    # render only the first changed pair, both arms, as a cheap proof the new window actually renders
    hit = wd['ids'][0]
    pairs_one = [p for p in pairs if p['id'] == hit]
    print('SMOKE render changed pair', hit, flush=True)
    print('SMOKE dev base', render_dev('dev27_d_base_smoke', BASE_D, pairs_one, bpicks, {hit: bok[hit]}), flush=True)
    print('SMOKE dev dlsx', render_dev('dev27_d_dlsx_smoke', CAND_D, pairs_one, cpicks, {hit: cok[hit]}), flush=True)
    _scrub(f'/tmp/protrans_bench/{TAG}*')
    print('SMOKEOK', json.dumps(wd), flush=True)


def main():
    print('eval_dlsx_1201 workers', _workers(), flush=True)
    diffs = {}
    pairs, bpicks, bok = pick_dev(BASE_D)
    _, cpicks, cok = pick_dev(CAND_D)
    diffs['dev27_default'] = window_diff(bok, cok)
    print('DEV27 default base', render_dev('dev27_d_base', BASE_D, pairs, bpicks, bok), flush=True)
    print('DEV27 default dlsx', render_dev('dev27_d_dlsx', CAND_D, pairs, cpicks, cok), flush=True)

    jpairs, jbp, jbok = pick_dev(BASE_J)
    _, jcp, jcok = pick_dev(CAND_J)
    diffs['dev27_joint'] = window_diff(jbok, jcok)
    print('DEV27 joint base', render_dev('dev27_j_base', BASE_J, jpairs, jbp, jbok), flush=True)
    print('DEV27 joint dlsx', render_dev('dev27_j_dlsx', CAND_J, jpairs, jcp, jcok), flush=True)

    items, fbp, fbok, recs = pick_fresh(BASE_D)
    _, fcp, fcok, _ = pick_fresh(CAND_D)
    diffs['fresh18_default'] = window_diff(fbok, fcok)
    print('FRESH18 default base', render_fresh('fresh18_d_base', BASE_D, items, fbp, fbok, recs), flush=True)
    print('FRESH18 default dlsx', render_fresh('fresh18_d_dlsx', CAND_D, items, fcp, fcok, recs), flush=True)

    jitems, jfbp, jfbok, jrecs = pick_fresh(BASE_J)
    _, jfcp, jfcok, _ = pick_fresh(CAND_J)
    diffs['fresh18_joint'] = window_diff(jfbok, jfcok)
    print('FRESH18 joint base', render_fresh('fresh18_j_base', BASE_J, jitems, jfbp, jfbok, jrecs), flush=True)
    print('FRESH18 joint dlsx', render_fresh('fresh18_j_dlsx', CAND_J, jitems, jfcp, jfcok, jrecs), flush=True)

    if sum(d['changed'] for d in diffs.values()) < 1:
        raise SystemExit('ALL FAIL: no window changed on any arm; refusing to treat this as a measured A/B')
    res = compare()
    res['window_diffs'] = diffs
    path = os.path.join(OUT, 'compare_dlsx_1201.json')
    json.dump(res, open(path, 'w'), indent=1)
    hill = dict(tag='n1201',
                candidate='DATA_LIMITS=1 + SECTION_EXIT=1 (pro-priced length, early drop-end exits, drop-timed cues)',
                flag='DATA_LIMITS=1 SECTION_EXIT=1',
                rollback='unset DATA_LIMITS and SECTION_EXIT (or DATA_LIMITS_OFF=1)',
                promoted=False, rules_json_changed=False, compare=res,
                ts=time.strftime('%Y-%m-%d %H:%M %Z'),
                note='Eval-only hill-climb. Defaults unchanged. Each arm picks its own windows.')
    hp = '/workspace/mixes/protrans/results/hill_climb_n1201.json'
    json.dump(hill, open(hp, 'w'), indent=2, default=str)
    print('WROTE', hp, flush=True)
    n = _scrub(f'/tmp/protrans_bench/{TAG}*', '/tmp/protrans_bench/sx27_*')
    print('ALLDONE cleaned', n, 'tmp files', flush=True)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if cmd == 'smoke':
        smoke()
    elif cmd == 'all':
        main()
    elif cmd == 'compare':
        compare()
    else:
        raise SystemExit(f'unknown cmd {cmd}')
