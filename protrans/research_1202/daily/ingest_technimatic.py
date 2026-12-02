"""2026-12-02 daily round: admitted TRAIN pool exhausted (README 12-01), so admit new TRAIN pairs from a new train-only DJ
through the normal admit.process_mix gates (version + talkover + real-blend). Tracklist: official Liquicity chapters."""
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
# A chapter indices; B = next chapter. Skip IDs, mashups, non-DnB (Flight FM), <80 s or >290 s listed A spans.
PICK = [4, 8, 16, 17, 22, 23, 24, 31, 32, 37, 40, 27]
cands = []
for i in PICK:
    (ta, a), (tb, b), (tn, _) = ch[i], ch[i + 1], ch[i + 2]
    if ' ID' in (' ' + a) or ' ID' in (' ' + b): continue
    cands.append(dict(id=f'{MIX}__{i:02d}', mix_id=MIX, dj=DJ, split='train', mix_url=URL, t_a=ta, t_b=tb, t_next=tn,
                      a=dict(title=a), b=dict(title=b)))
for c in cands: print(c['id'], c['t_a'], c['t_b'], c['t_next'], c['a']['title'], '->', c['b']['title'], flush=True)
json.dump(dict(mix=MIX, yt=YT, url=URL, title=meta['title'], channel=meta['channel'], candidates=cands),
          open(os.path.join(os.path.dirname(__file__), 'technimatic_candidates.json'), 'w'), indent=1)
if '--dry' in sys.argv: sys.exit()
dest = os.path.join(paths.CACHE, 'mixes', YT + '.m4a')
if not (os.path.exists(dest) and os.path.getsize(dest) > 1000):
    fetch.ytdlp_remote(URL, dest)
print('mix', dest, os.path.getsize(dest), flush=True)
res = admit.process_mix(MIX, cands, dest, delete_mix=True)
for r in res: print('RESULT', r['id'], r.get('verdict'), r.get('reason'), flush=True)
