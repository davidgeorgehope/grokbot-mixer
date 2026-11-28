"""One daily pro-transition round (blind recreation of one unused TRAIN pick).

Baseline = an existing full-cohort checkpoint scored with the current rules.json.
Tries general-rule variants on the pick only; the best pick improver gets a
full-cohort run and is kept iff the held-out mean does not drop (and no new
fails). Writes results/daily_<date>.json. Clip export + log.jsonl are done
by the caller after reviewing the result.
"""
from __future__ import annotations
import copy, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths, score, tune
import run_admitted_tune as T

def main(pick_id, base_variant, cands):
    tag = 'd' + time.strftime('%m%d')
    recs = T.load_recs(); by = {r['id']: r for r in recs}
    pick = by[pick_id]
    rules = json.load(open(paths.RULES))
    base_rows = T.run_set_checkpointed(recs, rules, base_variant, 'bx')
    base = T.summarize(base_rows)
    bpick = next(r for r in base_rows if r['id'] == pick_id)['score']['score']
    print(f'BASE pick={bpick} train={base["train_mean"]} test={base["test_mean"]}', flush=True)
    tried = []
    for name, delta in cands:
        trial = copy.deepcopy(rules); trial.update(delta)
        rows = T.run_set_checkpointed([pick], trial, f'{tag}p_{name}', f'{tag}{name[:6]}', workers=1)
        r = rows[0]
        s = None if r.get('error') else r['score']['score']
        print(f'  pick {name} {delta}: {s} {(r.get("pick") or {}).get("fam")}', flush=True)
        tried.append(dict(name=name, delta=delta, pick_score=s, pick_fam=(r.get('pick') or {}).get('fam'), kept=False))
    best = max((t for t in tried if t['pick_score'] is not None and t['pick_score'] > bpick + 1e-9),
               key=lambda t: t['pick_score'], default=None)
    kept = None
    for t in tried:
        if t is not best:
            t['why'] = 'pick score did not improve (no full-cohort run)' if (t['pick_score'] or 0) <= bpick else 'not the best pick improver (no full-cohort run)'
    if best:
        trial = copy.deepcopy(rules); trial.update(best['delta'])
        rows = T.run_set_checkpointed(recs, trial, f'{tag}_{best["name"]}', f'{tag}f{best["name"][:5]}')
        sm = T.summarize(rows)
        ok = (sm['test_mean'] is not None and sm['test_mean'] + 1e-9 >= base['test_mean']
              and sm['n_fail'] <= base['n_fail'])
        best.update(train_mean=sm['train_mean'], test_mean=sm['test_mean'], by_dj=sm['by_dj'], kept=ok,
                    why=(f'held-out held {base["test_mean"]} -> {sm["test_mean"]}' if ok
                         else f'overfit: held-out dropped {base["test_mean"]} -> {sm["test_mean"]}'))
        tune.log_row(dict(name=f'{tag}_{best["name"]}', delta=best['delta'], cohort_ids=sorted(by),
                          scorer_version=score.SCORER_VERSION, train_mean=sm['train_mean'], test_mean=sm['test_mean'],
                          by_dj=sm['by_dj'], kept=ok, floor_test=base['test_mean'], why=best['why'], daily=tag))
        if ok:
            json.dump(trial, open(paths.RULES, 'w'), indent=2)
            kept = dict(name=best['name'], delta=best['delta'], summary=sm,
                        pick_row=next(r for r in rows if r['id'] == pick_id))
    out = dict(tag=tag, pick_id=pick_id, base_variant=base_variant, base=base, pick_before=bpick,
               base_pick_row=next(r for r in base_rows if r['id'] == pick_id),
               tried=tried, kept=kept, rules_after=json.load(open(paths.RULES)))
    json.dump(out, open(os.path.join(paths.RESULTS, f'daily_{time.strftime("%Y-%m-%d")}.json'), 'w'), indent=2, default=str)
    print('RESULT', json.dumps(dict(before=bpick, kept=kept and kept['name'],
                                    tried=[(t['name'], t['pick_score']) for t in tried])), flush=True)
    # standard per-blend diagnostic figure for the pick under the rules now in place (generate-only, never fails the round)
    try:
        import daily_diag
        d = daily_diag.make(pick_id, f'daily_{time.strftime("%Y-%m-%d")}')
        print('DIAG', d['png'], 'half-beat', 'FAIL' if (d.get('halfbeat') or {}).get('fail') else 'ok', flush=True)
        pv = d.get('provsours') or {}  # 2026-11-19: pro pick vs ours table + PNG (goes in the daily note)
        print('PROVSOURS', pv.get('md'), pv.get('png'), pv.get('error') or '', flush=True)
        if pv.get('md'): print(open(pv['md']).read(), flush=True)
    except Exception as e:
        print('DIAG skipped:', type(e).__name__, str(e)[-200:], flush=True)

if __name__ == '__main__':
    # 2026-11-28 list (base lcb_1127: current ridegate+LOCK+PUMP default, 34.17/33.91, 33 admitted, 0 fails; rules.json unchanged since).
    # Pick joe_syntax_hospital__09 (Camo & Krooked - Dusk To Dawn -> Danny Byrd - B.R.I.S.T.O.L ft. MC Risky): next unused TRAIN
    # in load_recs order (hybrid_minds_ukf__00 was already heard in the 11-19 A/B). Ours (default) nat_short ['n',192,None,16,16]:
    # A 176-192 (end of drop 2, skips A's 7-bar outro), cue B 16, 16 bars; score 28.36 (v2 30.42).
    # Pro: A plays to its end (A 194.9-198.9, outro), B from its very start (bar -0.4, intro), ~4-bar blend; B's drop 28 bars later.
    # r1: general knobs toward shorter / tail-of-track blends plus exit-placement flags; one pick render each.
    # r1 result (results/daily_2026-11-28_r1.json): length_pref_8 lifted the pick 28.36->33.52 (nat_long, B from bar 0) but the
    # full cohort dropped train 34.17->33.41 and held-out 33.91->31.90 (overfit, reverted). PRO_FADE 26.70; the other 8 knobs left
    # the pick at 28.36 (BASS_SWAP_BARS/SECTION_EXIT/OUTRO_QC/EXITPOS/hint/RIDEGATE renders bit-identical to base on this window).
    # r2: milder length / structure / family-weight knobs.
    CANDS = [
        ('length_pref_12', {'length_pref': 12}),
        ('near_hint_16', {'near_hint_bars': 16}),
        ('fam_prior_06', {'family_prior_w': 0.6}),
        ('long_solo_8', {'LONG_SOLO': 8}),
        ('struct_0', {'STRUCT': 0}),
    ]
    main(sys.argv[1], sys.argv[2], CANDS)
