"""Run resid_sync on blend 0 of each single-pair meta (held-out dev27 renders + the two flam pairs). usage: run_list.py out.json meta..."""
import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resid_sync as R
out = {}
for m in sys.argv[2:]:
    k = os.path.basename(m)[:-10]
    out[k] = R.run(m, [0])[0]
    json.dump(out, open(sys.argv[1], 'w'), indent=1, default=float)
