#!/usr/bin/env python3
"""STAGED pro-p95 recalibration (2026-11-28). Nothing here is applied until someone runs `apply_recal.py apply --mix11-passed` AFTER Mix 11 has passed its render QA on the CURRENT grading.
  build   : recompute src/patches/recal_staged.json from he/summary_mc.json (pro p95 after MC-dip exclusion + anomaly quarantine) and he/g1t_summary.json
  apply   : back up src/guardrails.py and src/build_qa/test_release_mix.py to *.pre_recal, set the thresholds, and switch the grid checks to the local tempo fit
  revert / rollback / apply --rollback : restore the backups (src/guardrails.py and src/build_qa/test_release_mix.py from *.pre_recal)
  check   : print what apply would change (dry run)
Held on purpose: N1_db stays 3.83 (aligned pro p95; the listed-time p95 of 8.2 dB is not an aligned measure and would let Mix 11 plan A's real -7.3 dB N1 at 42:17 through); P1 stays; deck-lag has no pro data yet (needs placed raw decks of pro blends)."""
import os, sys, re, json, shutil
S = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.dirname(S); ROOT = os.path.dirname(SRC)
STAGED = os.path.join(S, 'recal_staged.json'); GR = os.path.join(SRC, 'guardrails.py'); BQ = os.path.join(SRC, 'build_qa', 'test_release_mix.py')
def build():
    A = json.load(open(os.path.join(ROOT, 'he', 'summary_mc.json')))['pro']; B = json.load(open(os.path.join(ROOT, 'he', 'summary.json')))['pro']; T = json.load(open(os.path.join(ROOT, 'he', 'g1t_summary.json')))
    mc = json.load(open(os.path.join(ROOT, 'protrans', 'results', 'mc_dips.json')))['mixes']
    import numpy as np
    mag = np.array([e['mag'] for v in mc.values() if 'err' not in v for e in v['events'] if e['check'] == 'E2'])
    e2 = dict(current=-35, proposed=-35, pro_window_fail_rate=0.025, n_pro_e2_events=int(len(mag)), share_within_3db_of_line=round(float((mag > -38).mean()), 3), share_deeper_than_50=round(float((mag < -50).mean()), 3), pooled_depth_p5=round(float(np.percentile(mag, 5)), 1),
              why='E2 stays at -35: only 2.5%% of pro transition windows fail it. But %.0f%% of pro E2 events sit within 3 dB of the line (quiet melodic passages rippling around it; Dq1euyltNBs, the listener 11:13), so per-mix E2 COUNTS over-fire. Fix is in the anomaly quarantine (E2 counts only below -45 LUFS), not in the E2 limit.' % (100 * float((mag > -38).mean())))
    wm = A['window_metric']; st = dict(
        basis='pro p95 after MC-dip exclusion + quarantine (he/summary_mc.json), per transition window; the only allowed calibration',
        thresholds=dict(
            E1_db=dict(current=6, proposed=wm['E1']['p95'], pro_p95_before_exclusion=B['window_metric']['E1']['p95'], n=wm['E1']['n']),
            E4_bars=dict(current=8, proposed=wm['E4']['p95'], pro_p95_before_exclusion=B['window_metric']['E4']['p95'], n=wm['E4']['n'])),
        grid_tempo_fit=dict(G1_jit_ms=8, G1_abs_ms=15, TOL_DRIFT_MS=10, note='limits unchanged; the grid is judged on a fitted local tempo (src/tempo_fit.py). Pro fail rate rigid-174 -> tempo fit: G1 jump 46.3%% -> %.1f%%, off-grid >15 ms 33.0%% -> %.1f%%, 8-bar grid 42.4%% -> %.1f%%.' % (100 * T['tempo_fit']['jump_gt8'], 100 * T['tempo_fit']['abs_gt15'], 100 * T['tempo_fit']['grid_gt10'])),
        held=dict(E2_lufs=e2, N1_db=dict(current=3.83, listed_time_p95_after_exclusion=A['n1_exact']['step_at']['p95'], why='listed-time steps are not aligned entries; the aligned 33-clip pro p95 is 3.83; 8.2 would miss Mix 11 plan A N1 -7.3 dB at 42:17'),
                  P1=dict(why='delivery policy, not calibrated to pros'), deck_lag=dict(why='no pro measurement exists: needs raw placed decks of pro blends (deckclash3 own-template stat); only 1 pro data point so far')),
        known_ours_faults_still_caught=[dict(fault='Mix 11 plan A N1 level step at 42:17', step_db=-7.3, limit_db=3.83, caught=True)])
    json.dump(st, open(STAGED, 'w'), indent=1); return st
