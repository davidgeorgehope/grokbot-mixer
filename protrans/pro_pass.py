#!/usr/bin/env python3
"""Pro-blend pass (DJ-17, 2026-11-28): pros are the gold standard, so every eval reports two things next to its own numbers.

 1. PICKERS vs PRO  - how close each arm's decision (exit bar, incoming cue bar, overlap length) is to what the pro did on the SAME pair,
                      with a shuffled-pair null (what a random pro decision scores) so the number has a scale.
 2. CHECKS vs PRO   - for every hard / QA check, the share of real pro blends that FAIL it (protrans/pro_pass_rates.json). A check that
                      fails more than 5% of pros is SUSPECT: a fail on it is weak evidence of a real fault until it is recalibrated
                      to the pro p95 (the only allowed recalibration).

Use from any eval / compare script:
    sys.path.insert(0,'/workspace/mixes/protrans'); import pro_pass
    out['pro_pass'] = pro_pass.report(arms={'default': rows_default, 'sx': rows_sx}, check_fails={'N1': 2, 'P1': 1})
  rows = list of per-pair dicts as in gate_ckpt/*.jsonl (id + 'ours' + optional 'err'), or {id: {'win': [...]}} picks (approximate).
CLI:
    python3 protrans/pro_pass.py picks default=replica/gate_ckpt/n1126f_rgdef.jsonl sx=replica/gate_ckpt/n1128f_sx_r1.jsonl
    python3 protrans/pro_pass.py checks            # table of pro fail rates, suspects first
    python3 protrans/pro_pass.py build-rates       # rebuild pro_pass_rates.json from he/summary.json + calib files
Read-only: changes no threshold."""
import json, os, sys, glob
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(H)
RATES = os.path.join(H, 'pro_pass_rates.json'); FEAT = os.path.join(H, 'corpus_v2', 'features')
SUSPECT_RATE = 0.05

# ---------- pickers vs pro ----------
_pro = {}
def pro_decision(pid):
    """(exit_bar, cue_bar, overlap_bars) of the pro on pair pid, from corpus_v2 features (pro_decision + measured overlap)."""
    if pid not in _pro:
        p = os.path.join(FEAT, pid + '.json'); v = None
        import pro_exclusions   # MC-dip / quarantined / unscanned pro mixes are not mixing: never scored against (empty until activated)
        if os.path.exists(p) and pid not in pro_exclusions.excluded_ids(force=True):
            j = json.load(open(p)); d = j.get('pro_decision') or {}
            if d.get('outgoing_exit_bar') is not None and d.get('incoming_cue_bar') is not None and j.get('overlap_bars') is not None:
                v = (float(d['outgoing_exit_bar']), float(d['incoming_cue_bar']), float(j['overlap_bars']))
        _pro[pid] = v
    return _pro[pid]
def _ours(row):
    """(out_bar, in_bar, overlap, exact). Rendered decision if the row has it, else the window ['n',e,p,ib,X] (blend starts at e-X; approx +-1 bar)."""
    o = row.get('ours')
    if isinstance(o, dict) and o.get('out_bar') is not None: return float(o['out_bar']), float(o['in_bar']), float(o['overlap']), True
    w = row.get('win')
    if w: return float(w[1]) - float(w[4]), float(w[3]), float(w[4]), False
    return None
def pair_errors(pid, row):
    pro = pro_decision(pid); o = _ours(row)
    if pro is None or o is None: return None
    return dict(exit=abs(o[0] - pro[0]), cue=abs(o[1] - pro[1]), overlap=abs(o[2] - pro[2]), exact=o[3])
_null = {}
def null_errors(n=400, seed=7):
    """Error of a RANDOM other pair's pro decision against each pro: the 'no skill' scale for exit / cue / overlap."""
    if 'v' not in _null:
        ids = [os.path.basename(p)[:-5] for p in glob.glob(os.path.join(FEAT, '*.json'))]; D = [pro_decision(i) for i in ids]; D = [d for d in D if d]
        rng = np.random.RandomState(seed); a = np.array(D); idx = rng.randint(0, len(a), (n, 2)); e = np.abs(a[idx[:, 0]] - a[idx[:, 1]])
        _null['v'] = dict(exit=round(float(e[:, 0].mean()), 1), cue=round(float(e[:, 1].mean()), 1), overlap=round(float(e[:, 2].mean()), 1), n_pros=len(D))
    return _null['v']
