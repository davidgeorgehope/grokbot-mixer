#!/usr/bin/env python3
"""Repair Mix 12 real audio-gate fails only (#9 tail, #12 bassgap, #16 late-in_bass/tail).

Does not loosen any test. Known Mix-11-same phrase-exit tail flags on unchanged windows
(#2, #5, #7) and the 11 ms mid-blend align flag on unchanged #1 are not treated as
repair culprits (see gate_diag Mix 11 comparison). The official full gate is run after.

Incremental acceptance: official repair() requires the whole-plan dry to be all_ok before
it keeps a one-pair move. With several real audio fails that cannot be fixed by one
move, that never accepts a partial fix. A candidate is accepted when every *changed*
seam passes and the set of remaining real fails shrinks (other original failing windows
may still be open). Tests are not loosened; the official full gate still runs after.
"""
import json, os, sys, time
sys.path.insert(0, '/workspace/mixes/src2')
os.chdir('/workspace/mixes/src2')
import repair as R
import plan_search as PS
import blend_gate as BG

PLAN_IN = os.environ.get('PLAN_IN', '/workspace/mixes/src2/plan_mix12.json')
PLAN_OUT = '/workspace/mixes/src2/plan_mix12_r1.json'
BANFILE = '/workspace/mixes/mix12/window_ban.json'
# Remaining real fails on PLAN_IN (p12 already rewindowed #12 Remedy>White Lies).
CULPRITS = [
    ('kKu3fIOTiHk', 'EpHrodtTiK0', 'tail'),       # #9 real hole
    ('6JmrdpH1B5M', 'J3oTRY7AdE4', 'tail'),     # #16 Haven late-in_bass
]
# Original windows whose clip-gate fails we will not chase (harness / 1ms-over align).
HARNESS_KEEP = {
    ('xENmcMSvZFI', 'HpfQ0bus688'): ['n', 144, None, 48, 32],  # #1 align -11ms
    ('HpfQ0bus688', '3f-XOhfDhxk'): ['n', 160, None, 32, 32],  # #2 tail shy 5.4
    ('n1dOiesZS1g', 'AC3eEHeLd8A'): ['n', 224, None, 0, 16],  # #5 tail shy 3.7
    ('F1NCnCxyhqc', 'OYzCe1T_Gpg'): ['n', 144, None, 16, 16],  # #7 tail shy 3.9/3.1
    # Official render-mix12b v4 gate (10:00) passed these ( #17 only mix-level P1/true-peak ).
    # A later clip re-gate flickered test_mixdown_beats_aligned; do not chase if the window is unchanged.
    ('J3oTRY7AdE4', 'YFMvngI33oE'): ['n', 160, None, 32, 16],
    ('YFMvngI33oE', 'SqzxwPEa-DI'): ['la', 112, 96, 48, 16],
}

# Already-tried bad window (r12): #9 la 208/192 made E4/N1/bassgap/tail worse.
EXTRA_BADWIN = {
    ('kKu3fIOTiHk', 'EpHrodtTiK0', ('la', 208, 192, 32, 16)),
}

def _win(plan, a):
    for p in plan:
        if p['id'] == a:
            return p.get('out_win')
    return None

def _pairs(plan):
    return {(plan[i]['id'], plan[i+1]['id']): plan[i].get('out_win') for i in range(len(plan)-1)}

def seeded_badwin():
    s = set(EXTRA_BADWIN)
    if os.path.exists(BANFILE):
        SB = json.load(open(BANFILE))
        for k, vs in SB.items():
            a, b = k.split('>', 1)
            for w in vs:
                s.add((a, b, tuple(w)))
    return s

_ST = {
    'baseline': True,
    'open': None,   # set of (a,b) still open after last accepted plan
    'last_pairs': None,
    'ctx': None,
}

