"""2026-12-05 r2: r1 best pick improver length_pref_8 (37.61) overfit on full cohort (held-out 30.23 -> 29.06, reverted).
Give the other two pick improvers their own full-cohort held-out check: length_pref_32 (tied 37.61, a distinct general
knob) and band_eq_highs_ovl (36.58). Keep at most one: held-out must not drop and no new fails; best held-out wins."""
import copy, json, os, sys
sys.path.insert(0, '/workspace/mixes/protrans')
import paths, score, tune
import run_admitted_tune as T
import loop_guard as LG
PICK = 'technimatic_liquicity2025__36'
recs = T.load_recs(); by = {r['id']: r for r in recs}
rules = json.load(open(paths.RULES))
W = int(os.environ.get('DAILY_WORKERS') or LG.size_workers())
base_rows = T.run_set_checkpointed(recs, rules, 'b1205_base', 'bx', workers=W)
base = T.summarize(base_rows)
GUARD = LG.LoopGuard('daily').start(base_rows, rules, base)
out = []
for name, delta in [('length_pref_32', {'length_pref': 32}), ('band_eq_highs_ovl', {'BAND_EQ_HIGHS_OVL': 1})]:
    trial = copy.deepcopy(rules); trial.update(delta)
    GUARD.begin(name)
    rows = T.run_set_checkpointed(recs, trial, f'd1205_{name}', f'd1205r{name[:5]}', workers=W)
    sm = T.summarize(rows)
    v = GUARD.judge(name, trial, rows, sm); ok, why = v.keep, v.reason
    pr = next(r for r in rows if r['id'] == PICK)
    out.append(dict(name=name, delta=delta, train_mean=sm['train_mean'], test_mean=sm['test_mean'], n_fail=sm['n_fail'], by_dj=sm['by_dj'],
                    pick_score=pr['score']['score'], ok=ok, why=why))
    tune.log_row(dict(name=f'd1205r2_{name}', delta=delta, cohort_ids=sorted(by), scorer_version=score.SCORER_VERSION,
                      train_mean=sm['train_mean'], test_mean=sm['test_mean'], by_dj=sm['by_dj'], kept=False, floor_test=base['test_mean'],
                      why=why, daily='d1205'))
    print('R2', name, sm['train_mean'], sm['test_mean'], sm['n_fail'], why, flush=True)
good = [o for o in out if o['ok']]
kept = max(good, key=lambda o: o['test_mean']) if good else None
if kept:
    trial = copy.deepcopy(rules); trial.update(kept['delta']); GUARD.commit_rules(trial, reason=f'd1205r2_{kept["name"]}')
    tune.log_row(dict(name=f'd1205r2_{kept["name"]}_kept', delta=kept['delta'], cohort_ids=sorted(by), scorer_version=score.SCORER_VERSION,
                      train_mean=kept['train_mean'], test_mean=kept['test_mean'], kept=True, floor_test=base['test_mean'], why=kept['why'], daily='d1205'))
json.dump(dict(base=base, tried=out, kept=kept), open(os.path.join(paths.RESULTS, 'daily_2026-12-05_r2.json'), 'w'), indent=2, default=str)
print('R2RESULT', json.dumps(dict(kept=kept and kept['name'], tried=[(o['name'], o['pick_score'], o['train_mean'], o['test_mean']) for o in out])), flush=True)