def to_rows(x):
    """accept jsonl rows list, {id: row}, or measure-json picks {id: {'win': ...}}"""
    if isinstance(x, dict): return [dict(id=k, **(v if isinstance(v, dict) else {})) for k, v in x.items()]
    return list(x)
def score_arm(rows):
    E = [pair_errors(r['id'], r) for r in to_rows(rows)]; E = [e for e in E if e]
    if not E: return dict(n=0)
    g = lambda k: np.array([e[k] for e in E], float)
    return dict(n=len(E), approx_from_window=sum(1 for e in E if not e['exact']),
                exit_err=round(float(g('exit').mean()), 1), cue_err=round(float(g('cue').mean()), 1), overlap_err=round(float(g('overlap').mean()), 1),
                exit_within16=round(float((g('exit') <= 16).mean()), 3), cue_within16=round(float((g('cue') <= 16).mean()), 3), overlap_within8=round(float((g('overlap') <= 8).mean()), 3))
def score_pickers(arms):
    out = {k: score_arm(v) for k, v in arms.items()}; out['_null_random_pro'] = null_errors(); return out

# ---------- checks vs pro ----------
def rates():
    return json.load(open(RATES)) if os.path.exists(RATES) else {}
def annotate(check_fails):
    """check_fails: {check_id: n_fails_in_this_run} -> same plus the pro fail rate and a SUSPECT flag, so a fail on a check that also fails >5% of pros is read as weak evidence."""
    R = rates(); out = {}
    ALIAS = {'N1': 'N1_level_step', 'test_true_peak': 'P1', 'G1': 'G1', 'test_no_unintentional_energy_drops': 'energy_drop', 'test_no_abrupt_cuts': 'abrupt_cut',
             'test_no_bass_gap_in_overlaps': 'bassgap', 'test_no_level_dip_at_swap': 'swapdip', 'test_outgoing_fader_tail_is_gradual': 'ride_tail',
             'bass_hole': 'hardcheck_bass_hole', 'pumping': 'hardcheck_pumping', 'incoming_vanish': 'hardcheck_incoming_vanish', 'beat_clash': 'hardcheck_v2_clash'}
    for c, n in check_fails.items():
        r = R.get(c) or R.get(ALIAS.get(c, '')) or {}
        out[c] = dict(fails=n, pro_fail_rate=r.get('pro_fail_rate'), suspect=bool(r.get('suspect')), pro_n=r.get('n'), unit=r.get('unit'))
    return out
def suspects():
    return {c: r for c, r in rates().items() if r.get('suspect')}   # '_meta' has no 'suspect'
def report(arms=None, check_fails=None):
    out = {}
    if arms: out['pickers_vs_pro'] = score_pickers(arms)
    if check_fails is not None: out['checks_vs_pro'] = annotate(check_fails)
    out['suspect_checks'] = sorted(suspects())
    return out