def _patch_text(gr, bq, st):
    e1 = st['thresholds']['E1_db']['proposed']; e4 = st['thresholds']['E4_bars']['proposed']
    gr2 = re.sub(r'E1_db=[\d.]+', f'E1_db={e1}', gr, count=1); gr2 = re.sub(r'E4_bars=[\d.]+', f'E4_bars={e4}', gr2, count=1)
    marker = "ph=[];nb=int(dur/BAR)-2\nfor b in range(0,nb,2):"
    already = "GRID_TEMPO_FIT" in gr
    if marker in gr2:
        i0 = gr2.index(marker); i1 = gr2.index("# V1 vocal clash"); old = gr2[i0:i1]
        wrapped = ("if os.environ.get('GRID_TEMPO_FIT','1')=='1':  # pro-p95 recal 2026-11-28: grid judged on a fitted local tempo, same limits (src/tempo_fit.py)\n"
               "  sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import tempo_fit as TF\n"
               "  for w in TF.grid_windows(on,FR,P.beat_phase):\n    b=int(w['t']/BAR)\n"
               "    if w['dev_ms'] is not None and w['dev_ms']>TH['G1_abs_ms'] and not intentional(b):fail('G1',w['t'],w['t']+2*BAR,f\"master beats {w['dev_ms']:.0f} ms off the local grid\")\n"
               "    if w['jump_ms'] is not None and w['jump_ms']>TH['G1_jit_ms'] and not intentional(b):fail('G1',w['t'],w['t']+2*BAR,f\"beat-phase jump {w['jump_ms']:.0f} ms between adjacent 2-bar windows\")\n"
               "else:\n" + "".join(("  " + l + "\n") if l.strip() else "\n" for l in old.rstrip("\n").split("\n")))
        gr2 = gr2[:i0] + wrapped + gr2[i1:]
    elif already:
        pass
    else:
        raise ValueError('G1 grid anchor missing')
    oldq = "  ref=C.ref_phase();dev=[(b,abs(((p-ref+43)%86.2)-43)) for b in range(0,len(C.bar_rms())-4,8) if (p:=C.phase_ms(b)) is not None]\n"
    newq = ("  import os,sys;sys.path.insert(0,'/workspace/mixes/src')\n  if os.environ.get('GRID_TEMPO_FIT','1')=='1':\n    import tempo_fit as TF,deckpair as P;on,fr=C.onset()\n"
            "    dev=[(int(w['t']/C.BAR),w['dev_ms']) for w in TF.grid_windows(on,fr,P.beat_phase) if w['dev_ms'] is not None]\n  else:\n    " + oldq.lstrip(' '))
    if oldq in bq:
        bq = bq.replace(oldq, newq, 1)
    elif "GRID_TEMPO_FIT" in bq:
        pass
    else:
        raise ValueError('grid test anchor missing')
    return gr2, bq
def check():
    st = json.load(open(STAGED)); gr2, bq2 = _patch_text(open(GR).read(), open(BQ).read(), st); compile(gr2, GR, 'exec'); compile(bq2, BQ, 'exec')
    return st, gr2, bq2
def apply(confirm):
    if not confirm: sys.exit('refusing: pass --mix11-passed once Mix 11 has passed render QA on the current grading')
    st, gr2, bq2 = check()
    for p in (GR, BQ):
        if not os.path.exists(p + '.pre_recal'): shutil.copy(p, p + '.pre_recal')
    open(GR, 'w').write(gr2); open(BQ, 'w').write(bq2); print('applied', json.dumps({k: v['proposed'] for k, v in st['thresholds'].items()}))
def revert():
    for p in (GR, BQ):
        if os.path.exists(p + '.pre_recal'): shutil.copy(p + '.pre_recal', p); print('restored', p)

# ---- V1 recal (2026-11-28, approved by the parent for the listener's standing rule: calibrate to the pro p95 only) ----------------------------
# V1 (two decks singing in the same bar) was "any bar". Pros: protrans/v1_pro_check.py measures it on real pro blends with the harness's own vocal rule;
# the pro per-blend p95 of both-singing bars is the allowed tolerance. One constant, checks.V1_MAX_BARS, read by guardrails V1, test_no_vocal_clash and plan_search.
# Rollback: `apply_recal.py v1-rollback` (restores the .pre_v1 backups) or, with no file change, V1_MAX_BARS=0 in the environment.
V1_FILES = {'checks': os.path.join(SRC, 'tests', 'checks.py'), 'gr': GR, 'bq': BQ, 'ps': os.path.join(ROOT, 'src2', 'plan_search.py')}
def v1_value():
    r = json.load(open(os.path.join(ROOT, 'protrans', 'results', 'v1_pro_check.json'))); return round(float(r['p95']), 2), r
def v1_apply():
    v, r = v1_value()
    for p in V1_FILES.values():
        if not os.path.exists(p + '.pre_v1'): shutil.copy(p, p + '.pre_v1')
    c = open(V1_FILES['checks']).read()
    if 'V1_MAX_BARS' not in c:
        a = "VOC_GAIN=0.3    # ...and the deck's effective vocal gain is above this\n"; assert a in c
        c = c.replace(a, a + f"V1_MAX_BARS=float(os.environ.get('V1_MAX_BARS','{v}'))  # pro p95 of both-singing bars per blend (n={r['n']}, protrans/results/v1_pro_check.json; was 0 = any bar). V1_MAX_BARS=0 rolls back\n"); open(V1_FILES['checks'], 'w').write(c)
    for k in ('gr', 'bq', 'ps'):
        t = open(V1_FILES[k]).read(); n = t.count("c['bars']>=1")
        if n: open(V1_FILES[k], 'w').write(t.replace("c['bars']>=1", "c['bars']>C.V1_MAX_BARS" if k != 'ps' else "c['bars']>C.V1_MAX_BARS"))
    print('V1 applied: tolerance', v, 'bars (pro p95, n=%d)' % r['n'])
def v1_rollback():
    for p in V1_FILES.values():
        if os.path.exists(p + '.pre_v1'): shutil.copy(p + '.pre_v1', p); print('restored', p)
if __name__ == '__main__':
    a = sys.argv[1:] or ['check']
    if a[0] == 'apply-v1': v1_apply() if '--approved-pro-p95' in a else sys.exit('refusing: pass --approved-pro-p95')
    elif a[0] == 'v1-rollback': v1_rollback()
    elif a[0] == 'build': print(json.dumps(build(), indent=1))
    elif a[0] == 'apply' and '--rollback' in a: revert()
    elif a[0] == 'apply': apply('--mix11-passed' in a)
    elif a[0] in ('revert', 'rollback'): revert()
    else:
        st, g, b = check(); print('dry run OK; thresholds', {k: (v['current'], v['proposed']) for k, v in st['thresholds'].items()})
