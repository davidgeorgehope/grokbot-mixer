#!/usr/bin/env python3
"""Overlay feature prep v2: per-bar features computed WHERE the audio is (box if local, else on the residential host,
which downloads just the 66 s pro clip / the source track, extracts features and deletes the audio); only small npz files
travel. Audio never kept. Usage: prep2.py heldout|fresh [remote_batches]"""
import json, os, sys, glob, subprocess, shlex, tarfile, io
import numpy as np
from concurrent.futures import ThreadPoolExecutor
HO = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HO); HC = os.path.join(M, 'hillclimb'); P = os.path.join(M, 'protrans')
sys.path.insert(0, HO); sys.path.insert(0, P)
import overlay_feats as OF
import fetch as F, fetch_local as FL
OUT = os.path.join(HO, 'data'); CLIP_S = 66.0; HOST = F._host()
mixkey = lambda i: i.rsplit('__', 1)[0]


def decode(path, t0=None, dur=None):
    cmd = ['ffmpeg', '-v', 'error'] + (['-ss', f'{t0:.3f}'] if t0 is not None else []) + ['-i', path] + (['-t', f'{dur:.3f}'] if dur else []) + ['-ac', '1', '-ar', '22050', '-f', 'f32le', '-']
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32)


def clip_t0(rec):
    for sp in ('train', 'test', 'dev', 'fresh'):
        m = os.path.join(P, 'clips', sp, rec['id'], 'meta.json')
        if os.path.exists(m):
            try: return float(json.load(open(m)).get('pro_clip_start', max(0.0, float(rec['t_b']) - 24.0))), sp
            except Exception: pass
    return max(0.0, float(rec['t_b']) - 24.0), None


def local_src(yt):
    for pat in (f'{M}/src2/{yt}.m4a', f'{P}/cache/protrans_dl/{yt}.*'):
        h = [p for p in glob.glob(pat) if os.path.isfile(p) and os.path.getsize(p) > 1000 and not p.endswith('.part')]
        if h: return h[0]


def local_clip(rec, t0, sp):
    if sp and os.path.exists(os.path.join(P, 'clips', sp, rec['id'], 'pro.wav')): return os.path.join(P, 'clips', sp, rec['id'], 'pro.wav'), 0.0
    h = glob.glob(os.path.join(P, 'corpus_v2', 'work', 'mixes', rec['video_id'] + '.*'))
    return (h[0], t0) if h else (None, None)


REMOTE = r'''
D="$HOME/protrans_dl/hc_ovl"; mkdir -p "$D/out"; cd "$D"
feat() { ffmpeg -v error "$@" -ac 1 -ar 22050 -f f32le - ; }
dl() { # url out [section]
  for jar in NONE safari chrome; do
    ck=(); [ "$jar" != NONE ] && ck=(--cookies-from-browser "$jar")
    if [ -n "${3:-}" ]; then $YTDLP --no-update "${ck[@]}" -f 'ba[ext=m4a]/bestaudio' --download-sections "$3" --force-keyframes-at-cuts -o "$2" --no-progress --no-warnings "$1" >/dev/null 2>&1 && [ -s "$2" ] && return 0
    else $YTDLP --no-update "${ck[@]}" -f 'ba[ext=m4a]/bestaudio/140' -o "$2" --no-progress --no-warnings "$1" >/dev/null 2>&1 && [ -s "$2" ] && return 0; fi
  done; return 1; }
while IFS=$'\t' read -r kind name url a b; do
  o="$D/out/$kind/$name.npz"; mkdir -p "$D/out/$kind"; [ -s "$o" ] && { echo "OK $kind $name"; continue; }
  if [ "$kind" = src ]; then
    f=$(ls "$HOME/protrans_dl/$name".m4a 2>/dev/null | head -1); mine=0
    if [ -z "$f" ]; then f="$D/$name.m4a"; dl "$url" "$f" || { echo "FAIL $kind $name"; rm -f "$f"*; continue; }; mine=1; fi
    feat -i "$f" | /usr/bin/python3 "$D/overlay_feats.py" "$o" >/dev/null || echo "FAIL $kind $name decode"
    [ "$mine" = 1 ] && rm -f "$f"
  else
    m=$(ls "$HOME/protrans_dl/mix_$b".m4a 2>/dev/null | head -1)
    if [ -n "$m" ]; then feat -ss "$a" -t 66 -i "$m" | /usr/bin/python3 "$D/overlay_feats.py" "$o" >/dev/null || echo "FAIL $kind $name decode"
    else f="$D/clip_$name.m4a"; e=$(python3 -c "print($a+68)")
      dl "$url" "$f" "*$a-$e" || { echo "FAIL $kind $name"; rm -f "$f"*; continue; }
      feat -t 66 -i "$f" | /usr/bin/python3 "$D/overlay_feats.py" "$o" >/dev/null || echo "FAIL $kind $name decode"; rm -f "$f"; fi
  fi
  [ -s "$o" ] && echo "OK $kind $name"
done
'''