def build_rates():
    mcp = os.path.join(ROOT, 'he', 'summary_mc.json'); use_mc = os.path.exists(mcp) and os.environ.get('PRO_PASS_MC', '1') == '1'   # summary_mc = with MC-dip exclusion + anomaly quarantine
    S = json.load(open(mcp if use_mc else os.path.join(ROOT, 'he', 'summary.json'))); P = S['pro']; C = P['checks']; R = {}
    S0 = json.load(open(os.path.join(ROOT, 'he', 'summary.json')))['pro']; before = {k: v['window_rate'] for k, v in S0['checks'].items() if 'window_rate' in v}; before['N1_level_step'] = S0['n1_exact']['step_at']['over_3_83']
    def add(cid, rate, n, unit, src, note=''):
        R[cid] = dict(pro_fail_rate=None if rate is None else round(float(rate), 3), n=n, unit=unit, source=src, suspect=bool(rate is not None and rate > SUSPECT_RATE), marginal=bool(rate is not None and rate > SUSPECT_RATE and n and rate - 1.0 / n <= SUSPECT_RATE), note=note)
    nw = P['n_windows']; ns = P['n_sets']
    for cid in ('E1', 'E2', 'E4', 'energy_drop', 'abrupt_cut', 'C1'):
        add(cid, C[cid]['window_rate'], nw, 'pro transition windows (-45..+60 s of the listed entry), no plan excuses', 'he/summary.json 2026-11-28 blind eval')
    add('N1_level_step', P['n1_exact']['step_at']['over_3_83'], P['n1_exact']['step_at']['n'], 'pro listed entries, step at the listed time', 'he/summary.json',
        'at +-1 bar of the listed time: %.0f%%. Listed times are tracklist times, so treat as an upper bound; the 33-clip aligned measure put p95 at 3.83' % (100 * P['n1_exact']['max_pm1bar']['over_3_83']))
    add('P1', C['P1']['sets_with_event'] / ns, ns, 'pro sets (decoded YouTube AAC, true peak > -1 dBTP)', 'he/summary.json', 'delivery policy, not a mixing fault; do not calibrate to pros')
    G = json.load(open(os.path.join(ROOT, 'he', 'g1_summary.json'))); pa, ps = G['pro_all'], G['pro_stable_grid']
    add('G1', pa['jump_gt8'], pa['n'], 'pro 2-bar windows with a >8 ms beat-phase jump vs the rigid 174.000 grid', 'he/g1_summary.json',
        'only %.1f%% of windows fail on the 2 pro sets that really sit at 174 (n=%d); 6 of 8 pro sets run 172-178 BPM or drift, so G1 fails by construction on them (harness assumption, not threshold). Ours: %.1f%%' % (100 * ps['jump_gt8'], ps['n'], 100 * G['ours']['jump_gt8']))
    add('test_global_grid_no_drift', pa['grid8_gt10'], pa['n'], 'pro 8-bar windows >10 ms off the first-phase grid', 'he/g1_summary.json', 'same cause; stable-174 pro sets %.1f%% (limit 3%%), ours %.1f%%' % (100 * ps['grid8_gt10'], 100 * G['ours']['grid8_gt10']))
    gt = os.path.join(ROOT, 'he', 'g1t_summary.json')
    if os.path.exists(gt):   # prepared behind GRID_TEMPO_FIT: same windows, judged against a fitted local tempo instead of a rigid 174.000
        T = json.load(open(gt)); tf = T['tempo_fit']
        add('G1_tempo_fit', tf['jump_gt8'], T['windows'], 'pro 2-bar windows with a >8 ms beat-phase jump, local tempo fit (src/tempo_fit.py), %d pro sets' % T['n_pro_sets'], 'he/g1t_summary.json', 'prepared, not yet the live check; abs >15 ms: %.1f%%; jump p95 %.1f ms (limit 8)' % (100 * tf['abs_gt15'], tf['jump_p95']))
        add('grid_tempo_fit', tf['grid_gt10'], T['windows'], 'pro 2-bar windows >10 ms off their local grid, local tempo fit', 'he/g1t_summary.json', 'prepared; limit 3% of windows per mix')
    # existing 33-clip, deck-aware measurements (already calibrated to the pro p95, so ~5% by construction)
    for cid, src in (('bassgap', 'docs/PRO_CALIBRATION_2026-11-10.md'), ('swapdip', 'docs/PRO_CALIBRATION_2026-11-10.md'), ('N1_33clip_p95', 'docs/PRO_CALIBRATION_2026-11-10.md'), ('ride_tail', 'docs/PRO_CALIBRATION_2026-11-11.md')):
        add(cid, 0.05, 33, '33 admitted pro clips, threshold = pro p95 (5% by construction)', src)
    hc = json.load(open(os.path.join(H, 'replica', 'hardcheck_calib.json')))
    rows = np.array(list(hc['rows'].values()), float)
    for j, (cid, p95) in enumerate((('hardcheck_bass_hole', hc['lows_dip_p95']), ('hardcheck_pumping', hc['pump_p95']), ('hardcheck_incoming_vanish', hc['incoming_vanish_p95']))):
        add(cid, float((rows[:, j] > p95).mean()), len(rows), '33 pro clips, threshold = pro p95', 'protrans/replica/hardcheck_calib.json')
    v2 = json.load(open(os.path.join(H, 'replica', 'hardcheck_v2_calib.json')))['dev']['pro_fa_loo']
    add('hardcheck_v2_hole', v2['hole'], v2['n'], '33 pro clips, leave-one-out false-alarm rate', 'protrans/replica/hardcheck_v2_calib.json')
    add('hardcheck_v2_clash', v2['clash'], v2['n'], '33 pro clips, leave-one-out false-alarm rate', 'protrans/replica/hardcheck_v2_calib.json')
    NR = ['X1', 'F1', 'L1', 'K1', 'V1', 'R1', 'T1', 'S1', 'E3', 'J1', 'O1', 'C2', 'bass_swap tests', 'beat_lag', 'ears backbeats', 'halfbeat', 'drums_only', 'few_beatless', 'echo_out tests', 'variety tests']
    for c in NR: R[c] = dict(pro_fail_rate=None, n=0, unit='not runnable on a pro set (needs decks / plan / stems / crossfader log)', source='he report', suspect=False)
    if use_mc:
        for k, v in R.items():
            if k in before: v['rate_before_mc_exclusion'] = round(float(before[k]), 3)
        R['_meta'] = dict(mc_exclusion=True, note='rates recomputed with MC-dip windows removed and quarantined mixes dropped (protrans/mc_dip.py, pro_anomaly.py)')
    json.dump(R, open(RATES, 'w'), indent=1); return R

