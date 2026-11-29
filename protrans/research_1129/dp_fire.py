"""Which cohort pairs would DRUM_PULL fire on, given the variant's rendered windows/metas (offline, read-only)."""
import json, sys, glob, os, numpy as np
os.chdir('/workspace/mixes/src2'); sys.path.insert(0, '.'); sys.path.insert(0, '/workspace/mixes/protrans')
import run_admitted_tune as T, drum_pull as DP
import importlib
def drums_on(i):
    d = np.array(json.load(open(f'st/{i}.json'))['bar']['drums']); return d > np.percentile(d, 75) - 8
var = sys.argv[1]; rows = list(T.load_ckpt(var).values()); out = []
for r in sorted(rows, key=lambda r: r['id']):
    if r.get('error'): continue
    metas = [m for m in glob.glob(r['ours'].replace('.mp3', '') + '_*_meta.json') if 'dry' not in m]
    if not metas: print(r['id'], 'no meta'); continue
    M = json.load(open(metas[0])); t = M['trans'][0]; A, B = M['decks']
    s, e = int(t['start_bar']), int(t['end_bar']); X = e - s
    wa = [A['full_map'][b - A['start_bar']][0] for b in range(s, e)]; wb = [B['full_map'][b - B['start_bar']][0] for b in range(s, e)]
    c = t['swap_bar'] - s
    xs = np.array(t['xfader']); xpos = lambda u: float(np.interp(s + u * X, xs[:, 0], xs[:, 1]))
    k, why = DP.onset(A['id'], B['id'], wa, wb, drums_on)
    h, info = (DP.pick_h(A['id'], B['id'], wa, wb, c, xpos, drums_on) if t.get('high_bar') is None else (None, dict(fired=False, why='default high swap present')))
    out.append(dict(id=r['id'], split=r['split'], X=X, c=c, k=k, h=h, info=info, high_bar=t.get('high_bar')))
    print(f"{r['id']:36} {r['split']:5} X={X:2} swap={c:2} onset={k} pull_h={h} {info.get('why','')}")
print('fires', sum(1 for o in out if o['h'] is not None), 'of', len(out), '| onsets', sum(1 for o in out if o['k'] is not None))
json.dump(out, open(f'/workspace/mixes/protrans/research_1129/dp_fire_{var}.json', 'w'), indent=1)
