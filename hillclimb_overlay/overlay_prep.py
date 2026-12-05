#!/usr/bin/env python3
"""Precompute the audio side of the overlay score ONCE (pro clip + both source tracks per held-out/fresh pair).
Per-bar features only are kept (data/overlay/*.npz); downloaded audio is deleted after use.
  pro/<id>.npz : band[n,3] dB, mel[n,32] dB for the pro mix clip (bar 0 = clip start, the deck_levels grid)
  src/<yt>.npz : same for a source track (bar 0 = track start, the corpus bar grid)
  pairs.json   : per pair: yt ids, entry bars, clip mix-in offset, deck_levels solo calibration, sections, status
Usage: overlay_prep.py [heldout|fresh|all] [workers]"""
import json, os, sys, subprocess, tempfile, glob, shutil, traceback
import numpy as np
from concurrent.futures import ThreadPoolExecutor
HO = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HO); HC = os.path.join(M, 'hillclimb')
P = os.path.join(M, 'protrans'); sys.path.insert(0, P); sys.path.insert(0, os.path.join(M, 'src2'))
import fetch as F, fetch_local as FL
OUT = os.path.join(HO, 'data'); TMP = os.path.join(OUT, 'tmp')
SR = 22050; BAR = 1.3793; NFFT = 2048; HOP = 512; NMEL = 32; CLIP_S = 66.0
EDGES = (150.0, 4000.0)  # deck_sep band edges: bass <150, mids 150-4000, highs >=4000
mixkey = lambda i: i.rsplit('__', 1)[0]


def decode(path, t0=None, dur=None):
    cmd = ['ffmpeg', '-v', 'error']
    if t0 is not None: cmd += ['-ss', f'{t0:.3f}']
    cmd += ['-i', path]
    if dur is not None: cmd += ['-t', f'{dur:.3f}']
    cmd += ['-ac', '1', '-ar', str(SR), '-f', 'f32le', '-']
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32)


