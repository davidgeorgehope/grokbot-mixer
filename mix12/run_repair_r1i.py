#!/usr/bin/env python3
"""Mix 12 r1i (resume of r1h; r1h stopped on budget, 18 dries). Base = the r1h best all_ok 58.64-min plan, rebuilt exactly (lb,96,None,80,16 Deeper exit + pads
J3oTRY7AdE4, OPuVVhbkicU, 04459SswOpM) because plan_mix12_r1h_partial.json only holds r1e. Pads: inserts of unused crate tracks first (alt 0/1),
then rewindow pads; chains up to 5 deep. Known r1h insert failures are skipped. Same gates as r1h, nothing loosened.
Original r1h doc follows.

Mix 12 r1h: re-exit #7 Deeper (F1NCnCxyhqc) > Sweet Lies (OYzCe1T_Gpg) from the ACCEPTED plan_mix12_r1e.json.

the listener (12-01): "Deeper into Sweet Lies feels random, the outgoing track ends in a weird place."
Deeper (st/F1NCnCxyhqc.sections.json): drops [[40,88],[120,152]], drop2=120, outro_start=136, music_end=153. The r1e exit
['n',144,None,16,16] dumps Deeper mid still-going drop 8 bars before the end and is now in window_ban.json for this pair.

136 / 152 (outro_start / real end) are not on the live engine's 16-bar exit grid: mix_simple.pair_cands only offers e = multiples of 16, and
mix_simple exits with "plan window ... is no longer allowed" for anything else (checked 12-01 19:3x with 136/152 n/lb). They are NOT forced here
and SECTION_EXIT stays off. This script walks every LEGAL same-pair window (strict + soft tier, veto-clean, not banned) ordered by a
section-aware preference (below), and runs each through dry + the real blend audio gate. The preference only orders the queue; it never
accepts anything the gates reject. No test is loosened, the tail test is untouched, the F1NC>OYzC entry is removed from HARNESS_KEEP so the
new Deeper exit faces the full tail test, #2/#5 keep their Mix-11-style tail exemption exactly as before.

Accept needs: real audio (selective_audio_dry with FORCE_AUDIO_IF_SHORT=1: lag/grid/N1/planned-bar), len>=60, veto_plan empty on every blend,
Listen/Lilies/Together present, #1 not the lag=-11 window. If 56<=len<60 after a good rewindow it pads other blends / inserts an unused crate
track (real audio each time). Replace/insert/drop of the pair only after every legal same-pair window has been tried.
Never writes plan_mix12_r1e.json or plan_mix12.json. Never renders.
"""
import copy, json, os, sys, time
sys.path.insert(0, '/workspace/mixes/src2')
sys.path.insert(0, '/workspace/mixes/mix12')
os.chdir('/workspace/mixes/src2')
import repair as R
import veto_windows as V
import run_repair_r1c as C

A, B = 'F1NCnCxyhqc', 'OYzCe1T_Gpg'
OLDW = ['n', 144, None, 16, 16]
PLAN_IN = os.environ.get('PLAN_IN', '/workspace/mixes/src2/plan_mix12_r1e.json')
PLAN_OUT = os.environ.get('PLAN_OUT', '/workspace/mixes/src2/plan_mix12_r1i.json')
TAG = os.environ.get('REPAIR_TAG', 'm12r1i')
BUDGET = float(os.environ.get('REPAIR_BUDGET_S', 7200))
MAX_DRY = int(os.environ.get('REPAIR_MAX_DRY', 40))
PAD_K = int(os.environ.get('PAD_K', 40))
WIN1_BAD = ['n', 144, None, 48, 32]
WIN1_KEEP = ['n', 80, None, 48, 32]
DIAG = '/workspace/mixes/mix12/gate_diag'
# Pads never rewindow these outgoings: #1 stays on the lag-proof window; #2/#5 carry the unchanged Mix-11 tail exemption.
NO_PAD_OUT = {'xENmcMSvZFI', 'HpfQ0bus688', 'n1dOiesZS1g', A}
t0 = time.time()
n = [0]
tried = set()
hist = []
C.HARNESS_KEEP.pop((A, B), None)  # the new Deeper exit gets the full tail test


def sig(P):
    return json.dumps([(p['id'], p.get('out_win')) for p in P])


def over():
    return n[0] >= MAX_DRY or (time.time() - t0) > BUDGET


def dry(P):
    n[0] += 1
    return C.selective_audio_dry(P, f'{TAG}{n[0]}')


def sections(t):
    return json.load(open(f'/workspace/mixes/src2/st/{t}.sections.json'))


SA, SB = sections(A), sections(B)


def in_drop(S, x):
    return any(lo < x < hi for lo, hi in S['drops'])


