"""LOWS_STAB (research prototype 2026-12-03, separate script, OFF by default; no engine/default/rules.json change).

Technique: score candidate blend windows with an ENERGY-STABILITY objective on the rendered blend (MixWeaver, Zhou et al.,
ISMIR 2026: interpretable objective = stem-overlap control + gain smoothness + TOTAL ENERGY STABILITY, searched over legal
musically-aligned windows; Hein, Princeton 2025 thesis and Sowula et al. MosaikBox, ISMIR 2024 use the same bass-swap
premise: exactly one deck supplies the bass at any moment). Our sensor for 'total energy stability' of the low band is the
90 Hz width-aware summed-lows V-dip (protrans/replica/lows_hole.py, threshold = pro p95 on 33 official pro clips, i.e. fires on
pros at the pro rate). Today the engines only see that sensor AFTER the window is fixed (research flag, not in the veto chain).

Rule: render the picked window; if it trips the lows-hole sensor or an official hard check (clash/pump/hole), render
alternates of the SAME length on the 8-bar phrase grid (incoming cue +-8/+-16, outgoing exit +-8), each filtered by the
live legality + linger + lock + pump previews exactly like bass_entry_shift.shift(); take the alternate with no hard fail and no
lows-hole flag and the smallest lows-hole value (ties: smallest move). If none qualifies the base window is kept and the
reason is recorded loudly (no silent fallback). Selection uses ONLY the blind sensors, never v1/v2/Scol (those are measured).
"""
from __future__ import annotations
import json, os, sys, time, hashlib
sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans', '/workspace/mixes/protrans/research_1202/drum_density']
import numpy as np
import eval_highs_ovl as E          # reuse _eval_one / _fresh_eval_one / _summarize (module has no side effects on import)
SX, M = E.SX, E.M
OUT = '/workspace/mixes/protrans/research_1203/eval_lows_stab'
BASE_DIR = '/workspace/mixes/protrans/research_1202/drum_density/eval_highs_ovl'   # 12-02 base arms: same live default, same windows
os.makedirs(OUT, exist_ok=True)
SHIFTS = [(0, 8), (0, -8), (0, 16), (0, -16), (8, 0), (-8, 0)]   # (d_exit, d_cue)... see cands()


def trig(r):
    hc = r.get('hc') or r.get('hard') or {}
    return bool(r.get('lows_hole_flag') or hc.get('hard_fail') or hc.get('bass_hole') or hc.get('pumping') or hc.get('beat_clash'))


def cands(sa, sb, a_yt, b_yt, win):
    """legal same-length alternates + moves; same filters as bass_entry_shift.shift (no new relaxations)."""
    import ridegate_live as R, ride_preview as RP
    e, ib, X = int(win[1]), int(win[3]), int(win[4])
    out = []; blocked = []
    for de, di in ((0, 8), (0, -8), (0, 16), (0, -16), (8, 0), (-8, 0)):
        w2 = ['n', e + de, None, ib + di, X]
        if not R._legal_natural(sa, sb, w2):
            continue
        if R._starts_mid_drop(sb, ib + di):
            blocked.append((de, di, 'mid_drop')); continue
        if R.linger_guard_on() and R.linger_bars(sa, sb, w2) > R.linger_threshold():
            blocked.append((de, di, 'linger')); continue
        if RP.lock_preview_on() and not RP.preview_lock(a_yt, b_yt, w2).get('ok', True):
            blocked.append((de, di, 'lock')); continue
        if RP.pump_preview_on() and not RP.pump_preview(sa, sb, a_yt, b_yt, w2).get('ok', True):
            blocked.append((de, di, 'pump')); continue
        out.append((abs(de) + abs(di), de, di, w2))
    out.sort()
    return out, blocked


def select(base, rows):
    """rows = candidate rendered rows. Blind selection: no hard fail, no lows-hole flag, min lows_hole."""
    ok = [r for r in rows if 'error' not in r and not trig(r)]
    if not ok:
        return None
    return min(ok, key=lambda r: (r['lows_hole'], r['_move']))


# ---------- eval driver ----------
import inspect, textwrap
_src = textwrap.dedent(inspect.getsource(E._eval_one))
_needle = "os.environ.pop('BAND_EQ_PICK', None)\n    rules"
assert _needle in _src, 'eval_one source changed'
_src = _src.replace(_needle, "(os.environ.__setitem__('BAND_EQ_PICK', pick_info['beq_pick']) if pick_info.get('beq_pick') else os.environ.pop('BAND_EQ_PICK', None))\n    rules").replace('def _eval_one(', 'def _eval_one_beq(')
exec(_src, E.__dict__)
_eval_one_beq = E._eval_one_beq
import pickle   # noqa (ProcessPool needs module-level picklable fn: define wrapper here)


def eval_task(a):
    return _eval_one_beq(a)


