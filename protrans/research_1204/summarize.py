"""Summarize resid_sync outputs -> eval/summary.json + printed table."""
import json, glob, os, collections
H = os.path.dirname(os.path.abspath(__file__)); E = os.path.join(H, 'eval'); S = {}
def rows_of(p):
    d = json.load(open(p)); return d['rows'] if 'rows' in d else list(d.values())
for p in sorted(glob.glob(os.path.join(E, 'rs_*.json'))):
    name = os.path.basename(p)[3:-5]; R = [r for r in rows_of(p) if 'error' not in r]; err = len(rows_of(p)) - len(R)
    off = collections.Counter('clash' if r['official_lag'] is not None else 'none' for r in R)
    mine = collections.Counter(r['before']['state'] for r in R)
    why = collections.Counter(r['before'].get('why') for r in R if r['before']['state'] == 'unverified')
    cross = collections.Counter(f"official_{'clash' if r['official_lag'] is not None else 'none'}->{r['before']['state']}" for r in R)
    cl = [dict(blend=r['blend'], a=r['a'], b=r['b'], before=r['before']['lag_ms'], after=(r.get('after') or {}).get('lag_ms'), after_state=(r.get('after') or {}).get('state'),
               official_before=r['official_lag'], official_after=r.get('after_official')) for r in R if r['before']['state'] == 'clash']
    S[name] = dict(n=len(R), errors=err, official=dict(off), resid=dict(mine), unverified_why=dict(why), cross=dict(cross), clash_rows=cl,
                   aligned_abs_lag_ms=sorted(round(abs(r['before']['lag_ms']), 1) for r in R if r['before']['state'] == 'aligned'))
json.dump(S, open(os.path.join(E, 'summary.json'), 'w'), indent=1, default=float)
print(json.dumps(S, indent=1, default=float))