def describe(w):
    """where a window dumps Deeper and where Sweet Lies is at that moment (source bars)"""
    kind, e, p, ib, X = w
    if kind in ('la', 'ab', 'lx'):
        dump = p + 16
        blend = f'loop {p}-{p + 16} x{X}b after linear play to {e}'
    else:
        dump = e
        blend = f'{e - X}-{e}'
    s_in = ib + 16 if kind in ('lb', 'ab') else ib + X
    return dict(dump=int(dump), blend=blend, deeper_in_drop=in_drop(SA, dump), deeper_vs_outro=int(dump - SA['outro_start']),
                deeper_vs_end=int(SA['music_end'] - dump), sl_in=int(s_in), sl_vs_drop1=int(s_in - SB['drop1']),
                sl_intro_at_dump=bool(s_in < SB['drop1']))


def pref(w, cost):
    """queue order only: cost + section penalties. Lower first."""
    d = describe(w)
    kind = w[0]
    pen = 0.0
    if kind in ('n', 'lb') and d['deeper_in_drop']:
        pen += 300  # dumps Deeper mid-drop (the r1e fault)
    if kind in ('la', 'ab'):
        pen += 40   # loop-out, not Deeper's own ending
    if d['sl_in'] < SB['drop1'] - 8:
        pen += 150  # Sweet Lies still deep in its intro at the dump
    elif d['sl_in'] == SB['drop1']:
        pen -= 20   # Sweet Lies drop lands as Deeper leaves
    return cost + pen


def ok_plan(P, res):
    if not R.passes(res):
        return False
    if (res.get('len_min') or 0) < 60:
        return False
    ids = [p['id'] for p in P]
    if any(x not in ids for x in C.REQUIRED):
        return False
    if V.veto_plan(P):
        return False
    if C._win(P, 'xENmcMSvZFI') == WIN1_BAD:
        return False
    if C._win(P, A) == OLDW and ids[ids.index(A) + 1] == B:
        return False
    return True


def accept(P, res, why):
    hp = R.write_repair_out(PLAN_OUT, P, res, hist, True)
    ids = [p['id'] for p in P]
    w = C._win(P, A)
    print('ACCEPT', why, 'wrote', PLAN_OUT, hp, 'len', res.get('len_min'), 'n', len(P), 'F1NC', w,
          describe(w) if ids[ids.index(A) + 1] == B else '', flush=True)
    return True


def repick_tail(ctx, P, base):
    """after a window change, a later window is touched ONLY if its incoming bar (ia) moved vs the accepted plan, and only when the live
    engine would no longer offer it (not in the pair row, or banned/proven-bad). Unmoved windows are never re-picked."""
    ids = [p['id'] for p in P]
    for k in range(1, len(P) - 1):
        ia = R.ia_of(P, k)
        if ia == R.ia_of(base, k) and ids[k] == base[k]['id'] and ids[k + 1] == base[k + 1]['id']:
            continue
        w = P[k].get('out_win')
        row = ctx.row(ids[k], ids[k + 1], ia)
        legal = bool(row and row.get('key_ok') and w and (ids[k], ids[k + 1], tuple(w)) not in ctx.badwin
                     and any(x['w'] == w for x in row['wins']))
        if not legal:
            c = R.pick(ctx, ids[k], ids[k + 1], ia, (), 1, True)
            if not c:
                return None
            print(f'    repick #{k} {ids[k]} {w} -> {c[0][1]} (ia moved to {ia})', flush=True)
            P[k]['out_win'] = list(c[0][1])
        else:
            print(f'    keep #{k} {ids[k]} {w} (ia moved {R.ia_of(base, k)}->{ia}, still offered)', flush=True)
    return P


KNOWN_BAD = set()  # (inserted track, prev id, next id, alt) that already failed real audio / E4 in r1h


def pads_of(ctx, P0):
    ids0 = [p['id'] for p in P0]
    ib = ids0.index(B)
    more = []
    un = [t for t in ctx.crate if t not in ids0]
    for j in range(3, len(P0)):
        if j == ib:
            continue  # never split the fixed Deeper > Sweet Lies pair
        for t in un:
            for alt in (0, 1):
                key = (t, ids0[j - 1], ids0[j], alt)
                if key in KNOWN_BAD:
                    continue
                r2 = R.build(ctx, P0, ids0[:j] + [t] + ids0[j:], {}, {(A, B)}, alt)
                if r2:
                    more.append((r2[0] + R.MOVEPEN['insert'] + 20 * alt, 'rewindow+pad_insert', t, r2[1], key))
    rw = []
    for j in range(len(P0) - 1):
        tj, nj = P0[j]['id'], P0[j + 1]['id']
        if tj in NO_PAD_OUT or nj == 'xENmcMSvZFI':
            continue
        w0 = P0[j].get('out_win')
        if not w0:
            continue
        alts = R.pick(ctx, tj, nj, R.ia_of(P0, j), (), 6)
        for k, (_, w2) in enumerate(alts):
            if w2 != w0 and R._airtime(w2) > R._airtime(w0):
                r2 = R.build(ctx, P0, ids0, {}, {(A, B)}, k, force=tj)
                if r2:
                    rw.append((r2[0], 'rewindow+pad', tj, r2[1], None))
    ins = sorted(more, key=lambda x: x[0])
    rw = sorted(rw, key=lambda x: x[0])
    out = []
    # inserts add minutes; rewindows add ~20 s. Inserts first, then one rewindow pad per 3 inserts.
    ri = 0
    for k, m in enumerate(ins):
        out.append(m)
        if k % 3 == 2 and ri < len(rw):
            out.append(rw[ri]); ri += 1
    out += rw[ri:]
    return out[:PAD_K]