def selective_audio_dry(plan, tag):
    """Metadata dry must be all_ok and >= MIN_LEN. Audio-gate fails on unchanged
    harness windows are ignored. Unchanged still-open real fails are ignored for
    *candidate* acceptance (incremental), but the baseline dry of PLAN_IN is only
    all_ok when nothing real remains. Changed seams and new pairs must pass."""
    res = PS.dry(plan, tag)
    if not res or res.get('error') or not res.get('all_ok') or res.get('len_min', 0) < R.MIN_LEN:
        return res
    jobs = int(os.environ.get('PFW') or os.environ.get('NPAR') or 1)
    ok, RR = BG.gate_dry_plan(plan, 9.0, jobs=jobs, tag=tag + 'a')
    ac = []
    for i, r in sorted(RR.items()):
        if r.get('ok'):
            continue
        chk = (r.get('blend_fails') or [{}])[0].get('check') or (r.get('mix_level') or [{}])[0].get('check') or 'audio'
        code = R.TEST_CODES.get(chk, chk)
        ac.append((r['a'], r['b'], code))
    cur_pairs = _pairs(plan)
    last_pairs = _ST['last_pairs'] or {}
    open_pairs = _ST['open']
    keep = []
    ignored = []
    for a, b, code in ac:
        w = cur_pairs.get((a, b))
        hw = HARNESS_KEEP.get((a, b))
        if hw is not None and w == hw:
            print(f'  (ignore unchanged harness flag {a}>{b} {code})', flush=True)
            ignored.append((a, b, code, 'harness'))
            continue
        if (not _ST['baseline']) and open_pairs is not None and (a, b) in open_pairs and last_pairs.get((a, b)) == w:
            print(f'  (ignore unchanged open fail {a}>{b} {code})', flush=True)
            ignored.append((a, b, code, 'open'))
            continue
        keep.append((a, b, code))
        # A changed (or new) window that still fails is proven bad for later picks.
        ctx = _ST.get('ctx')
        if ctx is not None and w is not None:
            ctx.badwin.add((a, b, tuple(w)))
    keep_pairs = {(a, b) for a, b, _ in keep}
    # All real fails still present (including unchanged open ones)
    all_real = {(a, b) for a, b, _ in ac if not any(x[0]==a and x[1]==b and x[3]=='harness' for x in ignored)}
    if _ST['baseline']:
        _ST['baseline'] = False
        _ST['open'] = set(all_real)
        _ST['last_pairs'] = dict(cur_pairs)
        res_ok = not all_real
        print(f'  selective_audio_dry BASELINE all_ok={res_ok} remaining={sorted(all_real)} jobs={jobs}', flush=True)
    else:
        # Accept if every changed/new seam passed, and remaining real fails shrank (or vanished).
        res_ok = (not keep) and (all_real < _ST['open'] or not all_real)
        if res_ok:
            _ST['open'] = set(all_real)
            _ST['last_pairs'] = dict(cur_pairs)
            print(f'  ACCEPTED incremental remaining={sorted(all_real)}', flush=True)
        print(f'  selective_audio_dry all_ok={res_ok} changed_fails={keep} remaining={sorted(all_real)} jobs={jobs}', flush=True)
    res.setdefault('tests', {})
    res['audio_culprits'] = [(a, b, c) for a, b, c in ac if (a, b) in (all_real if _ST['baseline'] is False else all_real)]
    # For repair's dry_culprits / hist, report the still-open real fails (not just changed).
    # After the baseline branch we already flipped the flag; use all_real.
    res['audio_culprits'] = [(a, b, next((c for x,y,c in ac if x==a and y==b), 'audio')) for a, b in sorted(all_real)]
    res['tests']['audio'] = res_ok
    res['all_ok'] = res_ok
    return res

def main():
    print('PACK', os.environ.get('BAND_EQ_PACK'), flush=True)
    print('BLEND_AUDIO_GATE', os.environ.get('BLEND_AUDIO_GATE'), flush=True)
    print('PLAN_IN', PLAN_IN, flush=True)
    print('culprits', CULPRITS, flush=True)
    table = os.environ.get('PAIR_TABLE', 'pair_table_12.json')
    if not os.path.isabs(table):
        table = os.path.join('/workspace/mixes/src2', table)
    T = json.load(open(table))
    cr = open(os.environ['CRATE_FILE']).read().split()
    for _k, _v in T['tracks'].items():
        _v.setdefault('id', _k)
    ctx = R.Ctx(T, cr, dry=selective_audio_dry, base=PLAN_IN)
    _ST['ctx'] = ctx
    ctx.badwin |= seeded_badwin()
    if os.environ.get('BLEND_AUDIO_GATE') == '1':
        ctx.badwin |= BG.proven_bad_windows()
    print('seeded badwin', len(ctx.badwin), flush=True)
    plan = json.load(open(PLAN_IN))
    P, res, hist = R.repair(plan, list(CULPRITS), ctx, budget_s=float(os.environ.get('REPAIR_BUDGET_S', 5400)), max_dry=int(os.environ.get('REPAIR_MAX_DRY', 40)), tag='m12r1b')
    ok = R.passes(res) and R.resolved(hist)
    # Only write plan_mix12_r1.json when every real culprit is gone (not an incremental mid-state).
    # write_repair_out still persists hist; if not fully resolved, write a partial sidecar.
    if ok and not _ST['open']:
        hp = R.write_repair_out(PLAN_OUT, P, res, hist, ok)
        print(json.dumps(dict(hist=hist, all_ok=res.get('all_ok'), len_min=res.get('len_min'), tests=res.get('tests'), warn=res.get('warn'), resolved=ok), indent=1, default=str))
        print('wrote', PLAN_OUT, 'and', hp, flush=True)
        sys.exit(0)
    part = '/workspace/mixes/src2/plan_mix12_r1_partial.json'
    hp = R.write_repair_out(part, P, res, hist, False)
    print(json.dumps(dict(hist=hist, all_ok=res.get('all_ok'), len_min=res.get('len_min'), tests=res.get('tests'), warn=res.get('warn'), resolved=ok, remaining=sorted(_ST['open'] or [])), indent=1, default=str))
    print('wrote partial', part, 'and', hp, '(culprits remain)', flush=True)
    sys.exit(2)

if __name__ == '__main__':
    main()
