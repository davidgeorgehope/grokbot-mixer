#!/usr/bin/env python3
"""General anomaly quarantine for pro mixes (the listener 2026-11-28 9:37). Separate from the MC-dip detector: that one names a cause (a DJ/MC talking),
this one does not guess. A pro mix whose level alerts (E1 hole, E2 near-silence, E4 long sag, same formulas and thresholds as he/harness_blind.py,
parsed from src/guardrails.py) are far denser than the other pros, or arrive in a burst, is quarantined WHOLE from calibration and training and
put on a review list for the listener (short clip + PNG per mix; cause left open).
  level_alerts(wav)  -> dict(dur_s, events=[{check,t,t_end,mag}], tp)       (runs ffmpeg ebur128 once; ~100x realtime)
  quarantine(mixes)  -> {video_id: {...}}  mixes = {vid: {dur, events, dips}}; alerts inside an MC dip (+-5 s) and that dip's time are removed first.
Data-driven rule: density = alerts per clean hour, burst = most alerts in any 5-minute window. A mix is quarantined when
density > max(p95, Q3 + 3*IQR) of all scanned pro mixes (a Tukey 'far outlier' fence) OR burst > the same fence on bursts. G1/grid alerts are left out on purpose
(a rigid 174 BPM grid fails on any mix at another tempo; that is a harness artefact, not a mix anomaly)."""
import os, re, subprocess, json
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(H)
G = open(os.path.join(ROOT, 'src', 'guardrails.py')).read()
# guardrails.TH references `_os` (its `import os as _os`). eval runs in this module's globals, which do not define that name.
TH = eval(re.search(r'^TH=(dict\(.*?\))\s*#', G, re.M).group(1), dict(globals(), _os=os))
BAR = 4 * 60 / 174.0
E2_FLOOR = TH['E2_lufs'] - 10.0   # an E2 run counts toward ANOMALY density only when it is >= 10 dB under the E2 line: 46% of all pro E2 events sit within 3 dB of -35 LUFS
                                  # (quiet melodic passages rippling around the line; the listener 11:13: Dq1euyltNBs was exactly that), only 13% are deeper than -50. The E2 check itself is unchanged.
VERDICTS = os.path.join(H, 'results', 'quarantine_verdicts.json')   # {video_id: {verdict: 'excluded'|'reinstated', note, by}}  the listener's ear overrides the detector
def _runs(m):
    i = 0; n = len(m)
    while i < n:
        if m[i]:
            j = i
            while j < n and m[j]: j += 1
            yield i, j; i = j
        else: i += 1
def level_alerts(path):
    o = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    L = np.array([(float(x), float(m), float(s)) for x, m, s in re.findall(r't:\s*([\d.]+)\s+TARGET.*?M:\s*(-?[\d.]+|-inf)\s+S:\s*(-?[\d.]+)', o.replace('-inf', '-120'))])
    if len(L) < 100: return dict(dur_s=0, events=[], err='no ebur128 output')
    tL, Mo, St = L[:, 0], L[:, 1], L[:, 2]; dur = float(tL[-1]); ev = []
    med30 = np.array([np.median(St[max(0, i - 150):i + 150]) for i in range(len(St))])
    for i, j in _runs((St < med30 - TH['E1_db']) & (tL > 8) & (tL < dur - 8)):
        k = i + int(np.argmin(St[i:j])); ev.append(dict(check='E1', t=round(float(tL[i]), 1), t_end=round(float(tL[j - 1]), 1), mag=round(float(med30[k] - St[k]), 1)))
    for i, j in _runs((Mo < TH['E2_lufs']) & (tL > 5) & (tL < dur - 5)):
        ev.append(dict(check='E2', t=round(float(tL[i]), 1), t_end=round(float(tL[j - 1]), 1), mag=round(float(Mo[i:j].min()), 1)))
    medall = float(np.median(St[(tL > 45) & (tL < dur - 45)]))
    for i, j in _runs((St < medall - TH['E4_db']) & (tL > 45) & (tL < dur - 45)):
        if tL[j - 1] - tL[i] > TH['E4_bars'] * BAR: ev.append(dict(check='E4', t=round(float(tL[i]), 1), t_end=round(float(tL[j - 1]), 1), mag=round(float((tL[j - 1] - tL[i]) / BAR), 1)))
    tp = re.search(r'Peak:\s+(-?[\d.]+)', o[o.rfind('Summary'):].split('True peak')[1]) if 'True peak' in o[o.rfind('Summary'):] else None
    return dict(dur_s=round(dur, 1), events=ev, tp=float(tp.group(1)) if tp else None)
def verdicts():
    return json.load(open(VERDICTS)) if os.path.exists(VERDICTS) else {}
def clean(rec, pad=5.0):
    """events and hours left after removing MC-dip windows (+-pad)"""
    dips = rec.get('dips') or []; ev = [e for e in rec.get('events', []) if (e['check'] != 'E2' or e['mag'] < E2_FLOOR) and not any(e['t'] < d['t1'] + pad and e['t_end'] > d['t0'] - pad for d in dips)]
    hrs = (rec.get('dur', 0) - sum(d['t1'] - d['t0'] + 2 * pad for d in dips)) / 3600.0
    return ev, max(hrs, 1e-3)
def burst(ev, win=300.0):
    ts = sorted(e['t'] for e in ev); b = 0
    for i, t in enumerate(ts): b = max(b, sum(1 for u in ts[i:] if u < t + win))
    return b
def quarantine(mixes, min_hours=0.4):
    stats = {}
    for v, r in mixes.items():
        if not r.get('dur') or 'events' not in r or r['dur'] / 3600 < min_hours: continue
        ev, h = clean(r); stats[v] = dict(n=len(ev), hours=round(h, 2), density=len(ev) / h, burst=burst(ev), by_check={c: sum(1 for e in ev if e['check'] == c) for c in ('E1', 'E2', 'E4')})
    d = np.array([s['density'] for s in stats.values()]); b = np.array([s['burst'] for s in stats.values()])
    fence = lambda x: max(np.percentile(x, 95), np.percentile(x, 75) + 3 * (np.percentile(x, 75) - np.percentile(x, 25)))
    fd, fb = float(fence(d)), float(fence(b)); out = {}
    for v, s in stats.items():
        s['flag'] = [w for w, c in (('density', s['density'] > fd), ('burst', s['burst'] > fb)) if c]
        if s['flag']: out[v] = dict(s, source='detector', verdict=None)
    V = verdicts(); reinstated = {}
    for v, x in V.items():
        if x['verdict'] == 'reinstated': reinstated[v] = dict(stats.get(v, {}), detector_flagged=v in out, note=x.get('note')); out.pop(v, None)
        elif x['verdict'] == 'excluded': out[v] = dict(stats.get(v, {}), flag=(out.get(v) or {}).get('flag', []), source='david' if v not in out else 'detector+david', verdict='excluded', note=x.get('note'))
    return dict(fence_density=round(fd, 2), fence_burst=round(fb, 1), median_density=round(float(np.median(d)), 2), p95_density=round(float(np.percentile(d, 95)), 2),
                n_mixes=len(stats), stats={k: dict(s, density=round(s['density'], 2)) for k, s in stats.items()}, quarantined={k: dict(s, density=round(s.get('density', 0), 2)) for k, s in out.items()}, reinstated=reinstated, e2_floor_lufs=E2_FLOOR)