def try_one(ctx, cost, move, c, P, why):
    s = sig(P)
    if s in tried:
        print(f'  skip duplicate {move} {c}', flush=True)
        return False
    tried.add(s)
    if over() and n[0] > 0:
        print(f'  STOP budget/max_dry n={n[0]} elapsed={time.time() - t0:.0f}s before {move} {c}', flush=True)
        return 'stop'
    ids = [p['id'] for p in P]
    w = C._win(P, A)
    nxt = ids[ids.index(A) + 1] if A in ids and ids.index(A) + 1 < len(ids) else None
    print(f'  try {move} {c} cost={cost:.1f} n={len(P)} F1NC={w} next={nxt} {describe(w) if (w and nxt == B) else ""}', flush=True)
    if any(x not in ids for x in C.REQUIRED):
        print('  skip: would drop Listen/Lilies/Together', flush=True)
        return False
    if nxt == B and w == OLDW:
        print('  skip: banned r1e window', flush=True)
        return False
    vb = V.veto_plan(P)
    if vb:
        print(f'  VETO reject before dry {[(i, a, b, ww, r) for i, a, b, ww, r, _ in vb]}', flush=True)
        return False
    r = dry(P)
    ln = r.get('len_min')
    fl = sorted(k for k, v in (r.get('tests') or {}).items() if not v)
    print(f'  {move} {c} cost {cost:.1f}: all_ok={r.get("all_ok")} len={ln} fails={fl} culprits={r.get("audio_culprits")} {r.get("error") or ""}', flush=True)
    hist.append(dict(move=move, track=c, cost=cost, all_ok=r.get('all_ok'), len_min=ln, fails=fl, error=r.get('error'),
                     w=w, n=len(P), why=why, culprits=r.get('audio_culprits')))
    if ok_plan(P, r):
        return accept(P, r, why)
    if (r.get('all_ok') and not r.get('error') and not fl and ln is not None
            and R.MIN_LEN - R.PAD_MAX <= ln < R.MIN_LEN and (why in ('rewindow', 'other') or why.count('pad of') < 5)):
        print(f'  all_ok but short {ln}; padding now', flush=True)
        for cost2, move2, c2, P2, key2 in pads_of(ctx, P):
            if key2 in KNOWN_BAD:
                continue
            got = try_one(ctx, cost2, move2, c2, P2, f'pad of {why} {ln}')
            if got is True or got == 'stop':
                return got
            if key2 is not None and hist and hist[-1].get('track') == c2 and not hist[-1].get('all_ok') and (
                    hist[-1].get('culprits') or 'E4' in (hist[-1].get('fails') or [])):
                KNOWN_BAD.add(key2)  # seam/E4 failure of this insert at this spot does not depend on the rest of the plan
    return False


