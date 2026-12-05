#!/usr/bin/env python3
"""Per-bar audio features for the overlay score (numpy only, identical on every host).
Reads mono float32 22050 Hz PCM on stdin; writes an npz: band [n,3] dB (DJ-mixer bands <150 / 150-4000 / >=4000 Hz,
the deck_sep edges) and mel [n,32] dB (32 triangular mel bins 30 Hz..11 kHz). Bar = 1.3793 s (174 BPM), bar 0 = t 0.
Usage: ffmpeg ... -f f32le - | overlay_feats.py out.npz"""
import sys
import numpy as np
SR = 22050; BAR = 1.3793; NFFT = 2048; HOP = 512; NMEL = 32; EDGES = (150.0, 4000.0)


def hz2mel(f): return 2595.0 * np.log10(1 + np.asarray(f, float) / 700.0)
def mel2hz(m): return 700.0 * (10 ** (np.asarray(m, float) / 2595.0) - 1)


def melbank():
    f = np.fft.rfftfreq(NFFT, 1 / SR); pts = mel2hz(np.linspace(hz2mel(30), hz2mel(11000), NMEL + 2))
    W = np.zeros((NMEL, len(f)))
    for i in range(NMEL):
        lo, c, hi = pts[i], pts[i + 1], pts[i + 2]
        W[i] = np.clip(np.fmin((f - lo) / (c - lo), (hi - f) / (hi - c)), 0, None)
    return W, pts[1:-1]


MEL_W, MEL_CENTRES = melbank()
MEL_BAND = np.where(MEL_CENTRES < EDGES[0], 0, np.where(MEL_CENTRES < EDGES[1], 1, 2))


def bar_feats(y):
    y = np.asarray(y, np.float32); f = np.fft.rfftfreq(NFFT, 1 / SR); win = np.hanning(NFFT).astype(np.float32)
    nfr = max(0, (len(y) - NFFT) // HOP + 1); fpb = BAR * SR / HOP; n = int(nfr // fpb)
    masks = [f < EDGES[0], (f >= EDGES[0]) & (f < EDGES[1]), f >= EDGES[1]]
    B = np.zeros((n, 3)); M = np.zeros((n, NMEL))
    for i in range(n):
        s, e = int(round(i * fpb)), int(round((i + 1) * fpb))
        idx = np.arange(s, e)[:, None] * HOP + np.arange(NFFT)[None, :]
        P = np.abs(np.fft.rfft(y[idx] * win, axis=1)) ** 2
        p = P.mean(0); B[i] = [p[m].sum() for m in masks]; M[i] = MEL_W @ p
    db = lambda x: 10 * np.log10(np.maximum(x, 1e-10))
    return db(B).astype(np.float32), db(M).astype(np.float32)


if __name__ == '__main__':
    y = np.frombuffer(sys.stdin.buffer.read(), np.float32)
    B, M = bar_feats(y)
    np.savez_compressed(sys.argv[1], band=B, mel=M)
    print(sys.argv[1], B.shape[0], flush=True)