if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or a[0] == 'checks':
        for c, r in sorted(((k, v) for k, v in rates().items() if not k.startswith('_')), key=lambda kv: (not kv[1]['suspect'], kv[1]['pro_fail_rate'] is None, kv[0])):
            print(f"{('suspect?' if r.get('marginal') else 'SUSPECT ') if r['suspect'] else '        '}{c:28s} pro fail {('%.1f%%' % (100*r['pro_fail_rate'])) if r['pro_fail_rate'] is not None else 'n/a':>7}  n={r['n']:<4} {r['unit'][:70]}")
    elif a[0] == 'build-rates': build_rates(); print('wrote', RATES)
    elif a[0] == 'picks':
        arms = {}
        for kv in a[1:]:
            k, p = kv.split('=', 1); p = p if os.path.isabs(p) else os.path.join(ROOT, p)
            arms[k] = [json.loads(l) for l in open(p)] if p.endswith('.jsonl') else json.load(open(p)).get('picks', {})
        print(json.dumps(score_pickers(arms), indent=1))

def markdown(rep):
    """short markdown block for nightly/daily/compare summaries"""
    L = ['### Pro pass (pros are the gold standard)']
    P = rep.get('pickers_vs_pro')
    if P:
        L += ['| arm | n | exit err (bars) | cue err | overlap err | exit within 16 | cue within 16 |', '|---|---|---|---|---|---|---|']
        for k, v in P.items():
            if k.startswith('_') or not v.get('n'): continue
            L.append(f"| {k} | {v['n']} | {v['exit_err']} | {v['cue_err']} | {v['overlap_err']} | {v['exit_within16']:.0%} | {v['cue_within16']:.0%} |")
        z = P.get('_null_random_pro')
        if z: L.append(f"| random pro decision (null) | {z['n_pros']} | {z['exit']} | {z['cue']} | {z['overlap']} | | |")
    C = rep.get('checks_vs_pro')
    if C:
        L += ['', '| check | fails this run | pro fail rate | read as |', '|---|---|---|---|']
        for c, v in C.items():
            pr = '' if v['pro_fail_rate'] is None else f"{v['pro_fail_rate']:.1%}"
            read = 'SUSPECT: pros fail it too, weak evidence' if v['suspect'] else ('no pro data (needs decks/plan)' if v['pro_fail_rate'] is None else 'trustworthy (pros pass it)')
            L.append(f"| {c} | {v['fails']} | {pr} | {read} |")
    L.append('\nSuspect checks (> 5% of pro blends fail): ' + ', '.join(rep.get('suspect_checks') or ['none']))
    return '\n'.join(L)
