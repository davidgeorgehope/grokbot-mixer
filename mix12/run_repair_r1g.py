#!/usr/bin/env python3
"""Continue Mix 12 #1 Ready To Fly > City Life repair from p16.

r1e (15:47 ET) hit budget after 5 of 88 candidates. Closest was a same-pair
rewindow that passed every dry+audio check at 59.75 min, and another at 58.64.
Repair does not try pads until every candidate and deeper queue is exhausted,
so those never got padded. This run:

  1. Same-pair rewindow first.
  2. If a rewindow is all_ok but 56 <= len < 60, pad it immediately
     (longer airtime on other blends, or insert an unused crate track).
  3. Only then replace/insert/drop.

Never accept under 60. Never drop Listen/Lilies/Together. Never late_in_bass
or opening lows hole on any blend. Do not loosen tests. Do not change the
tail test. Banned lb,112 stays banned. HARNESS_KEEP is unchanged from r1c.
"""
import json, os, sys, time
sys.path.insert(0, '/workspace/mixes/src2')
sys.path.insert(0, '/workspace/mixes/mix12')
os.chdir('/workspace/mixes/src2')
import repair as R
import veto_windows as V
import run_repair_r1c as C

WIN1 = ['n', 144, None, 48, 32]
PLAN_IN = os.environ.get('PLAN_IN', '/workspace/mixes/src2/plan_mix12_r1_p16.json')
PLAN_OUT = os.environ.get('PLAN_OUT', '/workspace/mixes/src2/plan_mix12_r1e.json')
TAG = os.environ.get('REPAIR_TAG', 'm12r1g')
BUDGET = float(os.environ.get('REPAIR_BUDGET_S', 5400))
MAX_DRY = int(os.environ.get('REPAIR_MAX_DRY', 30))
PAD_K = int(os.environ.get('PAD_K', 20))
t0 = time.time()
n = [0]
tried = set()
hist = []


def sig(P):
    return json.dumps([(p['id'], p.get('out_win')) for p in P])


def over():
    return n[0] >= MAX_DRY or (time.time() - t0) > BUDGET


def dry(P):
    n[0] += 1
    return C.selective_audio_dry(P, f'{TAG}{n[0]}')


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
    if C._win(P, 'xENmcMSvZFI') == WIN1:
        return False
    return True


def accept(P, res, why):
    hp = R.write_repair_out(PLAN_OUT, P, res, hist, True)
    print('ACCEPT', why, 'wrote', PLAN_OUT, hp, 'len', res.get('len_min'),
          'n', len(P), '#1', C._win(P, 'xENmcMSvZFI'), flush=True)
    return True


def pads_of(ctx, P0, av_a, ban):
    a, b = 'xENmcMSvZFI', 'HpfQ0bus688'
    more = []
    for j in range(len(P0) - 1):
        tj, nj = P0[j]['id'], P0[j + 1]['id']
        if a in (tj, nj) or b in (tj, nj):
            continue
        w0 = P0[j].get('out_win')
        if not w0:
            continue
        alts = R.pick(ctx, tj, nj, R.ia_of(P0, j), (), 6)
        for k, (_, w2) in enumerate(alts):
            if w2 != w0 and R._airtime(w2) > R._airtime(w0):
                r2 = R.build(ctx, P0, [p['id'] for p in P0], {a: av_a}, ban, k, force=tj)
                if r2:
                    more.append((r2[0], 'rewindow+pad', f'{b}+{tj}', r2[1]))
    ids0 = [p['id'] for p in P0]
    un = [t for t in ctx.crate if t not in ids0]
    for j in range(1, len(P0)):
        for t in un:
            r2 = R.build(ctx, P0, ids0[:j] + [t] + ids0[j:], {a: av_a}, ban)
            if r2:
                more.append((r2[0] + R.MOVEPEN['insert'], 'rewindow+pad_insert', f'{b}+{t}', r2[1]))
    more.sort(key=lambda x: x[0])
    return more[:PAD_K]


