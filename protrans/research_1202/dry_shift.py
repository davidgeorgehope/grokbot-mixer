"""Dry: what BASS_ENTRY_SHIFT would do to last night's live picks (no render)."""
import json, os, sys
sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans', '/workspace/mixes/src2']
import st_pin
os.environ['PROTRANS_SRC2'] = st_pin.ensure_shadow()
import paths; os.chdir(paths.SRC2)
import sections as SEC, bass_entry_shift as S
os.environ['BASS_ENTRY_SHIFT'] = '1'
import measure_sx_1128 as SX
M = SX.M
pairs = {p['id']: p for p in M.DEV_PAIRS}
out = {}
for nm in ('dev27_d_base', 'dev27_j_base', 'fresh18_d_base', 'fresh18_j_base'):
    D = json.load(open(f'/workspace/mixes/protrans/research_1201/eval_late_handoff/measure_{nm}.json'))
    res = []
    for r in D['rows']:
        if 'error' in r: continue
        pk = D['picks'][r['id']]; w = pk['win']
        a, b = (pairs[r['id']]['a']['yt'], pairs[r['id']]['b']['yt']) if r['id'] in pairs else (None, None)
        if a is None:
            res.append(dict(id=r['id'], skip='no_pair_ids')); continue
        new, info = S.shift(SEC.get(a), SEC.get(b), w, a, b)
        res.append(dict(id=r['id'], live_in_bass=r.get('in_bass'), **info))
    out[nm] = res
    ap = [x for x in res if x.get('applied')]
    print(nm, 'late', sum(x.get('bin') == 'late' for x in res), 'applied', len(ap), [(x['id'], x['from_win'], x['win'], x['new_bin']) for x in ap],
          'not applied late', [(x['id'], x['reason'], x.get('blocked')) for x in res if x.get('bin') == 'late' and not x.get('applied')],
          'live_vs_dry_mismatch', [x['id'] for x in res if x.get('kind') and x['live_in_bass'] and (x['kind'] != x['live_in_bass']['kind'] or x['at'] != x['live_in_bass']['at'])])
json.dump(out, open('dry_shift_1202.json', 'w'), indent=1, default=str)