def run_remote(lines):
    pre = FL.remote_ytdlp_preamble(HOST, F._ytdlp_snippet()).replace('set -euo pipefail\n', 'set -o pipefail\n')
    script = pre + REMOTE
    cmd = ['ssh', '-o', 'BatchMode=yes', '-o', 'ControlMaster=no', '-o', 'ControlPath=none', HOST,
           'bash -c ' + shlex.quote(script)]
    r = subprocess.run(cmd, input=''.join(lines), capture_output=True, text=True, timeout=7200)
    return r.stdout.splitlines(), r.stderr[-300:]


def fetch_back():
    r = subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ControlMaster=no', '-o', 'ControlPath=none', HOST,
                        'cd ~/protrans_dl/hc_ovl/out 2>/dev/null && tar -cf - .'], capture_output=True, timeout=600)
    if r.stdout:
        tarfile.open(fileobj=io.BytesIO(r.stdout)).extractall(OUT, filter='data')


def main():
    which = sys.argv[1]; nb = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    for d in ('pro', 'src'): os.makedirs(os.path.join(OUT, d), exist_ok=True)
    sp = json.load(open(os.path.join(HC, 'split.json')))['assign']
    acc = {json.loads(l)['id']: json.loads(l) for l in open(os.path.join(P, 'corpus_v2', 'accepted.jsonl'))}
    meta = json.load(open(os.path.join(HC, 'data/joint/meta.json'))); band = json.load(open(os.path.join(HC, 'data/band_rows.json')))['rows']
    ids = sorted({m['id'] for m in meta if sp[mixkey(m['id'])] == which} | {b['id'] for b in band if sp[b['mix']] == which})
    pj = os.path.join(OUT, 'pairs.json'); pairs = json.load(open(pj)) if os.path.exists(pj) else {}
    remote, local_jobs, srcs = [], [], {}
    for i in ids:
        if i not in acc: continue
        r = acc[i]; f = json.load(open(os.path.join(P, 'corpus_v2', r['feature_path'])))
        t0, csp = clip_t0(r); pd = f.get('pro_decision') or {}
        pairs[i] = dict(split=which, dj=r.get('dj'), a=f['track_a'].get('yt'), b=f['track_b'].get('yt'), mixin=float(r['t_b']) - t0, t0=t0,
                        ob=pd.get('outgoing_exit_bar'), ib=pd.get('incoming_cue_bar'), sa=f['track_a'].get('sections'),
                        sb=f['track_b'].get('sections'), dl=f.get('deck_levels'))
        if not os.path.exists(os.path.join(OUT, 'pro', f'{i}.npz')):
            lp, lt = local_clip(r, t0, csp)
            if lp: local_jobs.append(('pro', i, lp, lt))
            else: remote.append(f"pro\t{i}\t{r['mix_url']}\t{t0:.3f}\t{r['video_id']}\n")
        for side in ('track_a', 'track_b'):
            yt = f[side].get('yt'); rs = [x for x in (r.get('a') or {}, r.get('b') or {}) if x.get('yt') == yt]
            url = f[side].get('url') or (rs[0].get('url') if rs else None) or f'https://www.youtube.com/watch?v={yt}'
            if not yt or yt in srcs or os.path.exists(os.path.join(OUT, 'src', f'{yt}.npz')): continue
            srcs[yt] = 1; lp = local_src(yt)
            if lp: local_jobs.append(('src', yt, lp, None))
            else: remote.append(f"src\t{yt}\t{url}\t-\t-\n")
    json.dump(pairs, open(pj, 'w'))
    print('local', len(local_jobs), 'remote', len(remote), flush=True)
    def do_local(j):
        kind, name, path, t0 = j
        try:
            B, Mm = OF.bar_feats(decode(path, t0, CLIP_S if kind == 'pro' else None)); np.savez_compressed(os.path.join(OUT, kind, f'{name}.npz'), band=B, mel=Mm)
        except Exception as e: print('FAIL local', kind, name, e, flush=True)
    with ThreadPoolExecutor(3) as ex: list(ex.map(do_local, local_jobs))
    print('local done', flush=True)
    if remote:
        subprocess.run(['ssh', '-o', 'BatchMode=yes', HOST, 'mkdir -p ~/protrans_dl/hc_ovl'], check=True)
        subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', os.path.join(HO, 'overlay_feats.py'), f'{HOST}:protrans_dl/hc_ovl/overlay_feats.py'], check=True)
        chunks = [remote[k::nb] for k in range(nb)]
        with ThreadPoolExecutor(nb) as ex:
            for out, err in ex.map(run_remote, chunks):
                print('batch:', sum(l.startswith('OK') for l in out), 'ok', [l for l in out if l.startswith('FAIL')][:20], err, flush=True)
        fetch_back()
    have = lambda p: all(os.path.exists(x) for x in (os.path.join(OUT, 'pro', f'{p}.npz'), os.path.join(OUT, 'src', f"{pairs[p]['a']}.npz"), os.path.join(OUT, 'src', f"{pairs[p]['b']}.npz")))
    print('complete pairs', sum(have(p) for p in pairs if pairs[p]['split'] == which), 'of', sum(pairs[p]['split'] == which for p in pairs), flush=True)


if __name__ == '__main__':
    main()
