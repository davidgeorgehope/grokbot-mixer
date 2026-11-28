"""Which pro transitions are kept OUT of pro calibration and pro training (the listener 2026-11-28).
  mc_dip      : the blend window (t_b -40 s .. +40 s) touches an MC dip found by mc_dip.py (+5 s pad)
  quarantine  : the whole pro mix is on results/quarantine.json (pro_anomaly.py: alert density / burst far above the other pros)
  unscanned   : the mix could not be scanned (no audio / download failed / no known source url). Not silently included.
Computed by `python3 protrans/pro_exclusions.py build` -> results/mc_excluded.json {active, ids:{id: reason}, counts}.
Consumers call excluded_ids(); it returns an empty set until the file says active=true, so a build never changes a run in flight."""
import os, sys, json, glob
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, 'results'); OUT = os.path.join(R, 'mc_excluded.json')
WIN = 40.0; PAD = 5.0
def excluded_ids(force=False):
    """ids to keep out. force=True ignores the active flag (pro_pass uses it: it is new and has no run in flight)."""
    if not os.path.exists(OUT): return set()
    j = json.load(open(OUT)); return set(j['ids']) if (j.get('active') or force) else set()
def reasons():
    return json.load(open(OUT))['ids'] if os.path.exists(OUT) else {}
def _rows():
    import mc_dip_corpus as M
    for f in ('accepted.jsonl', 'legacy_33.jsonl'):
        for l in open(os.path.join(H, 'corpus_v2', f)):
            r = json.loads(l); v = r.get('video_id') or M.LEGACY.get(r.get('mix_id')); yield f[:-6], r['id'], v, r['t_b'], r.get('mix_id')
    for r in json.load(open(os.path.join(R, 'admitted.json'))):
        v = (r.get('mix_url') or '').split('=')[-1] or None; yield 'admitted', r['id'], v, r['t_b'], r.get('mix_id')
def build(active=None):
    mc = json.load(open(os.path.join(R, 'mc_dips.json')))['mixes']; q = json.load(open(os.path.join(R, 'quarantine.json')))['quarantined'] if os.path.exists(os.path.join(R, 'quarantine.json')) else {}
    ids = {}; cnt = {}; per = {}
    for src, i, v, tb, mid in _rows():
        c = cnt.setdefault(src, dict(total=0, mc_dip=0, quarantine=0, unscanned=0)); c['total'] += 1; why = None
        m = mc.get(v) if v else None
        if m is None or 'err' in m: why = 'unscanned'
        elif v in q: why = 'quarantine'
        elif any(d['t0'] - PAD < tb + WIN and d['t1'] + PAD > tb - WIN for d in m['dips']): why = 'mc_dip'
        if why: ids[i] = why; c[why] += 1; per[v or str(mid)] = per.get(v or str(mid), 0) + 1
    prev = json.load(open(OUT)) if os.path.exists(OUT) else {}
    json.dump(dict(active=bool(prev.get('active')) if active is None else active, window_s=WIN, pad_s=PAD, ids=ids, counts=cnt, by_mix=per), open(OUT, 'w'), indent=1); return cnt
if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'build': print(json.dumps(build(), indent=1))
    elif a and a[0] == 'activate': build(True); print('active')
    elif a and a[0] == 'deactivate': build(False); print('inactive')
