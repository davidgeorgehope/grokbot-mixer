#!/usr/bin/env python3
"""Run test_outgoing_audio_tail_never_drops_abruptly logic with exemption numbers.
Does not change thresholds. Usage: python3 tail_compare.py META_PATH [blend_indices or all]
"""
import json, os, sys, numpy as np
sys.path.insert(0, '/workspace/mixes/src2')
sys.path.insert(0, '/workspace/mixes/src/tests')
sys.path.insert(0, '/workspace/mixes/src/build_qa')
os.chdir('/workspace/mixes/src2')
import engine as E
import beatmelody as BMX

# argv: META [OUT.json] [--only 1,2,5]
argv=sys.argv[1:]
only=None; outp='/tmp/tail_rows.json'
META=argv[0]; rest=argv[1:]
i=0
while i<len(rest):
    if rest[i]=='--only' and i+1<len(rest):
        only=[int(x) for x in rest[i+1].split(',') if x!='']
        i+=2
    else:
        if rest[i].endswith('.json'):
            outp=rest[i]
        i+=1
M = json.load(open(META))
print('META', META)
print('engine', M.get('engine'), 'beq', (M.get('band_eq') or {}).get('version'),
      'eq_mode', M.get('eq_mode'), 'len_min', round(M.get('len_sec', 0)/60, 2),
      'n_trans', len(M['trans']), flush=True)
BS = E.BS

def db(sig, d0, k):
    sl = sig[int((k-d0)*BS):int((k-d0+1)*BS)]
    if len(sl) == 0:
        return -120.0
    return float(10*np.log10(np.mean(sl**2)+1e-12))

def phrase_exit(x):
    if x is None or x < 0:
        return False
    r = int(x) % 8
    return r == 0 or r >= 6

rows = []
for i, t in enumerate(M['trans']):
    if only is not None and i not in only:
        continue
    A = next(d for d in M['decks'] if d['id']==t['a'] and d['start_bar'] < t['start_bar']+1 and not d.get('acap'))
    B = next(d for d in M['decks'] if d['id']==t['b'] and not d.get('acap') and d['start_bar'] <= t['start_bar']+1)
    y = E.render_deck(A)
    dry = E.render_deck(dict(A, auto={}))
    yb = E.render_deck(B)
    d0 = A['start_bar']; b0 = B['start_bar']
    ks = list(range(int(t['start_bar']), int(t['end_bar'])))
    G = [db(y, d0, k) - db(dry, d0, k) for k in ks]
    ref = db(y, d0, t['start_bar']-1)
    L = [db(y, d0, k) - ref for k in ks]
    full = db(yb, b0, t['end_bar']+4)
    # outgoing fader last bars
    ga = np.array(A['auto'].get('gain') or [[0,1],[1,1]], float)
    X = int(t['end_bar']-t['start_bar'])
    drops = []
    for k in range(1, len(G)):
        cond = L[k-1] > -20 and G[k]-G[k-1] < -6 and L[k]-L[k-1] < -6
        if not cond:
            continue
        mb = int(t['start_bar'])+k
        j = int(mb-d0)
        sb = A['full_map'][j][0] if 0 <= j < len(A['full_map']) else -1
        rel = mb-int(t['start_bar'])
        inn = db(yb, b0, mb)
        pe = phrase_exit(sb) or phrase_exit(rel)
        shy = full - inn
        exempt_inn = pe and inn >= full-3
        exempt_bmx = bool(BMX.tail_exempt(E, M, i, mb, y, '/workspace/mixes/src2'))
        kept = not (exempt_inn or exempt_bmx)
        # fader at this bar
        gout = float(np.interp(mb+0.5, ga[:,0], ga[:,1])) if len(ga) else 1
        gout_db = 20*np.log10(max(gout, 1e-8))
        rec = dict(rel=rel, sb=int(sb), sb_mod8=int(sb)%8, rel_mod8=rel%8,
                   dG=round(G[k]-G[k-1],1), dL=round(L[k]-L[k-1],1),
                   out_db=round(db(y,d0,mb),1), inn_db=round(inn,1),
                   full4=round(full,1), shy=round(shy,1),
                   phrase_exit=pe, exempt_inn=exempt_inn, exempt_bmx=exempt_bmx,
                   kept=kept, fader_out_db=round(gout_db,1),
                   fader_out_lin=round(gout,6))
        drops.append(rec)
    ib = (t.get('band_eq') or {}).get('in_bass')
    fad = (t.get('band_eq') or {}).get('fader') or {}
    fout = fad.get('out') or {}
    n_kept = sum(1 for d in drops if d['kept'])
    print(f"\n#{i} {t['a']}>{t['b']} X={X} start={t['start_bar']} in_bass={ib} "
          f"fader.out.centre={fout.get('centre')} hold={fout.get('hold_db')} width={fout.get('width')} "
          f"n_raw_drops={len(drops)} n_kept={n_kept} FAIL={n_kept>0}", flush=True)
    for d in drops:
        flag = 'KEEP' if d['kept'] else ('EXEMPT_inn' if d['exempt_inn'] else 'EXEMPT_bmx')
        print(f"  rel {d['rel']:2d} sb={d['sb']} (%8={d['sb_mod8']}) rel%8={d['rel_mod8']} "
              f"dG={d['dG']:+5.1f} dL={d['dL']:+5.1f} out={d['out_db']:.1f} inn={d['inn_db']:.1f} "
              f"full+4={d['full4']:.1f} shy={d['shy']:.1f} fader={d['fader_out_db']:.1f}dB ({d['fader_out_lin']}) {flag}",
              flush=True)
    rows.append(dict(i=i, a=t['a'], b=t['b'], X=X, n_drops=len(drops), n_kept=n_kept, fail=n_kept>0, drops=drops, in_bass=ib))
    # free
    del y, dry, yb

n_fail = sum(1 for r in rows if r['fail'])
print(f"\nSUMMARY {os.path.basename(META)}: {n_fail}/{len(rows)} blends would FAIL the tail test")
for r in rows:
    if r['fail']:
        print(f"  FAIL #{r['i']} {r['a']}>{r['b']} kept={[d['rel'] for d in r['drops'] if d['kept']]} "
              f"shy={[d['shy'] for d in r['drops'] if d['kept']]}")
json.dump(rows, open(outp, 'w'), indent=1)
print('wrote rows', flush=True)
