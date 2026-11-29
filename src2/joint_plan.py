#!/usr/bin/env python3
"""Full-mix plan where the joint (ML) picker chooses every blend (JOINT_PICKER=1 as shipped: no fallback, render-verify chain, never the default).

  python3 joint_plan.py plan  <base_plan.json> <out_plan.json> <decisions.json>   first decisions (model top pick + its whole ranked list)
  python3 joint_plan.py widen <plan.json> <decisions.json>                         refresh ranked lists (JOINT_WIDE=1 widens exhausted blends); keeps win/tried
  python3 joint_plan.py gate  <plan.json> <decisions.json> <gain> [jobs]           audio-gate every blend; failures move to the picker's own next-best
  python3 joint_plan.py quota <plan.json> <decisions.json> <gain> [jobs]           per-mix length quota priced at the pro rates (DJ-12 quota): X=32 where it costs the model least
  python3 joint_plan.py final <plan.json> <decisions.json> <out_plan.json>

The base plan supplies only the track order, the sources and the engine window (the 'default' row the picker is featurized against).
A blend whose every own window fails is 'all_vetoed': the default is never substituted unless the caller records an explicit, reported
ENGINE_WINDOW_EXCEPTION in the decisions file. Context legality (full mix only, the engine's own bounds): the outgoing window starts >= 16 bars after the
previous blend of that track ended, and ends no earlier than mix_simple's emin (the track's body must play). Output windows carry step flag
'inject' so mix_simple offers them as candidates. Decisions are checkpointed every gate round."""
import json, os, sys, copy, time
sys.path.insert(0, '/workspace/mixes/protrans/replica'); sys.path.insert(0, '/workspace/mixes/protrans'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ENV = {'JOINT_PICKER': '1', 'RIDEGATE': '1', 'RIDEGATE_LOCK': '1', 'RIDEGATE_PUMP': '1'}   # rules.json promotion flags + the joint arm
NRANK = 600                    # the picker's whole ranked triple list, not a top-N cut
CLASS_MIN = 12                 # a length class is vetoed when this many distinct blends tried it and every one failed the gate
PROBE_AFTER, PROBE_K = 12, 12  # a blend with >= 12 failed own candidates is probed 12 at a time on a 2-track slice
OWN_PRIMARY = 3                # render-verify budget in the shipped chain; later picks are labelled repair
ENGINE_EXC = 'ENGINE_WINDOW_EXCEPTION'


def _ia_end(w):
    return int(w[3]) + int(w[4])   # the incoming track's blend ends at ib + X


def emin_end(sections, a, ib_prev, X):
    """mix_simple's earliest exit end for a track that starts at bar ib_prev (its emin rule: 96-X bars or half the remaining body, 16-grid)"""
    S = sections.get(a); e_max = (min(int(S.get('music_end') or S['n_bars']), int(S.get('n_bars') or 10 ** 6)) // 16) * 16
    e = max(ib_prev + 96 - X, ib_prev + int((e_max - ib_prev) * 0.5)); e += (-e) % 16
    return min(e, e_max)


BODY_MIN = 0.5   # test_each_track_gets_its_body min; the planned span reproduces the rendered value (Mix 11 ML KDRPfuZfNYw: planned 0.49 = QA 0.49)


def body_cov(yt, s, e):
    """test_each_track_gets_its_body's measure on the planned span: share of the track's loud bars (src_bars > p75-6) inside [s, e)"""
    import numpy as np
    sys.path.insert(0, '/workspace/mixes/src/tests'); import checks as C
    al = C.src_bars(yt); loud = np.where(al > np.percentile(al, 75) - 6)[0]
    return float(((loud >= s) & (loud < e)).sum()) / max(1, len(loud))


def context(sections, ids, decs, i):
    """(min_exit_start, {X: min_exit_end}, lull check) for blend i given the window chosen for blend i-1"""
    if i == 0 or not decs[i - 1].get('win'):
        ia, ibp = 0, 0
    else:
        w = decs[i - 1]['win']; ia, ibp = _ia_end(w), int(w[3])
    a, b = ids[i], ids[i + 1]
    import lull as LL
    def extra(w):   # mix-level checks the clip gate cannot see, judged on the plan: E4 solo lull (lull.py, ebur128 S per bar) and track body (test's own measure)
        X = int(w[4]); la = [r for r in LL.solo_lull(a, ia, int(w[1]) - X + X // 4) if not (i == 0 and r[0] < 33)]   # solo span + the first quarter of the blend (incoming still ducked): the real lull run   # guardrails skip the first/last 45 s
        in_lull = any(min(int(w[1]) - X + X // 2, bb) - max(int(w[1]) - X, aa) >= 4 for aa, bb in LL.lull_runs(a))   # the blend starts inside the outgoing breakdown (C2/E3/N1 failed 8 of 8 such windows, Mix 11 ML blend 3)
        lb = LL.solo_lull(b, int(w[3]) + X, emin_end(sections, b, int(w[3]), 16) - 16)
        return bool(la or lb or in_lull) or body_cov(a, ibp, int(w[1])) < BODY_MIN
    return ia + 16, {X: emin_end(sections, ids[i], ibp, X) for X in (8, 16, 24, 32)}, extra


def legal(w, ctx):
    return int(w[1]) - int(w[4]) >= ctx[0] and int(w[1]) >= ctx[1].get(int(w[4]), 0) and not (len(ctx) > 2 and ctx[2](w))


def decide(pack, sections, ids, base, i, ctx):
    import ridegate_live as RG, joint_picker as JP
    a, b = ids[i], ids[i + 1]
    hit, dec, _ = RG.maybe_apply(pack, sections.get(a), sections.get(b), base[i].get('out_win'), [], a_yt=a, b_yt=b, env=dict(ENV),
                                 min_exit_start=ctx[0], min_exit_end=ctx[1], n_ranked=NRANK, n_alts=NRANK)
    if dec.get('joint_src') == 'all_vetoed' or hit is None:
        return dict(blend=i, a=a, b=b, joint_src='all_vetoed', joint_vetoes=dec.get('joint_vetoes'), win=None, alts=[], margins={})
    dex, dcue, dX = RG.default_from_win(base[i].get('out_win'))
    r = RG.row_for_render(sections.get(a), sections.get(b), dex, dcue, dX, a_yt=a, b_yt=b)
    rk = JP.decide_live(r, dict(ENV), n_ranked=NRANK)['ranked']
    return dict(blend=i, a=a, b=b, win=list(dec['win']), joint_src=dec.get('joint_src'), joint_margin=dec.get('joint_margin'),
                joint_vetoes=dec.get('joint_vetoes') or [], alts=[list(x) for x in (dec.get('joint_alts') or [])],
                margins={json.dumps(list(c['win'])): c['joint_margin'] for c in rk}, default_win=base[i].get('out_win'), tried=[list(dec['win'])])


def build_plan(base, decs):
    out = []
    for i, s in enumerate(base):
        d = copy.deepcopy(s); d.pop('out_win', None); d.pop('inject', None); d.pop('engine_window_exception', None)
        if i < len(decs) and decs[i].get('win'):
            d['out_win'] = list(decs[i]['win'])
            if str(decs[i].get('joint_src', '')).startswith(ENGINE_EXC): d['engine_window_exception'] = True   # explicit, reported: the picker was all_vetoed here
            else: d['inject'] = True
        out.append(d)
    return out


def _save(dec_p, J, decs, repairs, class_veto, **kw):
    J = dict(J); J.update(decisions=decs, repairs=repairs, length_class_veto=sorted(class_veto), **kw); json.dump(J, open(dec_p, 'w'), indent=1)


def _setup():
    import ridegate_live as RG, sections
    from rules_env import apply_to_environ
    apply_to_environ()  # rules.json defaults (issue #46); explicit env still wins
    os.environ.update(ENV)   # ride_preview reads its lock/pump flags from the process env (recreate.py exports rules.json the same way)
    return RG.load_pack(RG.pack_path(dict(ENV))), sections


def cmd_plan(base_p, out_p, dec_p):
    for k in ('JOINT_FALLBACK', 'JOINT_VERIFY_OFF', 'JOINT_PICKER_OFF', 'RIDEGATE_OFF', 'DATA_LIMITS', 'SECTION_EXIT', 'JOINT_WIDE'):
        assert not os.environ.get(k), f'{k} must be unset (joint as shipped)'
    pack, sections = _setup(); base = json.load(open(base_p)); ids = [s['id'] for s in base]; decs = []
    for i in range(len(ids) - 1):
        d = decide(pack, sections, ids, base, i, context(sections, ids, decs, i)); decs.append(d)
        print(f"[{time.strftime('%H:%M:%S')}] blend {i} {d['a']}>{d['b']} {d['joint_src']} win={d.get('win')} default={base[i].get('out_win')}", flush=True)
        if not d.get('win'):
            print(f'!!! ALL_VETOED blend {i}: no window left from the joint picker; the default is NOT substituted', flush=True); break
    json.dump(dict(decisions=decs, base=os.path.basename(base_p), repairs=[], length_class_veto=[]), open(dec_p, 'w'), indent=1)
    if len(decs) < len(ids) - 1 or not decs[-1].get('win'): sys.exit(3)
    json.dump(build_plan(base, decs), open(out_p, 'w'), indent=1); print('wrote', out_p)


def cmd_widen(plan_p, dec_p):
    """refresh each blend's ranked list + margins to the picker's whole list under the current context; keep win and tried. JOINT_WIDE=1: a blend with
    fewer than PROBE_K untried non-vetoed shipped windows gets the widened generator (every 8-bar exit x cue) and is marked 'widened'."""
    J = json.load(open(dec_p)); base = json.load(open(os.path.join(os.path.dirname(plan_p) or '.', J['base']))); ids = [s['id'] for s in base]
    wide = os.environ.pop('JOINT_WIDE', None); pack, sections = _setup(); veto = set(J.get('length_class_veto') or []) | {8}
    for i, d in enumerate(J['decisions']):
        old = d['win'] or d['tried'][-1]; ctx = context(sections, ids, J['decisions'], i); nd = decide(pack, sections, ids, base, i, ctx)
        d['alts'] = ([nd['win']] if nd.get('win') else []) + nd['alts']; d['margins'] = nd['margins']
        if wide and sum(1 for w in d['alts'] if w not in d['tried'] and int(w[4]) not in veto) < PROBE_K:
            os.environ['JOINT_WIDE'] = '1'; nd = decide(pack, sections, ids, base, i, ctx); os.environ.pop('JOINT_WIDE')
            d['alts'] = ([nd['win']] if nd.get('win') else []) + nd['alts']; d['margins'] = nd['margins']; d['widened'] = True
            print(f'blend {i}: shipped list exhausted -> JOINT_WIDE generator ({len(d["alts"])} windows)', flush=True)
        d['win'] = list(old)
        if d['joint_src'] == 'all_vetoed': d['joint_src'] = 'own_after_gate_veto_repair'
    J['length_class_veto'] = sorted(veto); json.dump(J, open(dec_p, 'w'), indent=1); print('widened', [len(d['alts']) for d in J['decisions']])


def probe_slice(args):
    """audio-gate one candidate window of blend i on a 2-track slice (fast: one pair is scored); the full-plan gate confirms afterwards"""
    import blend_gate as BG
    plan, i, w, gain, tag = args
    a = copy.deepcopy(plan[i]); b = copy.deepcopy(plan[i + 1]); a['tech'] = 'first'; a['out_win'] = list(w); a['inject'] = True; a.pop('engine_window_exception', None)
    b['tech'] = 'blend'; b.pop('out_win', None); b.pop('inject', None); b.pop('engine_window_exception', None)
    f = os.path.join(BG.HERE, f'_pr_{tag}.json'); json.dump([a, b], open(f, 'w'))
    try:
        M = BG.dry_meta(f, tag); r = BG.gate_blend(M, 0, gain, os.environ.get('NUDGE', 'nudge08_r9c.json'))
    finally:
        if os.path.exists(f): os.remove(f)
    return list(w), bool(r['ok']), sorted({x['check'] for x in r.get('blend_fails') or []})


def _fix_context(decs, sections, ids, class_veto, repairs, bt):
    """move any blend whose window is illegal in the context set by the previous blend to its next own legal untried candidate (never the default)"""
    for i, d in enumerate(decs):
        if not d.get('win') or str(d.get('joint_src', '')).startswith(ENGINE_EXC): continue
        ctx = context(sections, ids, decs, i)
        if not legal(d['win'], ctx):
            nw = next((w for w in d['alts'] if w not in d['tried'] and int(w[4]) not in class_veto and legal(w, ctx)), None)
            print(f'context: blend {i} window {d["win"]} illegal after the previous blend -> own next-best {nw}', flush=True)
            if nw is None and backtrack(decs, sections, ids, i, class_veto, repairs, bt): return _fix_context(decs, sections, ids, class_veto, repairs, bt)
            if nw is None: d['joint_src'] = 'all_vetoed'; return False
            d['win'] = list(nw); d['tried'].append(list(nw)); d['joint_src'] = 'own_after_gate_veto_repair'
    return True


def _n_legal(d, ctx, class_veto):
    return sum(1 for w in d['alts'] if int(w[4]) not in class_veto and legal(w, ctx))


def backtrack(decs, sections, ids, i, class_veto, repairs, bt, need=3):
    """blend i has no legal own window left in the context the PREVIOUS blend created (Mix 11 ML blend 3: blend 2's cue 16 makes GgG1Cd9zITE play its 12-bar breakdown solo for
    every exit, so every window fails E4). Instead of stopping, move blend i-1 to the model's best-scored untried own window that leaves blend i at least `need` legal windows,
    and restart blend i from its best-scored legal window (its old failures belonged to the old context). Each blend may be backtracked into 4 times; every move is a recorded repair."""
    p = i - 1
    if p < 0 or bt.get(p, 0) >= 4 or str(decs[p].get('joint_src', '')).startswith(ENGINE_EXC): return False
    dp, di = decs[p], decs[i]; ctxp = context(sections, ids, decs, p); keep = dp['win']
    cands = [w for w in dp['alts'] if w not in dp['tried'] and int(w[4]) not in class_veto and legal(w, ctxp) and int(w[3]) != int(keep[3])]   # a different cue for blend i's outgoing track: that is what changes blend i's context
    cands.sort(key=lambda w: -dp.get('margins', {}).get(json.dumps(list(w)), -1e9))
    for w in cands[:80]:
        dp['win'] = list(w); ci = context(sections, ids, decs, i); n = _n_legal(di, ci, class_veto); dp['win'] = keep
        if n >= need:
            dp['win'] = list(w); dp['tried'].append(list(w)); dp['joint_src'] = 'own_after_backtrack'; bt[p] = bt.get(p, 0) + 1
            leg = sorted([x for x in di['alts'] if int(x[4]) not in class_veto and legal(x, ci)], key=lambda x: -di['margins'].get(json.dumps(list(x)), -1e9))
            di['tried'] = [list(leg[0])]; di['win'] = list(leg[0]); di['joint_src'] = 'own_after_gate_veto_repair'
            repairs.append(dict(blend=p, a=dp['a'], b=dp['b'], failed=keep, failed_checks=['next_blend_has_no_legal_window'], replaced_by=list(w), via='backtrack', for_blend=i, next_blend_legal_windows=n))
            print(f'backtrack: blend {i} has no legal own window -> blend {p} {keep} -> {list(w)} (model next-best; leaves {n} legal windows for blend {i}); blend {i} restarts at {leg[0]}', flush=True)
            return True
    return False


def cmd_gate(plan_p, dec_p, gain, jobs):
    import blend_gate as BG
    from concurrent.futures import ProcessPoolExecutor
    _, sections = _setup(); plan = json.load(open(plan_p)); J = json.load(open(dec_p)); decs = J['decisions']; ids = [s['id'] for s in plan]
    repairs = list(J.get('repairs') or []); tally = {}; class_veto = set(J.get('length_class_veto') or []); bt = {}
    for rnd in range(1, 61):
        if not _fix_context(decs, sections, ids, class_veto, repairs, bt):
            _save(dec_p, J, decs, repairs, class_veto); print('!!! ALL_VETOED (context)', flush=True); return 4
        ok, R = BG.gate_dry_plan(build_plan(plan, decs), gain, jobs=jobs, tag='jm11')
        for i, r in sorted(R.items()):
            print(f"round {rnd} blend {i} {r['a']}>{r['b']} {'PASS' if r['ok'] else 'FAIL'} {sorted({f['check'] for f in r.get('blend_fails') or []})} mix-level {sorted({f['check'] for f in r.get('mix_level') or []})}", flush=True)
        bad = [i for i, r in R.items() if not r['ok']]
        _save(dec_p, J, decs, repairs, class_veto, checkpoint_round=rnd)
        for i, r in R.items():   # evidence-based length-class veto
            t = tally.setdefault(int(decs[i]['win'][4]), {}); t[(decs[i]['a'], decs[i]['b'])] = bool(r['ok'])
        for x, t in tally.items():
            if x not in class_veto and len(t) >= CLASS_MIN and not any(t.values()):
                class_veto.add(x); print(f'!!! LENGTH CLASS VETO X={x}: {len(t)}/{len(t)} blends tried at this length failed the audio gate; its remaining windows are skipped (reported)', flush=True)
        if not bad:
            _save(dec_p, J, decs, repairs, class_veto, gate_rounds=rnd); print(f'GATE ALL PASS after {rnd} round(s); repairs={len(repairs)}'); return 0
        stuck = [i for i in bad if len(decs[i]['tried']) >= PROBE_AFTER and not str(decs[i].get('joint_src', '')).startswith(ENGINE_EXC)]; done = set()
        if stuck:
            jobs_ = []
            for i in stuck:
                ctx = context(sections, ids, decs, i)
                jobs_ += [(plan, i, w, gain, f'p{i}_{k}') for k, w in enumerate([w for w in decs[i]['alts'] if w not in decs[i]['tried'] and int(w[4]) not in class_veto and legal(w, ctx)][:PROBE_K])]
            with ProcessPoolExecutor(jobs) as ex: res = list(ex.map(probe_slice, jobs_))
            by = {}
            for (_, i, *_x), r_ in zip(jobs_, res): by.setdefault(i, []).append(r_)
            for i, rs in by.items():
                d = decs[i]; okr = next((x for x in rs if x[1]), None)
                for w2, _ok, _ch in rs:
                    if w2 not in d['tried']: d['tried'].append(w2)
                print(f'probe blend {i}: {len(rs)} own candidates gated: ' + ('first pass ' + str(okr[0]) if okr else 'none passed ' + str(sorted({c for x in rs for c in x[2]}))), flush=True)
                if okr:
                    repairs.append(dict(blend=i, a=d['a'], b=d['b'], failed=d['win'], replaced_by=okr[0], via='slice_probe')); d['win'] = list(okr[0]); d['joint_src'] = 'own_after_gate_veto_repair'; done.add(i)
        for i in bad:
            if i in done: continue
            d = decs[i]
            if str(d.get('joint_src', '')).startswith(ENGINE_EXC): print(f'!!! blend {i} engine-window exception fails the gate', flush=True); _save(dec_p, J, decs, repairs, class_veto); return 4
            ctx = context(sections, ids, decs, i); why = sorted({f['check'] for f in R[i].get('blend_fails') or []})
            nxt = next((w for w in d['alts'] if w not in d['tried'] and int(w[4]) not in class_veto and legal(w, ctx)), None)
            if nxt is None and backtrack(decs, sections, ids, i, class_veto, repairs, bt): continue
            if nxt is None:
                d['joint_src'] = 'all_vetoed'; print(f'!!! ALL_VETOED blend {i} {d["a"]}>{d["b"]}: audio gate failed {why}; the joint picker has no further own candidate', flush=True)
                _save(dec_p, J, decs, repairs, class_veto); return 4
            repairs.append(dict(blend=i, a=d['a'], b=d['b'], failed=d['win'], failed_checks=why, replaced_by=nxt, own_rank_tried=len(d['tried']) + 1))
            print(f'repair blend {i}: {d["win"]} failed {why} -> own next-best {nxt} (own candidate #{len(d["tried"]) + 1})', flush=True)
            d['win'] = list(nxt); d['tried'].append(list(nxt)); d['joint_src'] = 'own_after_gate_veto' if len(d['tried']) <= OWN_PRIMARY else 'own_after_gate_veto_repair'
    return 5


def cmd_quota(plan_p, dec_p, gain, jobs):
    """DJ-12 quota: pro blend-length shares (data_limits_pro.json len_all) say 32-bar blends are ~31% of pro blends; with 8 vetoed by the gate and every
    pick at 16, set round(share*n) blends to X=32 where the model's own score for its best gate-passing 32-bar window loses least to its current pick."""
    from concurrent.futures import ProcessPoolExecutor
    _, sections = _setup(); plan = json.load(open(plan_p)); J = json.load(open(dec_p)); decs = J['decisions']; ids = [s['id'] for s in plan]
    pro = json.load(open('/workspace/mixes/protrans/replica/datalimits/data_limits_pro.json'))['len_all']; n32 = round(float(pro['32']) * len(decs))
    have = sum(1 for d in decs if d['win'][4] == 32); need = max(0, n32 - have); print(f'pro share of 32-bar blends {pro["32"]:.2f} -> {n32} of {len(decs)}; have {have}', flush=True)
    if need == 0: print('quota met', flush=True); return 0
    jobs_ = []
    for i, d in enumerate(decs):
        if d['win'][4] == 32 or str(d.get('joint_src', '')).startswith(ENGINE_EXC): continue
        ctx = context(sections, ids, decs, i); c32 = [w for w in d['alts'] if int(w[4]) == 32 and legal(w, ctx)]
        c32.sort(key=lambda w: -d['margins'].get(json.dumps(w), -1e9)); jobs_ += [(plan, i, w, gain, f'q{i}_{k}') for k, w in enumerate(c32[:4])]
    with ProcessPoolExecutor(jobs) as ex: res = list(ex.map(probe_slice, jobs_))
    best = {}
    for (_, i, w, *_x), (w2, ok, ch) in zip(jobs_, res):
        print(f'quota probe blend {i} {w2}: {"PASS" if ok else "FAIL " + str(ch)} margin {decs[i]["margins"].get(json.dumps(w2))}', flush=True)
        if ok and (i not in best or decs[i]['margins'][json.dumps(w2)] > best[i][1]): best[i] = (w2, decs[i]['margins'][json.dumps(w2)])
    loss = sorted((decs[i]['margins'].get(json.dumps(decs[i]['win']), 0) - m, i) for i, (w, m) in best.items())
    picked = []
    for l, i in loss[:need]:
        d = decs[i]; w = best[i][0]; J.setdefault('quota', []).append(dict(blend=i, from_=d['win'], to=w, model_score_loss=round(l, 3))); d['win'] = list(w)
        if w not in d['tried']: d['tried'].append(list(w))
        d['joint_src'] = 'own_quota_32'; picked.append((i, round(l, 3)))
    print('quota picks (blend, model score loss):', picked, flush=True)
    _save(dec_p, J, decs, J.get('repairs') or [], set(J.get('length_class_veto') or []))
    return 0 if len(picked) >= need else 6


def cmd_reset_v1(plan_p, dec_p):
    """after the V1 pro-p95 recal: a blend that was moved only because of V1 goes back to the first window the picker ranked that failed ONLY V1 (the model's higher pick,
    now legal). Also lifts the blend-18 ENGINE_WINDOW_EXCEPTION: every blend is the picker's own pick again. Context legality / the full gate re-check everything."""
    J = json.load(open(dec_p)); V = {'V1', 'test_no_vocal_clash'}; moved = []
    for i, d in enumerate(J['decisions']):
        rs = [r for r in J.get('repairs') or [] if r['blend'] == i and r.get('failed_checks') and set(r['failed_checks']) <= V]
        exc = str(d.get('joint_src', '')).startswith(ENGINE_EXC)
        if not rs and not exc: continue
        cands = [r['failed'] for r in rs]
        if not cands:   # exception blend: the picker's best-ranked legal window that is not the default, class-vetoed or already shown to fail for another reason
            fails_other = [r['failed'] for r in J['repairs'] if r['blend'] == i and r.get('failed_checks') and not set(r['failed_checks']) <= V]
            cands = [w for w in d['alts'] if w not in fails_other and int(w[4]) not in set(J.get('length_class_veto') or []) and w != d.get('default_win')][:1]
        if not cands: continue
        new = list(cands[0]); moved.append((i, d['win'], new)); d['win'] = new; d['tried'] = [new]; d['joint_src'] = 'own'
        J['repairs'] = [r for r in J['repairs'] if not (r['blend'] == i and r.get('failed_checks') and set(r['failed_checks']) <= V)]
    J['v1_recal_reset'] = [dict(blend=i, from_=a, to=b) for i, a, b in moved]; json.dump(J, open(dec_p, 'w'), indent=1)
    print('reset to the picker pick (V1 now pro-p95):', [(i, a, b) for i, a, b in moved])


def cmd_final(plan_p, dec_p, out_p):
    plan = json.load(open(plan_p)); J = json.load(open(dec_p))
    assert all(d.get('win') and d.get('joint_src') != 'all_vetoed' for d in J['decisions']), 'a blend is all_vetoed: no plan'   # an explicit ENGINE_WINDOW_EXCEPTION is allowed and reported
    json.dump(build_plan(plan, J['decisions']), open(out_p, 'w'), indent=1); print('wrote', out_p)


if __name__ == '__main__':
    c = sys.argv[1]; a = sys.argv[2:]
    if c == 'plan': cmd_plan(*a[:3])
    elif c == 'widen': cmd_widen(*a[:2])
    elif c == 'reset_v1': cmd_reset_v1(*a[:2])
    elif c == 'final': cmd_final(*a[:3])
    elif c == 'gate': sys.exit(cmd_gate(a[0], a[1], float(a[2]), int(a[3]) if len(a) > 3 else 2))
    elif c == 'quota': sys.exit(cmd_quota(a[0], a[1], float(a[2]), int(a[3]) if len(a) > 3 else 2))
