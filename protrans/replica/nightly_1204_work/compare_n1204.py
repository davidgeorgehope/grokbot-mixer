"""n1202 side-by-side (copied from n1129; dev arg = path to a measure_*.json): default (ridegate) vs joint arms on dev-27 (official v1/v2 + hard checks + decision error vs pro) and
tonight's fresh pairs (eval_gate: hard checks + decision error vs pro). CIs: paired bootstrap grouped by mix (dev27), by pair (fresh, 2 mixes).
usage: compare_n1129.py <out.json> dev:<label>=<measure_tag> ... fresh:<label>=<gate_variant> ..."""
import json, os, sys, collections, glob
import numpy as np
H = '/workspace/mixes/protrans/replica'; sys.path.insert(0, H); sys.path.insert(0, os.path.dirname(H))
import picker_1119 as P
sys.path.insert(0, os.path.join(H, 'prefs_1127')); import census as C
B = lambda x: 8 if x <= 11 else 16 if x <= 23 else 32
FEAT = '/workspace/mixes/protrans/corpus_v2/features'
def feat(i): return json.load(open(os.path.join(FEAT, i + '.json')))
def built():
    import ridegate_live as R
    return {r['id']: r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')}
def boot(d, groups, n=4000):
    d = np.asarray(d, float); g = np.asarray(groups); ug = sorted(set(g)); rng = np.random.RandomState(20261202)
    idx = {u: np.where(g == u)[0] for u in ug}; bs = []
    for _ in range(n):
        pick = rng.choice(ug, len(ug)); ii = np.concatenate([idx[u] for u in pick]); bs.append(d[ii].mean())
    return [round(float(d.mean()), 2), round(float(np.percentile(bs, 2.5)), 2), round(float(np.percentile(bs, 97.5)), 2)]
def final_win(pk):
    rg = pk.get('rg') or {}; jv = rg.get('joint_verify') or {}
    w = jv.get('replaced_by') or jv.get('final_win') or pk.get('win')
    if isinstance(w, dict): w = w.get('win')
    return list(w)
args = sys.argv[2:]; out = {'dev27': {}, 'fresh': {}, 'o33': {}}; BR = None; per = {'dev27': {}, 'fresh': {}, 'o33': {}}
for a in args:
    kind, rest = a.split(':', 1); lab, tag = rest.split('=', 1)
    if kind == 'dev':
        BR = BR or built()
        d = json.load(open(tag))
        rows = {r['id']: r for r in d['rows'] if 'v1' in r}; picks = d['picks']; P_ = {}
        for i, r in rows.items():
            b = BR[i]; w = final_win(picks[i]); X = int(w[4]); ex, cu = int(w[1]) - X + 1, int(w[3]) + 1
            ee = P.acc_err(ex, b['pro_out'], P.bnd_a(b['sa'])); ce = P.acc_err(cu, b['pro_in'], P.bnd_b(b['sb']))
            rg = picks[i].get('rg') or {}
            P_[i] = dict(v1=r['v1'], v2=r['v2'], hf=bool(r['hc']['hard_fail']), clash=bool(r['hc'].get('beat_clash')), hole=bool(r['hc'].get('bass_hole')), pump=bool(r['hc'].get('pumping')),
                         exit_err=ee, cue_err=ce, place=ee + ce, len=B(X), pro_len=B(float(b.get('pro_ov') or 16)), style=C.style(b['sa'], b['sb'], int(w[1]) - X, int(w[3]), X),
                         pro_style=C.style(b['sa'], b['sb'], int(round(b['pro_out'])) - 1, int(round(b['pro_in'])) - 1, int(round(float(b.get('pro_ov') or 16)))),
                         src=rg.get('joint_src') or ('ridegate' if picks[i].get('fam') == 'ridegate_live' else picks[i].get('fam')),
                         mix=i.rsplit('__', 1)[0], win=w, lows_hole_flag=bool(r.get('lows_hole_flag')))
            P_[i]['hf_or_lhole'] = P_[i]['hf'] or P_[i]['lows_hole_flag']
        per['dev27'][lab] = P_
    elif kind == 'o33':
        BR = BR or built()
        rows = {}
        for l in open(f'/workspace/mixes/protrans/results/score_ckpt/{tag}.jsonl'):
            r = json.loads(l)
            if not r.get('error'): rows[r['id']] = r
        hj = f'{H}/nightly_1129_work/hcinject_{tag}.json'; HCJ = json.load(open(hj))['rows'] if os.path.exists(hj) else {}
        P_ = {}
        for i, r in rows.items():
            b = BR[i]; w = r['pick']['win']; X = int(w[4]); ee = P.acc_err(int(w[1]) - X + 1, b['pro_out'], P.bnd_a(b['sa'])); ce = P.acc_err(int(w[3]) + 1, b['pro_in'], P.bnd_b(b['sb']))
            h = (HCJ.get(i) or {}).get('clean') or {}
            P_[i] = dict(v1=r['score']['score'], v2=r['score'].get('score_v2'), hf=bool(h.get('clash') or h.get('hole') or h.get('pump') or h.get('van')), clash=bool(h.get('clash')), hole=bool(h.get('hole')), pump=bool(h.get('pump')),
                         exit_err=ee, cue_err=ce, place=ee + ce, len=B(X), pro_len=B(float(b.get('pro_ov') or 16)), style=C.style(b['sa'], b['sb'], int(w[1]) - X, int(w[3]), X),
                         pro_style=C.style(b['sa'], b['sb'], int(round(b['pro_out'])) - 1, int(round(b['pro_in'])) - 1, int(round(float(b.get('pro_ov') or 16)))),
                         src=r['pick'].get('fam'), mix=i.rsplit('__', 1)[0], win=w, split=r.get('split'))
        per['o33'][lab] = P_
    else:
        p = f'{H}/gate_ckpt/{tag}.jsonl'; rows = {}
        for l in open(p):
            r = json.loads(l)
            if not r.get('error'): rows[r['id']] = r
        P_ = {}
        for i, r in rows.items():
            f = feat(i); sa, sb = f['track_a']['sections'], f['track_b']['sections']; w = r['win']; X = int(w[4])
            ov = f.get('overlap_bars') or 16; pd = f['pro_decision']
            h = r['hard']
            _ee = P.acc_err(int(w[1]) - X + 1, pd['outgoing_exit_bar'], P.bnd_a(sa)); _ce = P.acc_err(int(w[3]) + 1, pd['incoming_cue_bar'], P.bnd_b(sb))
            P_[i] = dict(hf=bool(h['hard_fail']), clash=bool(h.get('beat_clash')), hole=bool(h.get('bass_hole')), pump=bool(h.get('pumping')),
                         exit_err=P.acc_err(int(w[1]) - X + 1, pd['outgoing_exit_bar'], P.bnd_a(sa)), cue_err=_ce, place=_ee + _ce,
                         exit_raw=r['err']['exit'], cue_raw=r['err']['cue'], place_raw=r['err']['exit'] + r['err']['cue'], ov_err=r['err'].get('overlap'), swap_err=r['err'].get('swap'),
                         fade_err=(r.get('fade_err') or {}).get('mean') if isinstance(r.get('fade_err'), dict) else r.get('fade_err'),
                         len=B(X), pro_len=B(float(ov)), style=C.style(sa, sb, int(w[1]) - X, int(w[3]), X), mix=r['mix'], win=w,
                         pro_style=C.style(sa, sb, int(round(pd['outgoing_exit_bar'])) - 1, int(round(pd['incoming_cue_bar'])), int(round(ov))),
                         src=(r.get('replica') or {}).get('joint_src') if isinstance(r.get('replica'), dict) else None, fam=r.get('fam'))
        per['fresh'][lab] = P_
def summ(P_, ids, base=None):
    v = lambda k: [P_[i][k] for i in ids if P_[i].get(k) is not None]
    o = dict(n=len(ids))
    for k in ('v1', 'v2', 'place', 'exit_err', 'cue_err', 'place_raw', 'ov_err', 'swap_err', 'fade_err'):
        if v(k): o[k] = round(float(np.mean(v(k))), 2)
    for t in (4, 8, 16):
        o[f'exit_hit{t}'] = round(float(np.mean([P_[i]['exit_err'] <= t for i in ids])), 2); o[f'cue_hit{t}'] = round(float(np.mean([P_[i]['cue_err'] <= t for i in ids])), 2)
    o['hard_fails'] = sum(P_[i]['hf'] for i in ids); o['hf_ids'] = sorted(i for i in ids if P_[i]['hf'])
    o['lows_hole_flags'] = sum(bool(P_[i].get('lows_hole_flag')) for i in ids); o['hf_kinds'] = dict(clash=sum(P_[i]['clash'] for i in ids), hole=sum(P_[i]['hole'] for i in ids), pump=sum(P_[i]['pump'] for i in ids))
    o['len_hit'] = round(float(np.mean([P_[i]['len'] == P_[i]['pro_len'] for i in ids])), 2)
    c = collections.Counter(P_[i]['len'] for i in ids); o['len_mix'] = {x: round(c[x] / len(ids), 2) for x in (8, 16, 32)}
    c = collections.Counter(P_[i]['pro_len'] for i in ids); o['pro_len_mix'] = {x: round(c[x] / len(ids), 2) for x in (8, 16, 32)}
    c = collections.Counter(P_[i]['style'] for i in ids); o['style_mix'] = {s: round(c[s] / len(ids), 2) for s in ('drop>drop', 'drop>in', 'out>drop', 'out>in')}
    c = collections.Counter(P_[i]['pro_style'] for i in ids); o['pro_style_mix'] = {s: round(c[s] / len(ids), 2) for s in ('drop>drop', 'drop>in', 'out>drop', 'out>in')}
    o['src'] = dict(collections.Counter(str(P_[i].get('src')) for i in ids))
    if base is not None:
        g = [P_[i]['mix'] if True else i for i in ids]
        for k in ('v1', 'v2', 'place', 'exit_err', 'cue_err', 'place_raw', 'ov_err'):
            if all(P_[i].get(k) is not None and base[i].get(k) is not None for i in ids):
                o[f'd_{k}'] = boot([P_[i][k] - base[i][k] for i in ids], g if SET in ('dev27', 'o33') or os.environ.get('GROUP_MIX') else ids)
        o['new_hf'] = sorted(i for i in ids if P_[i]['hf'] and not base[i]['hf']); o['cleared_hf'] = sorted(i for i in ids if base[i]['hf'] and not P_[i]['hf'])
        o['changed_windows'] = sum(P_[i]['win'] != base[i]['win'] for i in ids)
    return o
for SET in ('dev27', 'fresh', 'o33'):
    labs = list(per[SET])
    if not labs: continue
    ids = sorted(set.intersection(*[set(per[SET][l]) for l in labs])); base = per[SET][labs[0]]
    for l in labs:
        out[SET][l] = summ(per[SET][l], ids, None if l == labs[0] else base)
json.dump(dict(summary=out, per_pair=per), open(sys.argv[1], 'w'), indent=1, default=str)
for SET in out:
    for l, o in out[SET].items():
        print(SET, l, json.dumps({k: v for k, v in o.items() if k not in ('hf_ids',)}, default=str))
