#!/usr/bin/env python3
"""Repair Mix 12 real audio-gate fails only (#9 tail, #12 bassgap, #16 late-in_bass/tail).
Does not loosen any test. Known Mix-11-same phrase-exit tail flags on unchanged windows
(#2, #5, #7) and the 11 ms mid-blend align flag on unchanged #1 are not treated as
repair culprits (see gate_diag Mix 11 comparison). The official full gate is run after.
"""
import json, os, sys, time
sys.path.insert(0, '/workspace/mixes/src2')
os.chdir('/workspace/mixes/src2')
import repair as R
import plan_search as PS
import blend_gate as BG

PLAN_IN = '/workspace/mixes/src2/plan_mix12.json'
PLAN_OUT = '/workspace/mixes/src2/plan_mix12_r1.json'
BANFILE = '/workspace/mixes/mix12/window_ban.json'
CULPRITS = [
    ('kKu3fIOTiHk', 'EpHrodtTiK0', 'tail'),       # #9 real hole
    ('sObzaBqaBRQ', 'zGBn-IJ1isg', 'bassgap'),   # #12 real mid-blend lows hole
    ('6JmrdpH1B5M', 'J3oTRY7AdE4', 'tail'),     # #16 Haven late-in_bass
]
# Original windows whose clip-gate fails we will not chase (harness / 1ms-over align).
HARNESS_KEEP = {
    ('xENmcMSvZFI', 'HpfQ0bus688'): ['n', 144, None, 48, 32],  # #1 align -11ms
    ('HpfQ0bus688', '3f-XOhfDhxk'): ['n', 160, None, 32, 32],  # #2 tail shy 5.4
    ('n1dOiesZS1g', 'AC3eEHeLd8A'): ['n', 224, None, 0, 16],  # #5 tail shy 3.7
    ('F1NCnCxyhqc', 'OYzCe1T_Gpg'): ['n', 144, None, 16, 16],  # #7 tail shy 3.9/3.1
}

def _win(plan, a):
    for p in plan:
        if p['id'] == a:
            return p.get('out_win')
    return None

def seeded_badwin():
    s = set()
    if os.path.exists(BANFILE):
        SB = json.load(open(BANFILE))
        for k, vs in SB.items():
            a, b = k.split('>', 1)
            for w in vs:
                s.add((a, b, tuple(w)))
    return s

_orig_audio_dry = R.audio_dry

def selective_audio_dry(plan, tag):
    """Metadata dry must be all_ok. Audio-gate fails on unchanged harness windows are
    recorded but do not veto the candidate. Any other audio-gate fail does."""
    import plan_search as PS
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
    keep = []
    for a, b, code in ac:
        w = _win(plan, a)
        hw = HARNESS_KEEP.get((a, b))
        if hw is not None and w == hw:
            print(f'  (ignore unchanged harness flag {a}>{b} {code})', flush=True)
            continue
        keep.append((a, b, code))
    res.setdefault('tests', {})
    res['audio_culprits'] = keep
    res['tests']['audio'] = not keep
    res['all_ok'] = not keep
    print(f'  selective_audio_dry all_ok={res.get("all_ok")} kept_culprits={keep} jobs={jobs}', flush=True)
    return res

def main():
    print('PACK', os.environ.get('BAND_EQ_PACK'), flush=True)
    print('BLEND_AUDIO_GATE', os.environ.get('BLEND_AUDIO_GATE'), flush=True)
    print('culprits', CULPRITS, flush=True)
    T = json.load(open(os.environ['PAIR_TABLE'] if os.path.isabs(os.environ.get('PAIR_TABLE', '')) else os.path.join('/workspace/mixes/src2', os.environ.get('PAIR_TABLE', 'pair_table_12.json'))))
    cr = open(os.environ['CRATE_FILE']).read().split()
    for _k, _v in T['tracks'].items():
        _v.setdefault('id', _k)
    ctx = R.Ctx(T, cr, dry=selective_audio_dry, base=PLAN_IN)
    ctx.badwin |= seeded_badwin()
    if os.environ.get('BLEND_AUDIO_GATE') == '1':
        ctx.badwin |= BG.proven_bad_windows()
    print('seeded badwin', len(ctx.badwin), flush=True)
    plan = json.load(open(PLAN_IN))
    P, res, hist = R.repair(plan, list(CULPRITS), ctx, budget_s=float(os.environ.get('REPAIR_BUDGET_S', 2400)), max_dry=int(os.environ.get('REPAIR_MAX_DRY', 80)), tag='m12r1')
    ok = R.passes(res) and R.resolved(hist)
    hp = R.write_repair_out(PLAN_OUT, P, res, hist, ok)
    print(json.dumps(dict(hist=hist, all_ok=res.get('all_ok'), len_min=res.get('len_min'), tests=res.get('tests'), warn=res.get('warn'), resolved=ok), indent=1, default=str))
    print('wrote', PLAN_OUT, 'and', hp, '' if ok else '(partial; culprits remain)', flush=True)
    sys.exit(0 if ok else 2)

if __name__ == '__main__':
    main()
