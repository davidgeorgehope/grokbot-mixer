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
import loop_guard as LG

def main(pick_id, base_variant, cands):
    tag = 'd' + time.strftime('%m%d')
    recs = T.load_recs(); by = {r['id']: r for r in recs}
    pick = by[pick_id]
    rules = json.load(open(paths.RULES))
    W = int(os.environ.get('DAILY_WORKERS') or LG.size_workers())  # sized to free RAM at launch (loop_guard.size_workers)
    base_rows = T.run_set_checkpointed(recs, rules, base_variant, 'bx', workers=W)
    base = T.summarize(base_rows)
    GUARD = LG.LoopGuard('daily').start(base_rows, rules, base)  # lock grader, fence scope, ratchet+noise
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
        GUARD.begin(best['name'])
        rows = T.run_set_checkpointed(recs, trial, f'{tag}_{best["name"]}', f'{tag}f{best["name"][:5]}', workers=W)
        sm = T.summarize(rows)
        v = GUARD.judge(best['name'], trial, rows, sm)  # held-out overfit check + strict ratchet + noise + grader lock + fence
        ok = v.keep
        best.update(train_mean=sm['train_mean'], test_mean=sm['test_mean'], by_dj=sm['by_dj'], kept=ok, why=v.reason)
        tune.log_row(dict(name=f'{tag}_{best["name"]}', delta=best['delta'], cohort_ids=sorted(by),
                          scorer_version=score.SCORER_VERSION, train_mean=sm['train_mean'], test_mean=sm['test_mean'],
                          by_dj=sm['by_dj'], kept=ok, floor_test=base['test_mean'], why=best['why'], daily=tag))
        if ok:
            GUARD.commit_rules(trial, reason=f'{tag}_{best["name"]}')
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
    # 2026-11-29 list (base b1129_base: current ridegate+LOCK+PUMP default, 34.17/33.91, 33 admitted, 0 fails; rules.json unchanged).
    # Pick joe_syntax_hospital__14 (London Elektricity - Meteorites (Danny Byrd Remix) -> Logistics - Closer): next unused TRAIN in
    # load_recs order (hybrid_minds_ukf__00 already heard 11-19). Ours (default) ridegate_live ['n',144,None,16,16]: A 144-160
    # (A's breakdown, right at the hint), cue B 16, 16 bars; 21.88. Pro: drop-over-drop, A 176-192 (16 bars into A's drop 2),
    # B in at bar ~36 (4 bars into B's drop 1), bass swap 1 bar after entry, 16-bar overlap.
    # r1: general knobs toward drop-over-drop / mid-drop exits / looser hint, all existing off-by-default flags.
    # r1 result (results/daily_2026-11-29_r1.json): all 8 (DATA_LIMITS, SECTION_EXIT, both, DROP_SWAP, DROPCAND, EXITPOS,
    # hint 0.05, near_hint 48) left the pick at 21.88 (ridegate_live keeps its own window). Diag: ours A 128-144 = A's
    # breakdown (touches A's slowdown/half-time), B 16-32 intro.
    # r2: knobs that reach the ridegate path or the render: early exit / linger shift+guard, slow-pair exit, bass swap timing,
    # pro fade, BAND_EQ, rate-limited level comp.
    # r2 result (results/daily_2026-11-29_r2.json): LINGER_SHIFT lifted the pick 21.88->32.81 but full cohort train
    # 34.17->36.09, held-out 33.91->32.76 (overfit, reverted). LINGER_GUARD 28.87 (nat_short), PRO_FADE 25.45, BAND_EQ 25.13;
    # RIDEGATE_EE / SLOWPAIR_EXIT / BASS_SWAP_BARS 1 / SWAP_POS 0.05 / LEVEL_COMP+RATE left it at 21.88.
    # r3: give the runner-up (LINGER_GUARD) its own full-cohort held-out check.
    # 2026-11-30: pick hybrid_minds_ukf__23 (only unused admitted TRAIN left). base b1130_base = current rules.json (BAND_EQ=1).
    # 2026-12-01: every admitted TRAIN pick has had a daily round except hybrid_minds_ukf__00 (heard only in the 11-19
    # default-vs-epg_drop engine A/B, never in a pro daily round), so it is today's pick. base b1201_base = current rules.json
    # + rules_env DEFAULTS (rules_env changed 11-30 23:53, so b1130_base is not reused). DROP_SWAP / PRO_FADE dropped from
    # the list: DROP_SWAP is no longer a forwarded rules key (11-29 flag audit) and PRO_FADE cannot run with BAND_EQ.
    # 2026-12-02: admitted TRAIN pool was exhausted, so new TRAIN pairs were admitted through admit.process_mix
    # (Technimatic @ Liquicity Festival 2025, official chapters; research_1202/daily/ingest_technimatic.py). Pick is the
    # first admitted new pair. base b1202_base = current rules.json on the grown cohort. BASS_WAIT dropped (cannot run
    # with BAND_EQ by design) and BAND_EQ_ADAPTIVE dropped (known pack_v5_adaptive hard fails, reverted 12-01).
    # Added BAND_EQ_LATE_HANDOFF (12-01 research flag) and two general length/hint knobs.
    CANDS = [
        ('data_limits', {'DATA_LIMITS': 1}),
        ('section_exit', {'SECTION_EXIT': 1}),
        ('linger_guard', {'LINGER_GUARD': 1}),
        ('linger_shift', {'LINGER_SHIFT': 1}),
        ('exitpos', {'EXITPOS': 1}),
        ('band_eq_late_handoff', {'BAND_EQ_LATE_HANDOFF': 1}),
        ('hint_005', {'hint_weight': 0.05}),
        ('length_pref_8', {'length_pref': 8}),
        ('near_hint_48', {'near_hint_bars': 48}),
    ]
    main(sys.argv[1], sys.argv[2], CANDS)
