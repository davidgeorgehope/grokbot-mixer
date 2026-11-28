#!/usr/bin/env python3
"""Full-mix plan where the joint (ML) picker chooses every blend (JOINT_PICKER=1 as shipped: no fallback, render-verify chain, never the default).

usage: python3 joint_plan.py plan <base_plan.json> <out_plan.json> <decisions.json>
       python3 joint_plan.py gate <plan.json> <decisions.json> <gain> [jobs]      (audio-gate every blend, repair failures with the picker's own next-best)

The base plan only supplies the track order, the track sources and the engine window (the 'default' row the picker is featurized against).
Each blend is decided by protrans/replica/ridegate_live.maybe_apply with JOINT_PICKER=1: the model's own top triple, previews (lock, pump) as
vetoes that move to its next-best, never the default. Context legality (full mix only): the outgoing window may not start before the
previous blend of the same track ended + 16 bars. A blend whose every ranked window is vetoed is reported as 'all_vetoed' and the run stops;
the engine default is never substituted. Output windows carry step flag 'inject' so mix_simple offers them as candidates."""
import json, os, sys, copy, time
sys.path.insert(0, '/workspace/mixes/protrans/replica'); sys.path.insert(0, '/workspace/mixes/protrans'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ENV = {'JOINT_PICKER': '1', 'RIDEGATE': '1', 'RIDEGATE_LOCK': '1', 'RIDEGATE_PUMP': '1'}   # rules.json promotion flags + the joint arm
CLASS_MIN = 12
OWN_PRIMARY = 3   # render-verify budget: the top pick plus its next two own candidates


def _ia_next(w):
    return int(w[3]) + int(w[4])   # the incoming track's blend ends at ib + X


def decide(pack, sections, ids, base, i, ia):
    import ridegate_live as RG
    a, b = ids[i], ids[i + 1]
    cs = []
    hit, dec, _ = RG.maybe_apply(pack, sections.get(a), sections.get(b), base[i].get('out_win'), cs, a_yt=a, b_yt=b, env=dict(ENV), min_exit_start=ia + 16, n_ranked=80, n_alts=79)
    if dec.get('joint_src') == 'all_vetoed' or hit is None:
        return dict(blend=i, a=a, b=b, joint_src='all_vetoed', joint_vetoes=dec.get('joint_vetoes'), win=None, alts=[])
    return dict(blend=i, a=a, b=b, win=list(dec['win']), joint_src=dec.get('joint_src'), joint_margin=dec.get('joint_margin'),
                joint_vetoes=dec.get('joint_vetoes') or [], alts=[list(x) for x in (dec.get('joint_alts') or [])],
                default_win=base[i].get('out_win'), tried=[list(dec['win'])], min_exit_start=ia + 16)


def build_plan(base, decs):
    out = []
    for i, s in enumerate(base):
        d = copy.deepcopy(s); d.pop('out_win', None); d.pop('inject', None)
        if i < len(decs) and decs[i].get('win'):
            d['out_win'] = list(decs[i]['win']); d['inject'] = True
        out.append(d)
    return out


def cmd_plan(base_p, out_p, dec_p):
    import ridegate_live as RG, sections
    base = json.load(open(base_p)); ids = [s['id'] for s in base]
    for k in ('JOINT_FALLBACK', 'JOINT_VERIFY_OFF', 'JOINT_PICKER_OFF', 'RIDEGATE_OFF', 'DATA_LIMITS', 'SECTION_EXIT'):
        assert not os.environ.get(k), f'{k} must be unset (joint as shipped)'
    os.environ.update(ENV)   # ride_preview reads its lock/pump flags from the process env (recreate.py exports rules.json the same way)
    pack = RG.load_pack(RG.pack_path(dict(ENV)))
    decs, ia = [], 0
    for i in range(len(ids) - 1):
        t0 = time.time(); d = decide(pack, sections, ids, base, i, ia); decs.append(d)
        print(f"[{time.strftime('%H:%M:%S')}] blend {i} {d['a']}>{d['b']} {d['joint_src']} win={d.get('win')} default={base[i].get('out_win')} vetoes={[(v['why'], v['win']) for v in d.get('joint_vetoes') or []]} ({time.time()-t0:.0f}s)", flush=True)
        if not d.get('win'):
            print(f'!!! ALL_VETOED blend {i} {d["a"]}>{d["b"]}: no window left from the joint picker; the default is NOT substituted', flush=True); break
        ia = _ia_next(d['win'])
    json.dump(dict(decisions=decs, base=os.path.basename(base_p)), open(dec_p, 'w'), indent=1)
    if len(decs) < len(ids) - 1 or not decs[-1].get('win'):
        sys.exit(3)
    json.dump(build_plan(base, decs), open(out_p, 'w'), indent=1)
    print('wrote', out_p)


def cmd_gate(plan_p, dec_p, gain, jobs):
    import blend_gate as BG, ridegate_live as RG, sections
    plan = json.load(open(plan_p)); J = json.load(open(dec_p)); decs = J['decisions']
    base = json.load(open(os.path.join(os.path.dirname(plan_p) or '.', J['base'])))
    ids = [s['id'] for s in plan]; repairs = []; tally = {}; class_veto = set()   # tally[X] = [blends tried, blends failed]
    for rnd in range(1, 41):
        ok, R = BG.gate_dry_plan(build_plan(plan, decs), gain, jobs=jobs, tag='jm11')
        for i, r in sorted(R.items()):
            print(f"round {rnd} blend {i} {r['a']}>{r['b']} {'PASS' if r['ok'] else 'FAIL'} {sorted({f['check'] for f in r.get('blend_fails') or []})} mix-level {sorted({f['check'] for f in r.get('mix_level') or []})}", flush=True)
        bad = [i for i, r in R.items() if not r['ok']]
        for i, r in R.items():   # evidence-based length-class veto: >= CLASS_MIN distinct blends tried at one X and every one failed the gate
            t = tally.setdefault(int(decs[i]['win'][4]), {}); t[(decs[i]['a'], decs[i]['b'])] = bool(r['ok'])
        for x, t in tally.items():
            if x not in class_veto and len(t) >= CLASS_MIN and not any(t.values()):
                class_veto.add(x); print(f'!!! LENGTH CLASS VETO X={x}: {len(t)}/{len(t)} blends tried at this length failed the audio gate; its remaining windows are skipped (reported)', flush=True)
        if not bad:
            json.dump(dict(decisions=decs, base=J['base'], repairs=repairs, gate_rounds=rnd, length_class_veto=sorted(class_veto)), open(dec_p, 'w'), indent=1)
            print(f'GATE ALL PASS after {rnd} round(s); repairs={len(repairs)}'); return 0
        for i in bad:
            d = decs[i]; why = sorted({f['check'] for f in R[i].get('blend_fails') or []})
            nxt = next((w for w in d['alts'] if w not in d['tried'] and int(w[4]) not in class_veto), None)
            if nxt is None:
                d['joint_src'] = 'all_vetoed'; print(f'!!! ALL_VETOED blend {i} {d["a"]}>{d["b"]}: audio gate failed {why}; the joint picker has no further own candidate', flush=True)
                json.dump(dict(decisions=decs, base=J['base'], repairs=repairs), open(dec_p, 'w'), indent=1); return 4
            repairs.append(dict(blend=i, a=d['a'], b=d['b'], failed=d['win'], failed_checks=why, replaced_by=nxt, own_rank_tried=len(d['tried']) + 1, beyond_primary=len(d['tried']) + 1 > OWN_PRIMARY))
            print(f'repair blend {i}: {d["win"]} failed {why} -> own next-best {nxt} (own candidate #{len(d["tried"]) + 1})', flush=True)
            d['win'] = list(nxt); d['tried'].append(list(nxt)); d['joint_src'] = 'own_after_gate_veto' if len(d['tried']) <= OWN_PRIMARY else 'own_after_gate_veto_repair'
            # the next blend's context moved: re-decide it with the picker if its window now starts too early
            if i + 1 < len(decs):
                ia = _ia_next(d['win'])
                if decs[i + 1].get('win') and int(decs[i + 1]['win'][1]) - int(decs[i + 1]['win'][4]) < ia + 16:
                    os.environ.update(ENV); pack = RG.load_pack(RG.pack_path(dict(ENV)))
                    nd = decide(pack, sections, ids, base, i + 1, ia); print(f'context change: re-decided blend {i + 1}: {nd.get("win")}', flush=True)
                    if not nd.get('win'): d['joint_src'] = 'all_vetoed'; return 4
                    decs[i + 1] = nd
    return 5


def cmd_final(plan_p, dec_p, out_p):
    plan = json.load(open(plan_p)); J = json.load(open(dec_p))
    assert all(d.get('win') and d.get('joint_src') != 'all_vetoed' for d in J['decisions']), 'a blend is all_vetoed: no plan'
    json.dump(build_plan(plan, J['decisions']), open(out_p, 'w'), indent=1); print('wrote', out_p)


if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'final': cmd_final(*sys.argv[2:5]); sys.exit(0)
    if c == 'plan': cmd_plan(*sys.argv[2:5])
    elif c == 'gate': sys.exit(cmd_gate(sys.argv[2], sys.argv[3], float(sys.argv[4]), int(sys.argv[5]) if len(sys.argv) > 5 else 2))
