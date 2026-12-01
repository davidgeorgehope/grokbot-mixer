#!/usr/bin/env python3
"""Measure #1 Ready To Fly > City Life overlap alignment on fail_1_clip.wav
and (if mapping is unambiguous) vs planned source stems. Does not change tests."""
import json, os, sys
import numpy as np
import soundfile as sf

SR = 44100
BPM = 174.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT
BS = int(round(BAR * SR))  # samples per bar
CLIP = '/workspace/mixes/mix12/gate_diag/fail_1_clip.wav'
META = '/workspace/mixes/src2/_bg_m12_dry_meta.json'
ST = '/workspace/mixes/src2/st'
NUDGE = '/workspace/mixes/src2/nudge08_r9c.json'
A, B = 'xENmcMSvZFI', 'HpfQ0bus688'
OUT_JSON = '/workspace/mixes/mix12/gate_diag/align_1.json'

def mono(x):
    x = np.asarray(x)
    if x.ndim == 2:
        x = x.mean(axis=1)
    return x.astype(np.float64, copy=False)

def load_nudge():
    # nudge08: {bar: ms} or {track: {bar: ms}}
    if not os.path.exists(NUDGE):
        return {}, {}
    raw = json.load(open(NUDGE))
    file_n = {}
    if A in raw or B in raw:
        file_n = {tid: {str(k): float(v) for k, v in (raw.get(tid) or {}).items()
                        if str(k).lstrip('-').isdigit()} for tid in (A, B)}
    # also per-track sidecar
    side = {}
    for tid in (A, B):
        p = os.path.join(ST, f'{tid}.nudge.json')
        if os.path.exists(p):
            side[tid] = {str(k): float(v) for k, v in json.load(open(p)).items()
                         if str(k).lstrip('-').isdigit()}
        else:
            side[tid] = {}
    return file_n, side

def nudge_ms(file_n, side, tid, src_bar):
    return file_n.get(tid, {}).get(str(int(src_bar)), 0.0) + side.get(tid, {}).get(str(int(src_bar)), 0.0)

def src_slice(tid, src_bar, n_bars, lag_ms, file_n, side):
    # read source starting at src_bar, n_bars, shifted by lag_ms and nudge
    info = sf.info(os.path.join(ST, f'{tid}.wav'))
    start = (src_bar * BAR - nudge_ms(file_n, side, tid, src_bar) / 1000.0 + lag_ms / 1000.0)
    i0 = int(round(start * SR))
    n = int(n_bars * BS)
    if i0 < 0 or i0 + n > int(info.frames):
        return None
    y, _ = sf.read(os.path.join(ST, f'{tid}.wav'), start=i0, frames=n, always_2d=True)
    return mono(y)

def xcorr_lag(mix, src, max_ms=40, step=1):
    if mix is None or src is None:
        return dict(lag=None, corr=None)
    n = min(len(mix), len(src))
    mix, src = mix[:n], src[:n]
    if mix.std() < 1e-9 or src.std() < 1e-9:
        return dict(lag=None, corr=None)
    best = (-1e9, 0)
    for lag in range(-max_ms, max_ms + 1, step):
        sh = int(round(lag / 1000.0 * SR))
        if sh >= 0:
            a, b = mix[sh:], src[:n - sh] if sh else src
        else:
            a, b = mix[:n + sh], src[-sh:]
        mlen = min(len(a), len(b))
        if mlen < 0.8 * n:
            continue
        a, b = a[:mlen], b[:mlen]
        if a.std() == 0 or b.std() == 0:
            continue
        c = float(np.corrcoef(a, b)[0, 1])
        if c > best[0]:
            best = (c, lag)
    return dict(lag=best[1], corr=round(best[0], 3))

