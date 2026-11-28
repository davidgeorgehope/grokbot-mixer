#!/usr/bin/env bash
# Restore the 18-pair fresh ukf sources into /tmp/ridegate_fresh_src (copied from jobs/ridegate_fresh_validate.sh, restore step only).
set -uo pipefail; cd /workspace/mixes; mkdir -p /tmp/ridegate_fresh_src
python3 - <<'PY'
import json, os, sys
sys.path.insert(0, '/workspace/mixes/protrans')
sys.path.insert(0, '/workspace/mixes/protrans/replica')
import paths, fetch
W = '/workspace/mixes/protrans/replica/nightly_1126_work'
FEAT = os.path.join(paths.ROOT, 'corpus_v2', 'features')
FLIB = os.path.join(paths.ROOT, 'corpus_v2', 'feat_lib')
SRC = '/tmp/ridegate_fresh_src'
pf = json.load(open(os.path.join(W, 'picker_1126_fresh.json')))
yts = {}
for p in pf['per_pair']:
    f = json.load(open(os.path.join(FEAT, p['id'] + '.json')))
    for tr in (f['track_a'], f['track_b']):
        yts[tr['yt']] = tr.get('url') or f"https://www.youtube.com/watch?v={tr['yt']}"
need = []
for yt, url in sorted(yts.items()):
    dest = os.path.join(SRC, yt + '.m4a')
    if os.path.exists(dest) and os.path.getsize(dest) > 10000:
        continue
    for root in (FLIB, paths.LIB, '/workspace/mixes/src2', '/workspace/mixes/protrans/replica/fresh_src'):
        src = os.path.join(root, yt + '.m4a')
        if os.path.exists(src) and os.path.getsize(src) > 10000:
            os.symlink(src, dest) if not os.path.exists(dest) else None
            # if dest missing, copy via link above; if exists skip
            break
    if not (os.path.exists(dest) and os.path.getsize(dest) > 10000):
        need.append((yt, url, dest))
print('fresh unique tracks', len(yts), 'already local', len(yts) - len(need), 'to fetch', len(need), flush=True)
ok, bad = 0, []
for yt, url, dest in need:
    try:
        print('FETCH', yt, flush=True)
        fetch.ytdlp_remote(url, dest, kind='audio')
        if os.path.exists(dest) and os.path.getsize(dest) > 10000:
            ok += 1
        else:
            bad.append(yt)
    except Exception as e:
        print('FETCH_FAIL', yt, type(e).__name__, e, flush=True)
        bad.append(yt)
print('FETCH_DONE ok', ok, 'fail', len(bad), 'have', sum(1 for yt in yts if os.path.exists(os.path.join(SRC, yt + '.m4a'))), flush=True)
if bad:
    print('MISSING', ','.join(bad), flush=True)
PY
