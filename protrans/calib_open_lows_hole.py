#!/usr/bin/env python3
"""Calibrate the planner's open_lows_hole veto (mix12/veto_windows.py) against real pro blends (pro_pass rule: a check that fails >5% of
pros is SUSPECT and may only be recalibrated to the pro p95).

Pro measurement (corpus_v2 features, MC/quarantine exclusions applied): blend start in the outgoing = pro_decision.outgoing_exit_bar (same
convention as pro_pass._ours: e - X). hole = outgoing drop-section bass - outgoing bass of the section at the blend start
(sections.bass_by_section). "already" = the incoming is cued inside its drop (its bass is already playing).
The veto fires when hole >= HOLE_DB and the incoming bass is not already present.
Writes protrans/results/veto_open_lows_calib.json {hole_db_p95, pro_fire_rate_at_7db, n}. usage: python3 protrans/calib_open_lows_hole.py"""
import json, glob, os, sys
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import pro_exclusions
OUT = os.path.join(H, 'results', 'veto_open_lows_calib.json')
def sec_at(S, bar):
    for p in S.get('phases') or []:
        if p['start'] <= bar < p['end']: return p['name']
def measure():
    ex = pro_exclusions.excluded_ids(force=True); rows = []
    for f in glob.glob(os.path.join(H, 'corpus_v2', 'features', '*.json')):
        d = json.load(open(f))
        if d['id'] in ex or d.get('error'): continue
        pd = d.get('pro_decision') or {}
        if pd.get('outgoing_exit_bar') is None or pd.get('incoming_cue_bar') is None: continue
        A = d['track_a']['sections']; B = d['track_b']['sections']; bba = A.get('bass_by_section') or {}
        s = sec_at(A, pd['outgoing_exit_bar'])
        if not s or 'drop' not in bba or s not in bba: continue
        rows.append(dict(id=d['id'], out_section=s, hole=float(bba['drop']['bass'] - bba[s]['bass']),
                         already=sec_at(B, pd['incoming_cue_bar']) == 'drop'))
    return rows
if __name__ == '__main__':
    R = measure(); na = np.array([r['hole'] for r in R if not r['already']])
    fire7 = float(np.mean([(r['hole'] >= 7.0 and not r['already']) for r in R]))
    p95 = float(np.percentile(na, 95))
    out = dict(n_pro_blends=len(R), n_not_already=int(na.size), hole_db_p50=round(float(np.percentile(na, 50)), 2),
               hole_db_p90=round(float(np.percentile(na, 90)), 2), hole_db_p95=round(p95, 2), pro_fire_rate_at_7db=round(fire7, 4),
               pro_fire_rate_at_p95=round(float(np.mean([(r['hole'] >= p95 and not r['already']) for r in R])), 4),
               note='HOLE_DB=7 fired on real pro blends far above the 5% suspect rate (pros start blends over outros/breakdowns with no bass); recalibrated to pro p95.')
    json.dump(out, open(OUT, 'w'), indent=1); print(json.dumps(out, indent=1))
