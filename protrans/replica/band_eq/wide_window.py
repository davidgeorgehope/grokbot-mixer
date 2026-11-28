#!/usr/bin/env python3
"""Issue 3 check: re-measure a sample of zero-swap (incoming bass on top from the window start) pro transitions with a
60 s pre-blend window instead of 24 s, plus nonzero controls. Same _real_blend_paths path as the corpus. Writes wide_window.json."""
import json, os, sys, subprocess, tempfile, random
sys.path.insert(0, '/workspace/mixes/src2'); sys.path.insert(0, '/workspace/mixes/protrans')
import band_eq as B, corpus_v2_pipeline as CP
H = os.path.dirname(os.path.abspath(__file__)); W = '/workspace/mixes/protrans/corpus_v2/work'
PRE_W, POST = 60.0, 40.0
acc = {json.loads(l)['id']: json.loads(l) for l in open('/workspace/mixes/protrans/corpus_v2/accepted.jsonl')}
rows = B.corpus_rows(); random.seed(1128)
def src(yt):
    for d in ('/workspace/mixes/src2', '/workspace/mixes/protrans/lib', f'{W}/lib', '/workspace/mixes/src2_pin_n1121'):
        if os.path.exists(f'{d}/{yt}.m4a'): return f'{d}/{yt}.m4a'
def have(r):
    a = acc[r['id']]; v = a.get('video_id')
    return v and os.path.exists(f'{W}/mixes/{v}.m4a') and all(src(a[s]['yt']) for s in ('a', 'b'))
z = [r for r in rows if r['k']['bass_swap_frac'] == 0 and have(r)]; nz = [r for r in rows if (r['k']['bass_swap_frac'] or 0) > 0 and have(r)]
sample = random.sample(z, min(24, len(z))) + random.sample(nz, min(10, len(nz)))
SURV = os.environ.get('WIDE_SURVIVORS')  # v3 check: random filter survivors instead (excluding the first 19-pair sample)
if SURV:
    okid = {r['id'] for r in json.load(open(os.path.join(H, 'quality_v3.json')))['corpus'] if r['ok']}
    first = {r['id'] for r in json.load(open(os.path.join(H, 'wide_window.json')))}
    pool = [r for r in rows if r['id'] in okid and r['id'] not in first and have(r)]; random.seed(2811)
    sample = random.sample(pool, min(int(SURV), len(pool)))
out = []
for r in sample:
    a = acc[r['id']]; v = a['video_id']
    with tempfile.TemporaryDirectory() as td:
        clip = os.path.join(td, 'wide.wav'); t0 = max(0.0, a['t_b'] - PRE_W)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t0), '-t', str(a['t_b'] - t0 + POST), '-i', f'{W}/mixes/{v}.m4a', '-ac', '1', '-ar', '22050', clip], check=True)
        try:
            bl = CP._real_blend_paths(clip, src(a['a']['yt']), src(a['b']['yt']))
            k = B.measure_knobs(bl.get('_deck_levels')) if bl.get('_deck_levels') else None
        except Exception as e:
            k = None; bl = dict(error=str(e)[-200:])
    o = dict(id=r['id'], dj=r['dj'], narrow_swap=r['k']['bass_swap_frac'], narrow_start=r['k']['blend_start'],
             wide_swap=None if not k else k['bass_swap_frac'], wide_start=None if not k else k['blend_start'],
             wide_truncated=None if not k else k['truncated'], wide_bars=None if not k else k['blend_bars'], err=bl.get('error') or bl.get('reason'), pre_s=a['t_b'] - t0, dl_wide=bl.get('_deck_levels'))
    out.append(o); print(json.dumps(o), flush=True)
    json.dump(out, open(os.path.join(H, 'wide_window_survivors.json' if SURV else 'wide_window.json'), 'w'), indent=1)