def main():
    y, sr = sf.read(CLIP, always_2d=True)
    assert sr == SR
    y = mono(y)
    n_bars = len(y) / BS
    print(f'clip samples={len(y)} bars={n_bars:.4f} dur={len(y)/SR:.3f}s')
    M = json.load(open(META))
    print('meta pack', M.get('band_eq', {}).get('version'), 'engine', M.get('engine'))
    decks = {d['id']: d for d in M['decks']}
    dA, dB = decks[A], decks[B]
    t = [t for t in M['trans'] if t['a'] == A and t['b'] == B][0]
    print('blend mix bars', t['start_bar'], t['end_bar'], 'X', t['end_bar'] - t['start_bar'])
    file_n, side = load_nudge()
    print('nudge file', {k: len(v) for k, v in file_n.items()}, 'side', {k: len(v) for k, v in side.items()})

    # Try preroll mappings: clip bar 0 corresponds to mix_bar = start_bar - preroll
    results = {}
    for preroll in (0, 4, 8, 16):
        clip_start_mix = t['start_bar'] - preroll
        # body incoming xcorr at mid-blend (rel 16, 2 bars) — used to pick mapping
        mid = t['start_bar'] + 16
        clip_bar = mid - clip_start_mix
        if clip_bar < 0 or (clip_bar + 2) * BS > len(y):
            results[preroll] = dict(ok=False, reason='out of clip')
            continue
        mix_s = y[int(clip_bar * BS):int((clip_bar + 2) * BS)]
        # incoming source bar at mix mid
        off = int(mid - dB['start_bar'])
        src_b = dB['full_map'][off][0]
        src = src_slice(B, src_b, 2, 0, file_n, side)
        inn = xcorr_lag(mix_s, src)
        offA = int(mid - dA['start_bar'])
        src_a = dA['full_map'][offA][0]
        srcA = src_slice(A, src_a, 2, 0, file_n, side)
        out = xcorr_lag(mix_s, srcA)
        results[preroll] = dict(ok=True, mid_inn=inn, mid_out=out, clip_start_mix=clip_start_mix,
                                mid_mix_bar=mid, mid_clip_bar=clip_bar, inn_src=src_b, out_src=src_a)
        print(f'preroll={preroll} mid inn lag={inn} out lag={out}')

    # pick preroll with highest incoming mid corr (incoming should be clearly in at rel 16)
    scored = [(r['mid_inn']['corr'] or -1, pr) for pr, r in results.items() if r.get('ok') and r['mid_inn']['corr'] is not None]
    if not scored:
        print('NO MAPPING'); json.dump(dict(error='no mapping', results=results), open(OUT_JSON, 'w'), indent=2); return
    preroll = max(scored)[0] and max(scored, key=lambda x: x[0])[1]
    print('chosen preroll', preroll, 'score', max(scored))
    clip_start_mix = t['start_bar'] - preroll

    rows = []
    for rel in range(0, int(t['end_bar'] - t['start_bar'])):
        mix_bar = t['start_bar'] + rel
        clip_bar = mix_bar - clip_start_mix
        if clip_bar < 0 or (clip_bar + 2) * BS > len(y) + 1:
            continue
        mix_s = y[int(clip_bar * BS):int((clip_bar + 2) * BS)]
        row = dict(rel=rel, mix_bar=mix_bar, clip_bar=clip_bar)
        for tid, d, key in ((A, dA, 'out'), (B, dB, 'inn')):
            off = int(mix_bar - d['start_bar'])
            if off < 0 or off >= len(d['full_map']):
                row[key] = dict(lag=None, corr=None, src=None)
                continue
            src_bar = d['full_map'][off][0]
            src = src_slice(tid, src_bar, 2, 0, file_n, side)
            row[key] = dict(**xcorr_lag(mix_s, src), src=src_bar)
        # also interdeck: inn vs out planned sources
        if row['out'].get('src') is not None and row['inn'].get('src') is not None:
            sA = src_slice(A, row['out']['src'], 2, 0, file_n, side)
            sB = src_slice(B, row['inn']['src'], 2, 0, file_n, side)
            row['inter'] = xcorr_lag(sA, sB)
        rows.append(row)
        flag = ''
        for k in ('out', 'inn'):
            lg, co = row[k].get('lag'), row[k].get('corr')
            if lg is not None and co is not None and co >= 0.65 and abs(lg) > 10:
                flag += f' FAIL_{k}'
        print(f"  rel={rel:2d} mix={mix_bar} out lag={row['out'].get('lag')} corr={row['out'].get('corr')}  inn lag={row['inn'].get('lag')} corr={row['inn'].get('corr')}  inter={row.get('inter')}{flag}")

    # Official test cited clip bar 32 = mix 256 if clip_bars [224,280] (preroll 16)
    official = [r for r in rows if r['mix_bar'] == 256 or r['rel'] == 16]
    out = dict(
        pack=M.get('band_eq', {}).get('version'),
        engine=M.get('engine'),
        clip=CLIP, clip_bars=float(n_bars), chosen_preroll=preroll,
        mapping_try=results, official_fail_clip_bar=32, official_fail_mix_bar=256,
        official_msg={'bar': 32, 'deck': A, 'lag': -11, 'corr': 0.89, 'kind': 'mix',
                      'overlap_start': 16, 'overlap_end': 48, 'tail': False, 'window_bars': 2},
        mid_rows=official, rows=rows,
        n_out_fail_gt10=sum(1 for r in rows if (r['out'].get('corr') or 0) >= 0.65 and r['out'].get('lag') is not None and abs(r['out']['lag']) > 10),
        n_inn_fail_gt10=sum(1 for r in rows if (r['inn'].get('corr') or 0) >= 0.65 and r['inn'].get('lag') is not None and abs(r['inn']['lag']) > 10),
        inn_lags_body=[(r['rel'], r['inn']['lag'], r['inn']['corr']) for r in rows if 4 <= r['rel'] <= 27],
        out_lags_body=[(r['rel'], r['out']['lag'], r['out']['corr']) for r in rows if 4 <= r['rel'] <= 27],
    )
    json.dump(out, open(OUT_JSON, 'w'), indent=2)
    print('wrote', OUT_JSON)

if __name__ == '__main__':
    main()