def try_one(ctx, cost, move, c, P, av_a, ban, why):
    s = sig(P)
    if s in tried:
        print(f'  skip duplicate {move} {c}', flush=True)
        return False
    tried.add(s)
    if over() and n[0] > 0:
        print(f'  STOP budget/max_dry n={n[0]} elapsed={time.time()-t0:.0f}s before {move} {c}', flush=True)
        return 'stop'
    w1 = C._win(P, 'xENmcMSvZFI')
    ids = [p['id'] for p in P]
    print(f'  try {move} {c} cost={cost:.1f} n={len(P)} #1={w1} droppedCL={"HpfQ0bus688" not in ids}', flush=True)
    if any(x not in ids for x in C.REQUIRED):
        print('  skip: would drop Listen/Lilies/Together', flush=True)
        return False
    vb = V.veto_plan(P)
    if vb:
        print(f'  VETO reject before dry {[(i, a, b, w, r) for i, a, b, w, r, _ in vb]}', flush=True)
        return False
    r = dry(P)
    ln = r.get('len_min')
    fl = sorted(k for k, v in (r.get('tests') or {}).items() if not v)
    print(f'  {move} {c} cost {cost:.1f}: all_ok={r.get("all_ok")} len={ln} fails={fl} {r.get("error") or ""}', flush=True)
    hist.append(dict(move=move, track=c, cost=cost, all_ok=r.get('all_ok'), len_min=ln,
                     fails=fl, error=r.get('error'), w1=w1, n=len(P), why=why))
    if ok_plan(P, r):
        return accept(P, r, why)
    if (r.get('all_ok') and not r.get('error') and not fl
            and ln is not None and R.MIN_LEN - R.PAD_MAX <= ln < R.MIN_LEN
            and 'HpfQ0bus688' in ids):
        print(f'  all_ok but short {ln}; padding now', flush=True)
        for cost2, move2, c2, P2 in pads_of(ctx, P, av_a, ban):
            got = try_one(ctx, cost2, move2, c2, P2, av_a, ban, f'pad of {why} {ln}')
            if got is True or got == 'stop':
                return got
    return False


def main():
    print('PACK', os.environ.get('BAND_EQ_PACK'), 'GUARD', os.environ.get('GATE_ALIGN_GUARD_MS'), flush=True)
    print('PLAN_IN', PLAN_IN, 'PLAN_OUT', PLAN_OUT, 'tag', TAG, 'budget', BUDGET, 'max_dry', MAX_DRY, flush=True)
    if os.path.exists(PLAN_OUT):
        print('STOP: PLAN_OUT already exists, will not clobber', PLAN_OUT, flush=True)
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
    if os.environ.get('BLEND_AUDIO_GATE') == '1':
        import blend_gate as BG
        ctx.badwin |= BG.proven_bad_windows()
    plan = json.load(open(PLAN_IN))
    if C._win(plan, 'xENmcMSvZFI') != WIN1:
        print('STOP: base #1 is not the lag=-11 window', C._win(plan, 'xENmcMSvZFI'), flush=True)
        sys.exit(3)
    if V.veto_plan(plan):
        print('STOP: base veto', V.veto_plan(plan), flush=True)
        sys.exit(3)
    i = 1
    assert plan[i]['id'] == 'xENmcMSvZFI' and plan[i + 1]['id'] == 'HpfQ0bus688'
    ban = {('xENmcMSvZFI', 'HpfQ0bus688')}
    av_a = R._avoid(plan[i].get('out_win'), ['beat_aligned'])
    print('building candidates (pair rows; this takes a few minutes)', flush=True)
    cands = R.candidates(ctx, plan, i, ['beat_aligned'], ban)
    rew = [x for x in cands if x[1] == 'rewindow']
    oth = [x for x in cands if x[1] != 'rewindow']
    print(f'cands {len(cands)} rewindow {len(rew)} other {len(oth)} FORCE_AUDIO_IF_SHORT={os.environ.get("FORCE_AUDIO_IF_SHORT")}', flush=True)
    for cost, move, c, P in rew:
        print(f'  rewindow-queue cost={cost:.1f} #1={C._win(P, "xENmcMSvZFI")} n={len(P)}', flush=True)

    for pass_name, queue in (('rewindow', rew), ('other', oth)):
        print(f'=== pass {pass_name} ===', flush=True)
        for cost, move, c, P in queue:
            got = try_one(ctx, cost, move, c, P, av_a, ban, pass_name)
            if got is True:
                sys.exit(0)
            if got == 'stop':
                break

    part = PLAN_OUT.replace('.json', '_r1g_partial.json')
    res = dict(all_ok=False, len_min=0, error='unresolved', tests={'audio': False})
    # Keep p16 as the recorded partial; do not pretend a short or unaudited rewindow is the plan.
    hp = R.write_repair_out(part, plan, res, hist, False)
    print('wrote partial', part, hp, 'tries', n[0], 'closest',
          [h for h in hist if h.get('all_ok')][:6], flush=True)
    sys.exit(2)


if __name__ == '__main__':
    main()
