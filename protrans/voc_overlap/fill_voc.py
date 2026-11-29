#!/usr/bin/env python3
"""Fill bar.voc in st/<yt>.json for official dev27+fresh18 source tracks (and optionally
the pinned n1121 copies) using Demucs htdemucs two-stem vocals. Does not rewrite grids,
downs, or other bar lanes. One track at a time; stems are deleted after the bars are written.

usage: python3 fill_voc.py [--also-pin] [--limit N]
"""
from __future__ import annotations
import json, os, sys, glob, tempfile, shutil, subprocess, time
import numpy as np, soundfile as sf

MIX = '/workspace/mixes'
ST = os.path.join(MIX, 'src2', 'st')
PIN_ST = os.path.join(MIX, 'protrans', 'replica', 'st_pin_n1121', 'st')
FEAT = os.path.join(MIX, 'protrans', 'corpus_v2', 'features')


def official_ids():
    dev = json.load(open(os.path.join(MIX, 'protrans', 'replica', 'joint_work', 'measure_dev27_base27.json')))
    dids = list(dev['picks']) if isinstance(dev.get('picks'), dict) else [r['id'] for r in dev['rows']]
    fresh = [json.loads(l)['id'] for l in open(os.path.join(MIX, 'protrans', 'replica', 'gate_ckpt', 'n1127f_joint_r1fix.jsonl'))]
    return dids, fresh


def yts_for(ids):
    out = []
    for i in ids:
        f = json.load(open(os.path.join(FEAT, f'{i}.json')))
        out.append(f['track_a']['yt']); out.append(f['track_b']['yt'])
    return list(dict.fromkeys(out))


def has_voc(path):
    if not os.path.exists(path):
        return False
    v = (json.load(open(path)).get('bar') or {}).get('voc')
    if not v:
        return False
    v = np.asarray(v, float)
    return len(v) and float(np.ptp(v)) > 0


def write_voc(yt, voc, also_pin):
    targets = [os.path.join(ST, f'{yt}.json')]
    if also_pin:
        p = os.path.join(PIN_ST, f'{yt}.json')
        if os.path.exists(p):
            targets.append(p)
    for fp in targets:
        g = json.load(open(fp))
        bar = dict(g.get('bar') or {})
        if len(voc) != len(g['downs']):
            raise SystemExit(f'{yt}: voc {len(voc)} != downs {len(g["downs"])} ({fp})')
        bar['voc'] = [round(float(x), 2) for x in voc]
        g['bar'] = bar
        tmp = fp + '.tmp'
        json.dump(g, open(tmp, 'w'))
        os.replace(tmp, fp)


def measure(yt):
    wav = os.path.join(ST, f'{yt}.wav')
    meta = json.load(open(os.path.join(ST, f'{yt}.json')))
    downs = np.asarray(meta['downs'], float)
    y, sr = sf.read(wav)
    td = tempfile.mkdtemp(prefix=f'vocfill_{yt}_', dir='/tmp')
    try:
        src = os.path.join(td, 'c.wav')
        sf.write(src, y, sr)
        env = dict(os.environ)
        env['OMP_NUM_THREADS'] = '2'
        env['MKL_NUM_THREADS'] = '2'
        r = subprocess.run(
            [sys.executable, '-m', 'demucs', '-n', 'htdemucs', '--two-stems', 'vocals',
             '-j', '2', '-o', td, src],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        if r.returncode:
            err = (r.stderr or r.stdout or b'').decode('utf-8', 'replace')[-400:]
            raise RuntimeError(f'demucs rc={r.returncode} {err}')
        vp = os.path.join(td, 'htdemucs', 'c', 'vocals.wav')
        if not os.path.exists(vp):
            # some demucs layouts use htdemucs/c.wav folder names
            found = glob.glob(os.path.join(td, '**', 'vocals.wav'), recursive=True)
            if not found:
                raise RuntimeError(f'no vocals.wav under {td}')
            vp = found[0]
        v, vsr = sf.read(vp)
        m = (v.mean(1) if v.ndim > 1 else v).astype(np.float64) ** 2
        if vsr != sr:
            # index in dest stem time; demucs keeps the input rate
            pass
        med = float(np.median(np.diff(downs))) if len(downs) > 1 else 4 * 60 / 174
        out = []
        for i, d0 in enumerate(downs):
            d1 = downs[i + 1] if i + 1 < len(downs) else d0 + med
            i0 = int(round(d0 * vsr)); i1 = int(round(d1 * vsr))
            sl = m[max(0, i0):max(i0 + 1, min(len(m), i1))]
            out.append(float(10 * np.log10(sl.mean() + 1e-10)))
        return out
    finally:
        shutil.rmtree(td, ignore_errors=True)


def main():
    also_pin = '--also-pin' in sys.argv
    limit = None
    if '--limit' in sys.argv:
        limit = int(sys.argv[sys.argv.index('--limit') + 1])
    dev, fresh = official_ids()
    yts = yts_for(dev + fresh)
    need = []
    have = 0
    for yt in yts:
        jp = os.path.join(ST, f'{yt}.json')
        if has_voc(jp) and ((not also_pin) or has_voc(os.path.join(PIN_ST, f'{yt}.json')) or not os.path.exists(os.path.join(PIN_ST, f'{yt}.json'))):
            have += 1
        else:
            if not os.path.exists(os.path.join(ST, f'{yt}.wav')):
                print('NO WAV', yt, flush=True); continue
            need.append(yt)
    if limit:
        need = need[:limit]
    print(f'official tracks {len(yts)} have_voc {have} need {len(need)} also_pin={also_pin}', flush=True)
    ok = fail = 0
    t0 = time.time()
    for i, yt in enumerate(need, 1):
        t1 = time.time()
        try:
            voc = measure(yt)
            write_voc(yt, voc, also_pin)
            ok += 1
            print(f'OK {i}/{len(need)} {yt} bars={len(voc)} p95={max(voc):.1f} sec={time.time()-t1:.0f}', flush=True)
        except Exception as e:
            fail += 1
            print(f'FAIL {i}/{len(need)} {yt} {type(e).__name__}: {e}', flush=True)
    print(dict(ok=ok, fail=fail, have=have, elapsed_min=round((time.time() - t0) / 60, 1)), flush=True)
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
