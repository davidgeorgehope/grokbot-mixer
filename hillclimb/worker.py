#!/usr/bin/env python3
"""python3 worker.py <candidate.py path> <seed> <out.json> [heldout|fresh] [threads]  -- one seed of one attempt."""
import os, sys


def pin_math_threads(n=None):
    """Pin BLAS/OpenMP/NumExpr to n threads BEFORE numpy/lightgbm are imported. Unpinned, each seed grabbed every core (research 2026-12-06)."""
    if n is None:
        n = int(sys.argv[5]) if len(sys.argv) > 5 and str(sys.argv[5]).lstrip('-').isdigit() else 2
    n = max(1, int(n))
    for k in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
        os.environ[k] = str(n)
    return n


def main():
    th = pin_math_threads()   # again: env must be set before importing numpy/grader
    import importlib.util, json, time
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import grader
    p, seed, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    which = sys.argv[4] if len(sys.argv) > 4 else 'heldout'
    sys.path.insert(0, os.path.dirname(os.path.abspath(p)))   # the attempt's own train_lib/ snapshot wins
    spec = importlib.util.spec_from_file_location('candidate_under_test', p); cand = importlib.util.module_from_spec(spec); spec.loader.exec_module(cand)
    t = time.monotonic(); tw = time.time(); r = grader.evaluate(cand, seed, which, th)
    r['secs'] = round(time.monotonic() - t, 1)   # budget clock: monotonic (the box wall clock steps by tens of minutes)
    r['secs_wall'] = round(time.time() - tw, 1); r['clock_skew_s'] = round(r['secs_wall'] - r['secs'], 1)   # logged, never judged
    r['math_threads'] = th
    json.dump(r, open(out + '.tmp', 'w')); os.replace(out + '.tmp', out)
    print(json.dumps({k: v for k, v in r.items() if k != 'per'}))


if __name__ == '__main__':
    main()