def _base(name):
    d = json.load(open(f'{BASE_DIR}/measure_{name}.json'))
    return d['picks'], {r['id']: r for r in d['rows'] if 'error' not in r}


def _beq_env(p, pick, win):
    m = (pick.get('rg') or {}).get('band_eq_by_win') or {}
    rec = m.get(json.dumps([int(v) if isinstance(v, (int, float)) else v for v in win]))
    return json.dumps({f"{p['a']['yt']}>{p['b']['yt']}": rec}) if rec else None


def run(eng, only=None, smoke=False):
    from concurrent.futures import ProcessPoolExecutor
    import st_pin, paths
    os.environ['PROTRANS_SRC2'] = st_pin.ensure_shadow(); os.chdir(paths.SRC2); sys.path.insert(0, paths.SRC2)
    import sections as SEC
    pairs = {p['id']: p for p in M.DEV_PAIRS}
    picks, rows = _base(f'dev27_{eng}_base')
    delta = E.BASE_D if eng == 'd' else E.BASE_J
    trg = [i for i in pairs if i in rows and trig(rows[i])]
    if only:
        trg = trg[:int(only)]
    print(f'[{eng}] triggered {len(trg)}/{len(rows)}: {trg}', flush=True)
    tasks = []; meta = {}
    for i in trg:
        p = pairs[i]; pk = picks[i]; base_win = list(pk['win'])
        if eng == 'd':
            cl, blk = cands(SEC.get(p['a']['yt']), SEC.get(p['b']['yt']), p['a']['yt'], p['b']['yt'], base_win)
            wins = [(mv, w2) for mv, de, di, w2 in cl]
        else:   # joint: its own ranked alternates, with its own band_eq record for each window
            alts = (pk.get('rg') or {}).get('joint_alts') or []
            wins = [(abs(int(w[1]) - int(base_win[1])) + abs(int(w[3]) - int(base_win[3])), list(w)) for w in alts if list(w) != base_win]
            blk = []
        meta[i] = dict(base_win=base_win, n_cands=len(wins), blocked=blk)
        for k, (mv, w2) in enumerate(wins):
            pi = dict(fam=pk.get('fam') or 'ridegate_live', win=w2, beq_pick=_beq_env(p, pk, w2) if eng == 'j' else None)
            tasks.append((i, mv, (p, pi, delta, f'lst_{eng}_{i[-6:]}_{k}', 100 + len(tasks))))
        if eng == 'j':   # re-render base with its proper joint curves (existing base row rendered with engine pack)
            pi = dict(fam=pk.get('fam') or 'ridegate_live', win=base_win, beq_pick=_beq_env(p, pk, base_win))
            tasks.append((i, -1, (p, pi, delta, f'lst_{eng}_{i[-6:]}_b', 100 + len(tasks))))
    print(f'[{eng}] {len(tasks)} renders, workers {E._workers()}', flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(E._workers()) as ex:
        res = list(ex.map(eval_task, [t[2] for t in tasks]))
    cand = {}; jbase = {}
    for (i, mv, _), r in zip(tasks, res):
        r['_move'] = mv
        (jbase.__setitem__(i, r) if mv == -1 else cand.setdefault(i, []).append(r))
    final = {}; log = {}
    for i in trg:
        base = jbase.get(i, rows[i])
        if i in jbase and trig(base) is False:
            log[i] = dict(decision='base_clean_under_joint_curves', base_hole=base['lows_hole']); final[i] = base; continue
        sel = select(base, cand.get(i, []))
        if sel is None:
            log[i] = dict(decision='kept_base_no_clean_alternate', n_cands=meta[i]['n_cands'], base_hole=base['lows_hole'],
                          cand_holes=[(r.get('lows_hole'), r.get('error')) for r in cand.get(i, [])], **{'blocked': meta[i]['blocked']})
            final[i] = base
        else:
            log[i] = dict(decision='moved', from_win=meta[i]['base_win'], to_win=sel['win'], base_hole=base['lows_hole'],
                          new_hole=sel['lows_hole'], move_bars=sel['_move'], n_cands=meta[i]['n_cands'])
            final[i] = sel
    out = dict(eng=eng, triggered=trg, log=log, base={i: (jbase.get(i) or rows[i]) for i in trg}, final=final,
               all_cands={i: cand.get(i, []) for i in trg}, sec=round(time.time() - t0, 1))
    path = f'{OUT}/lows_stab_{eng}{"_smoke" if smoke else ""}.json'
    json.dump(out, open(path, 'w'), indent=1, default=str)
    print('WROTE', path, json.dumps(log, default=str), flush=True)
    E._scrub('/tmp/protrans_bench/lst_*')
    return out


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'smoke':
        run('d', only=1, smoke=True); print('SMOKEOK', flush=True)
    elif cmd == 'd':
        run('d')
    elif cmd == 'j':
        run('j')
