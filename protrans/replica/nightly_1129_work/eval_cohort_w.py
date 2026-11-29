"""eval_cohort.py with an explicit worker count (joint renders hold ~2.4 GB per worker; 4 workers + another job OOM-killed workers at 1:42 AM)"""
import json, os, sys
sys.path.insert(0, '/workspace/mixes/protrans')
import paths, run_admitted_tune as T, eval_cohort as E
variant, rules_p, workers = sys.argv[1], sys.argv[2], int(sys.argv[3])
rules = json.load(open(rules_p)); recs = T.load_recs()
rows = T.run_set_checkpointed(recs, rules, variant, variant[:6], workers=workers)
sm = T.summarize(rows); v2 = E.summary_v2(rows)
fams = {}
for r in rows:
    f = (r.get('pick') or {}).get('fam'); fams[f] = fams.get(f, 0) + 1
out = dict(variant=variant, v3=dict(train=sm['train_mean'], test=sm['test_mean'], n=sm['n'], n_fail=sm['n_fail']), v2=dict(train=v2['train_mean'], test=v2['test_mean']), fams=fams, by_dj=sm['by_dj'])
json.dump(out, open(os.path.join(paths.RESULTS, f'eval_{variant}.json'), 'w'), indent=2)
print('RESULT ' + json.dumps(out), flush=True)