_FB = None
def bar_feats(y):
    """per-bar mean power, dB: 3 DJ-mixer bands + 32 log-mel bins (mel bin -> band by centre frequency)."""
    global _FB
    import librosa
    S = np.abs(librosa.stft(y, n_fft=NFFT, hop_length=HOP, center=False)) ** 2
    f = librosa.fft_frequencies(sr=SR, n_fft=NFFT)
    if _FB is None: _FB = librosa.filters.mel(sr=SR, n_fft=NFFT, n_mels=NMEL, fmin=30, fmax=11000, norm=None)
    fpb = BAR * SR / HOP; n = int(S.shape[1] // fpb)
    bands = np.stack([S[f < EDGES[0]].sum(0), S[(f >= EDGES[0]) & (f < EDGES[1])].sum(0), S[f >= EDGES[1]].sum(0)])
    mel = _FB @ S
    B = np.zeros((n, 3)); Mm = np.zeros((n, NMEL))
    for i in range(n):
        s, e = int(round(i * fpb)), int(round((i + 1) * fpb))
        B[i] = bands[:, s:e].mean(1); Mm[i] = mel[:, s:e].mean(1)
    db = lambda x: 10 * np.log10(np.maximum(x, 1e-10))
    return db(B).astype(np.float32), db(Mm).astype(np.float32)


def find_src(yt, url=None):
    for pat in (f'{M}/src2/{yt}.m4a', f'{P}/cache/protrans_dl/{yt}.*', f'{P}/corpus_v2/work/clips/**/{yt}.*'):
        h = [p for p in glob.glob(pat, recursive=True) if os.path.getsize(p) > 1000]
        if h: return h[0], False
    dest = os.path.join(TMP, f'{yt}.m4a')
    got = None
    for k in range(3):  # box first (intermittent bot checks), then the pipeline's residential host fallback
        try: got = F.ytdlp_remote(url or f'https://www.youtube.com/watch?v={yt}', dest); break
        except Exception:
            if k == 2: raise
            __import__('time').sleep(5 + 10 * k)
    for p in glob.glob(os.path.join(P, 'cache', 'protrans_dl', yt + '.*')):  # the helper stages here; we own this copy
        if os.path.abspath(p) != os.path.abspath(got): os.remove(p)
    return got, True


def clip_t0(rec):
    for sp in ('train', 'test', 'dev', 'fresh'):
        m = os.path.join(P, 'clips', sp, rec['id'], 'meta.json')
        if os.path.exists(m):
            try: return float(json.load(open(m)).get('pro_clip_start', max(0.0, float(rec['t_b']) - 24.0)))
            except Exception: pass
    return max(0.0, float(rec['t_b']) - 24.0)


_MIX = {}
def mix_path(rec):
    h = glob.glob(os.path.join(P, 'corpus_v2', 'work', 'mixes', rec['video_id'] + '.*'))
    if h: return h[0]
    dest = os.path.join(TMP, 'mix_' + rec['video_id'] + '.m4a')
    if not os.path.exists(dest):
        for k in range(3):
            try: F.ytdlp_remote(rec['mix_url'], dest); break
            except Exception:
                if k == 2: raise
                __import__('time').sleep(10 + 20 * k)
    return dest


def pro_audio(rec, t0):
    for sp in ('train', 'test', 'dev', 'fresh'):
        w = os.path.join(P, 'clips', sp, rec['id'], 'pro.wav')
        if os.path.exists(w): return decode(w, 0.0, CLIP_S)
    return decode(mix_path(rec), t0, CLIP_S)


def do_src(yt, url=None):
    out = os.path.join(OUT, 'src', f'{yt}.npz')
    if os.path.exists(out): return 'cached'
    path, mine = find_src(yt, url)
    try:
        B, Mm = bar_feats(decode(path)); np.savez_compressed(out, band=B, mel=Mm); return 'ok'
    finally:
        if mine and os.path.exists(path): os.remove(path)


def do_pair(job):
    rec, f = job; pid = rec['id']; out = os.path.join(OUT, 'pro', f'{pid}.npz'); st = {}
    try:
        if not os.path.exists(out):
            B, Mm = bar_feats(pro_audio(rec, clip_t0(rec))); np.savez_compressed(out, band=B, mel=Mm)
        st['pro'] = 'ok'
    except Exception as e: st['pro'] = 'fail: ' + str(e)[-160:]
    for side in ('track_a', 'track_b'):
        yt = (f.get(side) or {}).get('yt')
        try: st[side] = do_src(yt, (f.get(side) or {}).get('url')) if yt else 'no yt id'
        except Exception as e: st[side] = 'fail: ' + str(e)[-160:]
    print(pid, st, flush=True); return pid, st


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else 'heldout'; nw = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    for d in ('pro', 'src', 'tmp'): os.makedirs(os.path.join(OUT, d), exist_ok=True)
    sp = json.load(open(os.path.join(HC, 'split.json')))['assign']
    acc = {json.loads(l)['id']: json.loads(l) for l in open(os.path.join(P, 'corpus_v2', 'accepted.jsonl'))}
    meta = json.load(open(os.path.join(HC, 'data/joint/meta.json'))); band = json.load(open(os.path.join(HC, 'data/band_rows.json')))['rows']
    want = ('heldout', 'fresh') if which == 'all' else (which,)
    ids = sorted({m['id'] for m in meta if sp[mixkey(m['id'])] in want} | {b['id'] for b in band if sp[b['mix']] in want})
    jobs = []
    for i in ids:
        if i not in acc: print(i, 'no corpus_v2 row (no audio locate / deck_levels): overlay n/a', flush=True); continue
        r = acc[i]; fp = r['feature_path']; f = json.load(open(fp if os.path.isabs(fp) else os.path.join(P, 'corpus_v2', fp)))
        jobs.append((r, f))
    pj = os.path.join(OUT, 'pairs.json'); pairs = json.load(open(pj)) if os.path.exists(pj) else {}
    groups = {}
    for j in jobs: groups.setdefault(j[0]['mix_id'], []).append(j)
    def do_mix(js):
        res = [do_pair(j) for j in js]
        for p in glob.glob(os.path.join(TMP, 'mix_' + js[0][0]['video_id'] + '.*')): os.remove(p)
        return res
    with ThreadPoolExecutor(nw) as ex:
        for pid, st in (x for res in ex.map(do_mix, groups.values()) for x in res):
            r, f = next(j for j in jobs if j[0]['id'] == pid)
            pd = f.get('pro_decision') or {}
            pairs[pid] = dict(split=sp[mixkey(pid)], a=f['track_a'].get('yt'), b=f['track_b'].get('yt'), mixin=float(r['t_b']) - clip_t0(r),
                              ob=pd.get('outgoing_exit_bar'), ib=pd.get('incoming_cue_bar'), sa=f['track_a'].get('sections'),
                              sb=f['track_b'].get('sections'), dl=f.get('deck_levels'), status=st)
            json.dump(pairs, open(pj + '.tmp', 'w')); os.replace(pj + '.tmp', pj)
    ok = sum(all(str(v) in ('ok', 'cached') for v in p['status'].values()) for p in pairs.values())
    print('done', len(pairs), 'complete', ok, flush=True)


if __name__ == '__main__':
    main()
