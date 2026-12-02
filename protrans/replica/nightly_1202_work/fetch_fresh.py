import json, os, sys
sys.path.insert(0, '/workspace/mixes/protrans'); sys.path.insert(0, '/workspace/mixes/protrans/replica')
import paths, fetch
FEAT = os.path.join(paths.ROOT, 'corpus_v2', 'features'); SRC = '/workspace/mixes/protrans/replica/nightly_1202_work/fresh_src'
MIXES = ['rev_drum_bass_moT1HOPQ_1A', 'dnb_portal_lm0RaiR-1kw']
ids = [json.loads(l)['id'] for l in open(os.path.join(paths.ROOT, 'corpus_v2', 'accepted.jsonl')) if json.loads(l)['mix_id'] in MIXES]
json.dump(ids, open('/workspace/mixes/protrans/replica/nightly_1202_work/fresh_ids.json', 'w'))
yts = {}
for i in ids:
    f = json.load(open(os.path.join(FEAT, i + '.json')))
    for tr in (f['track_a'], f['track_b']):
        yts[tr['yt']] = tr.get('url') or f"https://www.youtube.com/watch?v={tr['yt']}"
bad = []
for yt, url in sorted(yts.items()):
    dest = os.path.join(SRC, yt + '.m4a')
    if os.path.exists(dest) and os.path.getsize(dest) > 10000: continue
    try:
        print('FETCH', yt, flush=True); fetch.ytdlp_remote(url, dest, kind='audio')
    except Exception as e:
        print('FAIL', yt, e, flush=True); bad.append(yt)
print('DONE', len(yts), 'bad', bad, flush=True)