def main():
    print('PACK', os.environ.get('BAND_EQ_PACK'), 'GUARD', os.environ.get('GATE_ALIGN_GUARD_MS'), 'FORCE_AUDIO_IF_SHORT',
          os.environ.get('FORCE_AUDIO_IF_SHORT'), 'BLEND_AUDIO_GATE', os.environ.get('BLEND_AUDIO_GATE'),
          'SEESAW_BANFILE', os.environ.get('SEESAW_BANFILE'), flush=True)
    print('PLAN_IN', PLAN_IN, 'PLAN_OUT', PLAN_OUT, 'tag', TAG, 'budget', BUDGET, 'max_dry', MAX_DRY, flush=True)
    for forbidden in ('/workspace/mixes/src2/plan_mix12_r1e.json', '/workspace/mixes/src2/plan_mix12.json'):
        if os.path.abspath(PLAN_OUT) == forbidden:
            print('STOP: will not write', forbidden, flush=True)
            sys.exit(3)
    if os.path.exists(PLAN_OUT):
        print('STOP: PLAN_OUT already exists, will not clobber', PLAN_OUT, flush=True)
        sys.exit(3)
    if os.environ.get('FORCE_AUDIO_IF_SHORT') != '1' or os.environ.get('BLEND_AUDIO_GATE') != '1' or os.environ.get('GATE_ALIGN_GUARD_MS') != '0':
        print('STOP: env not r1i (FORCE_AUDIO_IF_SHORT=1 BLEND_AUDIO_GATE=1 GATE_ALIGN_GUARD_MS=0)', flush=True)
        sys.exit(3)
    if 'pack_v4' not in (os.environ.get('BAND_EQ_PACK') or ''):
        print('STOP: BAND_EQ_PACK is not pack_v4', flush=True)
        sys.exit(3)
    table = os.environ.get('PAIR_TABLE', 'pair_table_12.json')
    if not os.path.isabs(table):
        table = os.path.join('/workspace/mixes/src2', table)
    T = json.load(open(table))
    cr = open(os.environ['CRATE_FILE']).read().split()
    for _k, _v in T['tracks'].items():
        _v.setdefault('id', _k)
    ctx = R.Ctx(T, cr, dry=C.selective_audio_dry, base=PLAN_IN)
    _ok0, _soft0 = ctx.ok, ctx.soft
    ctx.ok = lambda T_, a, b, w, ia: C._veto_ok(T_, a, b, w, ia) and _ok0(T_, a, b, w, ia)
    if _soft0 is not None:
        ctx.soft = lambda T_, a, b, w, ia: (_soft0(T_, a, b, w, ia) if C._veto_ok(T_, a, b, w, ia) else None)
    ctx.badwin |= C.seeded_badwin()
    import blend_gate as BG
    ctx.badwin |= BG.proven_bad_windows()
    ctx.badwin.add((A, B, tuple(OLDW)))
    plan = json.load(open(PLAN_IN))  # r1e (accepted plan); the r1h best is rebuilt from it
    i = [p['id'] for p in plan].index(A)
    ia = R.ia_of(plan, i)

    # ---- rebuild the r1h best (58.64, all_ok) exactly as r1h chained it ----
    P = copy.deepcopy(plan)
    P[i]['out_win'] = ['lb', 96, None, 80, 16]
    P = repick_tail(ctx, P, plan)
    assert P is not None
    for want in ('J3oTRY7AdE4', 'OPuVVhbkicU', '04459SswOpM'):
        old_pads = PAD_K
        globals()['PAD_K'] = 400
        cand = [m for m in pads_of(ctx, P) if m[1] == 'rewindow+pad' and m[2] == want]
        globals()['PAD_K'] = old_pads
        assert cand, ('rebuild: no rewindow pad for', want)
        P = cand[0][3]
        print('rebuilt pad', want, 'F1NC', C._win(P, A), 'win', C._win(P, want), flush=True)
    # r1h's own chain used the pad with k=lowest cost for each track: the cost-sorted first entry is the one it tried
    base_path = '/workspace/mixes/src2/plan_mix12_r1h_best5864.json'
    if not os.path.exists(base_path):
        json.dump(P, open(base_path, 'w'), indent=1)
    print('base plan (r1h best, rebuilt) saved', base_path, 'diffs vs r1e:',
          [(x['id'], y.get('out_win'), '->', x.get('out_win')) for x, y in zip(P, plan) if x.get('out_win') != y.get('out_win')], flush=True)
    # seed: the cheapest spot r1h tried for each failed insert (luB7w7JBT14 failed E4 at 3 depths; FYpf8-UvCUk failed N1 on both new seams at 3 depths)
    ids0 = [p_['id'] for p_ in P]
    for t in ('luB7w7JBT14', 'FYpf8-UvCUk'):
        best = None
        for j in range(2, len(P)):
            r2 = R.build(ctx, P, ids0[:j] + [t] + ids0[j:], {}, {(A, B)}, 0)
            if r2 and (best is None or r2[0] < best[0]):
                best = (r2[0], j)
        if best:
            KNOWN_BAD.add((t, ids0[best[1] - 1], ids0[best[1]], 0))
            print('known-bad insert (r1h):', t, 'between', ids0[best[1] - 1], 'and', ids0[best[1]], flush=True)
    got = try_one(ctx, 0.0, 'rewindow', 'base_r1h_best', P, 'rewindow')  # re-verifies the base with real audio (cache), then pads
    if got is True:
        sys.exit(0)
    part = PLAN_OUT.replace('.json', '_partial.json')
    res = dict(all_ok=False, len_min=0, error='unresolved', tests={'audio': False})
    hp = R.write_repair_out(part, P, res, hist, False)  # partial = the rebuilt r1h best, not r1e
    print('wrote partial', part, hp, 'tries', n[0], flush=True)
    print('SUMMARY (every dry tried):', flush=True)
    for h in hist:
        print('  ', json.dumps(h), flush=True)
    sys.exit(2)


if __name__ == '__main__':
    main()
