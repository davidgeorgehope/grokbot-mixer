#!/usr/bin/env python3
"""How often does the joint picker fall back to the default? Decision-level census (no renders).

Per pair: the model's own best triple vs the engine default window, the confidence margin (best score minus the
default's, nats), what the old rule (JOINT_FALLBACK=1: abstain unless margin > tau) did and what the new rule does
(always its own pick; a lock/pump veto moves to its next-best). The locked holdout is never read.
usage: python3 joint_fallback_rate.py  -> joint_work/fallback_rate.json"""
import json, os, sys, collections
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.path.insert(0, os.path.dirname(H))
import ridegate_live as R, joint_picker as JP, ride_preview as RP

def groups(rows):
    dev27 = [p['id'] for p in json.load(open(os.path.join(H, 'nightly_1125_work/profade_fit/dev27_pairs.json')))]
    fresh18 = [json.loads(l)['id'] for l in open(os.path.join(H, 'gate_ckpt/n1127f_joint_r1fix.jsonl'))]
    by = lambda s: [i for i, r in rows.items() if r['set'] == s]
    return {'today daily 11-28 (joe_09)': ['joe_syntax_hospital__09'], 'daily 11-27 (joe_00)': ['joe_syntax_hospital__00'],
            'dev27 (11-27 fair re-render)': dev27, 'fresh18 (11-27 fair re-render)': fresh18,
            'official 33 (protrans)': by('protrans'), 'fresh 100': by('fresh'), 'dev 1001 (in-sample for the model)': by('dev')}

def classify(r, yt, previews=True):
    tau = JP.load_live()[1]
    d = JP.decide_live(r, {'JOINT_FALLBACK': '1'})
    n = JP.decide_live(r, {})
    out = dict(margin=d['joint_margin'], old=d['joint_src'], tau=tau)
    a, b = yt.split('|') if (yt and previews) else (None, None)
    vet = []; used = None
    for c in n['ranked']:
        w = c['win']; v = None
        if a:
            if not RP.preview_lock(a, b, w).get('ok', True): v = 'lock'
            elif not RP.pump_preview(r['sa'], r['sb'], a, b, w).get('ok', True): v = 'pump'
        if v: vet.append(v); continue
        used = c; break
    out['vetoes'] = vet
    out['new'] = 'all_vetoed' if used is None else ('own_is_default' if used['joint_is_engine_window'] else ('own_after_veto' if vet else 'own'))
    out['new_win'] = (used or n['ranked'][0])['win']
    return out

def main():
    rows = {r['id']: r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')}
    yts = R._yt_keys(); res = {}; cache = {}
    print('tau', JP.load_live()[1], flush=True)
    for g, ids in groups(rows).items():
        co = collections.Counter(); cn = collections.Counter(); per = {}
        for i in ids:
            if i not in rows: co['missing'] += 1; continue
            if i not in cache:
                cache[i] = classify(rows[i], yts.get(i), previews=g.startswith(('today', 'daily', 'dev27', 'fresh18')))
                RP._AUDIO.clear(); RP._ST.clear()   # previews decode audio: do not let the cache grow
            per[i] = cache[i]; co[cache[i]['old']] += 1; cn[cache[i]['new']] += 1
        n = sum(co.values()); res[g] = dict(n=n, old=dict(co), new=dict(cn), per=per)
        f = lambda c: {k: f'{v} ({v/n:.0%})' for k, v in sorted(c.items())}
        print(f'\n{g}  n={n}\n  old rule (tau): {f(co)}\n  new rule      : {f(cn)}', flush=True)
    json.dump(res, open(os.path.join(H, 'joint_work/fallback_rate.json'), 'w'), indent=1, default=str)

if __name__ == '__main__':
    main()
