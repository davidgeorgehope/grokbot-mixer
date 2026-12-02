#!/usr/bin/env python3
"""2026-12-02 issue #61: BAND_EQ_HIGHS_OVL=1 (pro outgoing-highs knob measured while both decks play) vs live pack_v4, both
engines, dev27 + fresh18, render-only on the 12-02 base windows, plus drum-overlap metrics (drum_density/dd_metrics.py).
Copied from research_1202/eval_bass_entry.py (docstring below kept for provenance).

(12-02 bass-entry docstring) BASS_ENTRY_SHIFT (off by default; protrans/replica/bass_entry_shift.py) vs the live
default, both engines (default ridegate + JOINT_PICKER), dev27 + fresh18.

Unlike the 11-30 / 12-01 EQ arms, this flag changes the WINDOW, so each arm picks its own window. The flag only acts in
ridegate_live.maybe_apply (pick time) and never in the renderer, so the candidate arm re-picks only the pairs where the
base window is in the 'late' incoming-bass bin; every other pair has the identical window and env in both arms and its
base row is reused (logged as reused=True). Rendered + scored exactly like 12-01 (official v1/v2/bass-stem, hardcheck,
90 Hz lows-hole, fresh fade error), plus the spectral collision/continuity score (spectral_score.score_mix_transition)
and the in_bass position of the rendered blend. Temp audio is deleted after scoring.

(12-01 docstring follows)
2026-12-01 midnight research: BAND_EQ_LATE_HANDOFF (off by default) vs the live default, both engines, dev27 + fresh18.
When the incoming source bass never reaches body in the window, the outgoing exit (fader + lows) slides later so the fader is
gone no earlier than the pro 'never' median (0.674 of the window). Copied from research_1130/eval_never_ride.py (itself
(pro-learned: bass gone = fader gone + 1 bar). Copied from replica/band_eq/eval_v5_adaptive_1129.py; only the arms,
paths, the row's cut_anchor and the higher-is-better direction for v1/v2/bass_stem changed.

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
OUT = '/workspace/mixes/protrans/research_1202/drum_density/eval_highs_ovl'
PICKS = '/workspace/mixes/protrans/research_1202/eval_bass_entry'   # base windows reused (render-only A/B: the flag never moves a window)
os.makedirs(OUT, exist_ok=True)
AUDIO_EXT = ('.wav', '.mp3', '.flac', '.m4a', '.ogg', '.npy')
TAG = 'hovl'

BASE_D = {'BAND_EQ': 1, 'BAND_EQ_ADAPTIVE': 0, 'HARD_FALLBACK': 0}
BASE_J = {'BAND_EQ': 1, 'BAND_EQ_ADAPTIVE': 0, 'JOINT_PICKER': 1, 'JOINT_V24LB': 1, 'HARD_FALLBACK': 0}
CAND_D = dict(BASE_D, BAND_EQ_HIGHS_OVL=1)
CAND_J = dict(BASE_J, BAND_EQ_HIGHS_OVL=1)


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
        out['spec'] = _spec(meta)
        out['dd'] = _dd(meta)
        out['eq'] = _eq(meta)
    except Exception as ex:
        out = dict(id=p['id'], error=f'{type(ex).__name__}: {ex}'[-300:], tb=traceback.format_exc()[-400:])
    finally:
        _scrub_tag(t_tag)
    return out


def _spec(meta):
    """Spectral collision / continuity (higher = better) of blend 0 on the rendered decks; error string if it fails."""
    try:
        import spectral_score as SS
        res, _, _, _ = SS.score_mix_transition(meta, 0)
        return {k: (None if res.get(k) is None else round(float(res[k]), 4)) for k in ('Scol', 'Scty', 'pcol', 'pcty', 'banger_clash_rate') if k in res}
    except Exception as ex:
        return dict(error=f'{type(ex).__name__}: {ex}'[-200:])


def _dd(meta):
    """drum-overlap metrics (dd_metrics.py) of blend 0; error string if it fails (never silently dropped)."""
    try:
        sys.path.insert(0, '/workspace/mixes/protrans/research_1202/drum_density')
        import dd_metrics as DDM
        return DDM.metrics(meta, 0)
    except Exception as ex:
        return dict(error=f'{type(ex).__name__}: {ex}'[-200:])


def _eq(meta):
    t = meta['trans'][0]; be = t.get('band_eq') or {}; p = be.get('params') or {}
    return dict(highs_out_end_db=p.get('highs.out.end_db'), version=(meta.get('band_eq') or {}).get('version'))


def _late(r):
    ib = r.get('in_bass') or {}
    if ib.get('kind') != 'first' or ib.get('at') is None or not r.get('X'):
        return False
    return float(ib['at']) / float(r['X']) >= 0.875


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
        scol=m([r['spec']['Scol'] for r in ok if isinstance(r.get('spec'), dict) and r['spec'].get('Scol') is not None]),
        scty=m([r['spec']['Scty'] for r in ok if isinstance(r.get('spec'), dict) and r['spec'].get('Scty') is not None]),
        spec_err=sum(1 for r in ok if isinstance(r.get('spec'), dict) and 'error' in r['spec']),
        out_hi_ovl=m([r['dd']['out_hi_ovl'] for r in ok if isinstance(r.get('dd'), dict) and r['dd'].get('out_hi_ovl') is not None]),
        highs_rise=m([r['dd']['highs_rise'] for r in ok if isinstance(r.get('dd'), dict) and r['dd'].get('highs_rise') is not None]),
        hats_rise=m([r['dd']['hats_rise'] for r in ok if isinstance(r.get('dd'), dict) and r['dd'].get('hats_rise') is not None]),
        highs_bf=m([r['dd']['highs_bf'] for r in ok if isinstance(r.get('dd'), dict) and r['dd'].get('highs_bf') is not None]),
        dd_err=sum(1 for r in ok if isinstance(r.get('dd'), dict) and 'error' in r['dd']),
        versions=sorted({str((r.get('eq') or {}).get('version')) for r in ok}),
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
        row['spec'] = _spec(json.load(open(info['meta_path'])))
        row['dd'] = _dd(json.load(open(info['meta_path'])))
        row['eq'] = _eq(json.load(open(info['meta_path'])))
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


HI = ('v1', 'v2', 'bass_stem', 'scol', 'scty')
DDK = ('out_hi_ovl', 'highs_rise', 'hats_rise', 'highs_bf', 'fader_bf')  # higher is better; fade_err lower is better




def _base_picks(name):
    """windows from the 12-02 bass-entry eval base arms (same live default); the highs flag cannot move a window."""
    P = json.load(open(os.path.join(PICKS, f'measure_{name}.json')))['picks']
    return P, {k: v for k, v in P.items() if 'error' not in v}


def _pair(a_name, b_name):
    A = json.load(open(os.path.join(OUT, f'measure_{a_name}.json')))
    B = json.load(open(os.path.join(OUT, f'measure_{b_name}.json')))
    ra = {r['id']: r for r in A['rows'] if 'error' not in r}
    rb = {r['id']: r for r in B['rows'] if 'error' not in r}
    ids = sorted(set(ra) & set(rb))

    def hc(r):
        return r.get('hc') or r.get('hard') or {}

    def flag(get):
        fa, fb = {i for i in ids if get(ra[i])}, {i for i in ids if get(rb[i])}
        return dict(a=len(fa), b=len(fb), fixed=sorted(fa - fb), new=sorted(fb - fa))

    def val(r, key):
        if key in ('scol', 'scty'):
            return (r.get('spec') or {}).get('Scol' if key == 'scol' else 'Scty')
        if key in DDK:
            return (r.get('dd') or {}).get(key)
        return r.get(key)

    def metric(key):
        xs = [(float(val(ra[i], key)), float(val(rb[i], key))) for i in ids if val(ra[i], key) is not None and val(rb[i], key) is not None]
        if not xs:
            return {}
        eps = 0.01 if key in ('scol', 'scty') else 0.25
        d = sorted(y - x for x, y in xs)
        return dict(n=len(xs), a=round(sum(x for x, _ in xs) / len(xs), 3), b=round(sum(y for _, y in xs) / len(xs), 3),
                    d_median=round(d[len(d) // 2], 3),
                    better=(sum(y > x + eps for x, y in xs) if key in HI else sum(y < x - eps for x, y in xs)) if key not in DDK else None,
                    worse=(sum(y < x - eps for x, y in xs) if key in HI else sum(y > x + eps for x, y in xs)) if key not in DDK else None)

    out = dict(n=len(ids), v1=metric('v1'), v2=metric('v2'), bass_stem=metric('bass_stem'), fade_err=metric('fade_err'),
               scol=metric('scol'), scty=metric('scty'), **{k: metric(k) for k in DDK},
               hard=flag(lambda r: hc(r).get('hard_fail')), pump=flag(lambda r: hc(r).get('pumping')),
               hole=flag(lambda r: hc(r).get('bass_hole') or r.get('lows_hole_flag')), clash=flag(lambda r: hc(r).get('beat_clash')),
               changed_param=sum(1 for i in ids if (ra[i].get('eq') or {}).get('highs_out_end_db') != (rb[i].get('eq') or {}).get('highs_out_end_db')))
    path = os.path.join(OUT, f'paired_{a_name}_{b_name}.json')
    json.dump(out, open(path, 'w'), indent=1, default=str)
    print('PAIR', a_name, b_name, json.dumps(out, default=str), flush=True)
    return out


ARMS = (('dev27_d_base', 'dev27_d_hovl'), ('dev27_j_base', 'dev27_j_hovl'),
        ('fresh18_d_base', 'fresh18_d_hovl'), ('fresh18_j_base', 'fresh18_j_hovl'))


def compare():
    res = dict(note='BAND_EQ_HIGHS_OVL=1 vs live default (pack_v4). Same windows (12-02 base picks), render-only.',
               flag='BAND_EQ_HIGHS_OVL=1', rollback='BAND_EQ_HIGHS_OVL_OFF=1', pairs={})
    for a, b in ARMS:
        if all(os.path.exists(os.path.join(OUT, f'measure_{n}.json')) for n in (a, b)):
            res['pairs'][f'{a}__{b}'] = _pair(a, b)
    ch = sum(p['changed_param'] for p in res['pairs'].values())
    res['changed_total'] = ch
    if res['pairs'] and ch == 0:
        res['noop_eval'] = True
        print('BAND_EQ_HIGHS_OVL WARNING: no blend changed highs.out.end_db: not a measured A/B', flush=True)
    path = os.path.join(OUT, 'compare_highs_ovl_1202.json')
    json.dump(res, open(path, 'w'), indent=1, default=str)
    print('COMPARE written', path, 'changed_total', ch, flush=True)
    return res


def _dev_pairs():
    return list(M.DEV_PAIRS)


def run_dev(eng, only_n=None):
    pairs = _dev_pairs()
    picks, ok = _base_picks(f'dev27_{eng}_base')
    if only_n:
        keep = [p['id'] for p in pairs if p['id'] in ok][:int(only_n)]; ok = {k: ok[k] for k in keep}
    sfx = '_smoke' if only_n else ''
    for arm, delta in (('base', BASE_D if eng == 'd' else BASE_J), ('hovl', CAND_D if eng == 'd' else CAND_J)):
        print(f'DEV27 {eng} {arm}', render_dev(f'dev27_{eng}_{arm}{sfx}', delta, pairs, picks, ok), flush=True)


def run_fresh(eng, only_n=None):
    recs = {r['id']: r for r in _fresh_recs()}; items = list(recs.values())
    picks, ok = _base_picks(f'fresh18_{eng}_base')
    if only_n:
        keep = [r['id'] for r in items if r['id'] in ok][:int(only_n)]; ok = {k: ok[k] for k in keep}
    sfx = '_smoke' if only_n else ''
    for arm, delta in (('base', BASE_D if eng == 'd' else BASE_J), ('hovl', CAND_D if eng == 'd' else CAND_J)):
        print(f'FRESH18 {eng} {arm}', render_fresh(f'fresh18_{eng}_{arm}{sfx}', delta, items, picks, ok, recs), flush=True)


def smoke():
    print('SMOKE workers', _workers(), flush=True)
    run_dev('d', only_n=1); run_fresh('j', only_n=1)
    for a, b in (('dev27_d_base_smoke', 'dev27_d_hovl_smoke'), ('fresh18_j_base_smoke', 'fresh18_j_hovl_smoke')):
        _pair(a, b)
    _scrub(f'/tmp/protrans_bench/{TAG}*')
    print('SMOKEOK', flush=True)


def main():
    print('eval_highs_ovl_1202 workers', _workers(), flush=True)
    for eng in ('d', 'j'):
        run_dev(eng)
    for eng in ('d', 'j'):
        run_fresh(eng)
    compare()
    n = _scrub(f'/tmp/protrans_bench/{TAG}*')
    print('ALLDONE cleaned', n, 'tmp files', flush=True)


if __name__ == '__main__':
    sys.path.insert(0, '/workspace/mixes/protrans/replica')
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'all'
    {'smoke': smoke, 'all': main, 'compare': compare}[cmd]()
