"""2026-12-04 daily round: admitted TRAIN pool exhausted again (12-02/12-03 used both admitted Technimatic pairs).
Admit more TRAIN pairs from the same train-only DJ mix (Technimatic @ Liquicity Festival 2025, official chapters)
through the normal admit.process_mix gates (version + talkover + real-blend). Chapters not tried on 12-02; skips
IDs, mashups (x), listed A spans < 80 s or > 290 s."""
import json, os, sys
sys.path.insert(0, '/workspace/mixes/protrans')
import admit, fetch, paths
YT = 'sLYQdlUB3Lc'; MIX = 'technimatic_liquicity2025'; DJ = 'Technimatic'
URL = 'https://www.youtube.com/watch?v=' + YT
test_djs = {r['dj'] for r in admit.load_admitted(filtered=False) if r.get('split') == 'test'}
assert DJ not in test_djs, 'held-out DJ leakage'
meta = fetch.meta_remote(URL)
ch = [(int(c['start']), c['title']) for c in meta['chapters']]
print(meta['title'], meta['channel'], meta['duration'], len(ch), flush=True)
PICK = [28, 34, 35, 36, 41, 43, 44, 45, 46, 47]
cands = []
for i in PICK:
    (ta, a), (tb, b) = ch[i], ch[i + 1]
    tn = ch[i + 2][0] if i + 2 < len(ch) else int(meta['duration'])
    if ' ID' in (' ' + a) or ' ID' in (' ' + b): continue
    cands.append(dict(id=f'{MIX}__{i:02d}', mix_id=MIX, dj=DJ, split='train', mix_url=URL, t_a=ta, t_b=tb, t_next=tn,
                      a=dict(title=a), b=dict(title=b)))
for c in cands: print(c['id'], c['t_a'], c['t_b'], c['t_next'], c['a']['title'], '->', c['b']['title'], flush=True)
json.dump(dict(mix=MIX, yt=YT, url=URL, title=meta['title'], channel=meta['channel'], candidates=cands),
          open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'technimatic_candidates2.json'), 'w'), indent=1)
if '--dry' in sys.argv: sys.exit()
dest = os.path.join(paths.CACHE, 'mixes', YT + '.m4a')
if not (os.path.exists(dest) and os.path.getsize(dest) > 1000):
    fetch.ytdlp_remote(URL, dest)
print('mix', dest, os.path.getsize(dest), flush=True)
res = admit.process_mix(MIX, cands, dest, delete_mix=True)
for r in res: print('RESULT', r['id'], r.get('verdict'), r.get('reason'), flush=True)
