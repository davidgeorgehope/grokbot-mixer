#!/usr/bin/env python3
"""MC-dip detector (DJ-17, 2026-11-28). Live and radio-style pro sets duck the music so the DJ / MC can talk or hype the crowd.
That is not mixing, so those windows (and any blend that touches them) must stay out of pro pass rates and pro training data.

A MC dip = a DUCK RUN with SPEECH in it:
  duck   : 1 s level (dBFS RMS, 3 s median) sits >= DUCK_DB below the rolling +-BASE_S median for DUCK_MIN_S..DUCK_MAX_S,
           and the bed is not silent (level > FLOOR_DB). Runs closer than MERGE_S are merged.
  speech : Silero VAD (speech prob > SPEECH_P, ~32 ms frames) totals >= SPEECH_MIN_S inside the run (+-PAD_S),
           and it is confined to the duck (little speech in the 8 s either side). A sung vocal that continues after the bed returns
           (Shogun set, ~2149-2172 s, checked with Demucs: vocal level == bed level and carries on after) is the track's vocal, not an MC.
Plain breakdowns / risers / drops duck without speech, so they do not fire. Clip F (Maduk 4298-4360 s) is the positive; clips A-D, G are the
negatives (tests: protrans/tests/test_mc_dip.py). Thresholds were set on those seven clips, not tuned on the corpus.
API:   detect(path) -> [dict(t0,t1,depth_db,speech_s,peak_p)]     overlaps(dips, a, b, pad=0) -> bool
CLI:   python3 protrans/mc_dip.py scan <video_id|path> ...  |  corpus  (all corpus_v2 mixes -> results/mc_dips.json)"""
import os, sys, json, subprocess, numpy as np
from scipy.ndimage import median_filter
H = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(H, 'results', 'mc_dips.json')
SR = 16000
DUCK_DB = 6.0; DUCK_MIN_S = 5; DUCK_MAX_S = 90; BASE_S = 60; MERGE_S = 3; FLOOR_DB = -55.0
SPEECH_P = 0.5; SPEECH_MIN_S = 2.0; PAD_S = 3
CONTAIN_S = 8; CONTAIN_FRAC = 0.3   # speech must be CONFINED to the duck: speech density in the CONTAIN_S before and after the run < CONTAIN_FRAC x the density inside
                                    # (a sung vocal that carries on after the bed comes back is the track's own vocal, not an MC)
_vad = None
def _model():
    global _vad
    if _vad is None:
        import torch; torch.set_num_threads(int(os.environ.get('MC_THREADS', '2')))
        from silero_vad import load_silero_vad; _vad = load_silero_vad()
    return _vad
def decode(path, t0=0.0, t1=None):
    cmd = ['ffmpeg', '-v', 'error'] + (['-ss', str(t0)] if t0 else []) + (['-t', str(t1 - t0)] if t1 else []) + ['-i', path, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-']
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.float32)
def level_db(y):
    n = len(y) // SR; return 10 * np.log10((y[:n * SR].reshape(n, SR) ** 2).mean(1) + 1e-12)
def duck_runs(L):
    Ls = median_filter(L, size=3, mode='nearest'); base = median_filter(Ls, size=2 * BASE_S + 1, mode='nearest')
    d = (Ls < base - DUCK_DB) & (Ls > FLOOR_DB); runs = []; i = 0
    while i < len(d):
        if d[i]:
            j = i
            while j + 1 < len(d) and d[j + 1]: j += 1
            runs.append([i, j + 1]); i = j + 1
        else: i += 1
    m = []
    for r in runs:
        if m and r[0] - m[-1][1] <= MERGE_S: m[-1][1] = r[1]
        else: m.append(r)
    return [(a, b, float(np.median(base[a:b]) - np.median(Ls[a:b]))) for a, b in m if DUCK_MIN_S <= b - a <= DUCK_MAX_S]
def speech_prob(y, a, b):
    """per-32 ms Silero speech prob over seconds [a,b) of y (1-D 16 kHz)"""
    import torch; m = _model(); m.reset_states(); x = torch.from_numpy(y[a * SR:b * SR].copy()); p = []
    with torch.no_grad():
        for i in range(0, len(x) - 511, 512): p.append(float(m(x[i:i + 512], SR)))
    return np.array(p)

SPEECH_ONLY_MAX_S = 180
SPEECH_ONLY_LOOKBACK_S = 120  # longer than BASE_S so a 70 s outro does not become its own baseline mid-run
def lookbehind_base(Ls, win=None):
    """Median of the previous `win` seconds only. A long quiet outro cannot become its own baseline (centered +-BASE_S does)."""
    win = int(win or BASE_S)
    base = np.empty(len(Ls), dtype=float)
    for i in range(len(Ls)):
        a = max(0, i - win)
        base[i] = float(np.median(Ls[a:i])) if i > a else float(Ls[i])
    return base
def speech_only_runs(y, y_offset=0.0):
    """Speech with no / very low music bed (radio outro, speech-only). Not the same as MC talk over a lowered-but-present bed.

    Why the duck detector misses these: (1) the bed may sit at or below FLOOR_DB in the pauses, which breaks a duck run;
    (2) at the end of a mix a 60-90 s speech section pulls the *centered* +-60 s median down with it, so depth -> 0;
    (3) the run may be longer than DUCK_MAX_S (90 s).

    This path uses a lookbehind baseline, merges across floor-silent pauses, allows up to SPEECH_ONLY_MAX_S, then requires Silero speech inside.
    """
    L = level_db(y); Ls = median_filter(L, size=3, mode='nearest'); base = lookbehind_base(Ls, SPEECH_ONLY_LOOKBACK_S)
    quiet = (Ls <= base - DUCK_DB) | (Ls <= FLOOR_DB)
    runs = []; i = 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j + 1 < len(quiet) and quiet[j + 1]: j += 1
            runs.append([i, j + 1]); i = j + 1
        else: i += 1
    m = []
    for r in runs:
        if m and r[0] - m[-1][1] <= MERGE_S: m[-1][1] = r[1]
        else: m.append(r)
    out = []
    for a, b in m:
        # drop leading/trailing floor-only frames (trail-out silence is not talk)
        while a < b and Ls[a] <= FLOOR_DB: a += 1
        while b > a and Ls[b - 1] <= FLOOR_DB: b -= 1
        if not (DUCK_MIN_S <= b - a <= SPEECH_ONLY_MAX_S): continue
        a2, b2 = max(0, a - PAD_S), min(len(L), b + PAD_S)
        p = speech_prob(y, a2, b2); hit = p > SPEECH_P
        sp = float(hit[int((max(a - PAD_S, a2) - a2) * SR / 512):int((min(b + PAD_S, b2) - a2) * SR / 512)].sum() * 512 / SR)
        if sp < SPEECH_MIN_S: continue
        depth = float(np.median(base[a:b]) - np.median(Ls[a:b]))
        cen = median_filter(Ls, size=2 * BASE_S + 1, mode='nearest')
        cen_depth = float(np.median(cen[a:b]) - np.median(Ls[a:b]))
        out.append(dict(t0=round(a + y_offset, 1), t1=round(b + y_offset, 1), depth_db=round(depth, 1),
                        centered_depth_db=round(cen_depth, 1), speech_s=round(sp, 1), peak_p=round(float(p.max()), 2),
                        kind='speech_only'))
    return out

def detect(path_or_y, y_offset=0.0):
    y = decode(path_or_y) if isinstance(path_or_y, str) else path_or_y
    L = level_db(y); out = []
    for a, b, depth in duck_runs(L):
        a2, b2 = max(0, a - CONTAIN_S), min(len(L), b + CONTAIN_S); p = speech_prob(y, a2, b2); hit = p > SPEECH_P
        fr = lambda s, e: float(hit[int((s - a2) * SR / 512):int((e - a2) * SR / 512)].mean()) if e > s else 0.0
        d_in = fr(a, b); sp = float(hit[int((max(a - PAD_S, a2) - a2) * SR / 512):int((min(b + PAD_S, b2) - a2) * SR / 512)].sum() * 512 / SR)
        d_pre, d_post = fr(a2, a), fr(b, b2)
        if sp >= SPEECH_MIN_S and d_pre < CONTAIN_FRAC * d_in and d_post < CONTAIN_FRAC * d_in:
            out.append(dict(t0=round(a + y_offset, 1), t1=round(b + y_offset, 1), depth_db=round(depth, 1), speech_s=round(sp, 1), peak_p=round(float(p.max()), 2), dens_in=round(d_in, 3), dens_pre=round(d_pre, 3), dens_post=round(d_post, 3), kind='mc_duck'))
    # speech-only (no / very low bed): lookbehind candidates. Official accept is the gated rule
    # (combined >= 0.5 AND inaSpeechSegmenter speech >= 0.15) in talk_signals.passes_gate; ungated
    # acoustic hits are not returned (sung vocals and empty-STT fades must not be excluded).
    # confirm=True runs ISS + STT + the gate (needs a source path). confirm=False (default when
    # detect() is given an array, as in tests) returns only MC-duck hits; use speech_only_runs() for candidates.
    return out
def overlaps(dips, a, b, pad=0.0):
    return any(d['t0'] - pad < b and d['t1'] + pad > a for d in dips)
def mc_windows(video_id):
    """list of MC-dip dicts for a corpus mix (from results/mc_dips.json); [] when none / not scanned"""
    if not os.path.exists(OUT): return []
    return json.load(open(OUT)).get('mixes', {}).get(video_id, {}).get('dips', [])
def scanned(video_id):
    return os.path.exists(OUT) and video_id in json.load(open(OUT)).get('mixes', {})
if __name__ == '__main__':
    if sys.argv[1] == 'scan':
        for a in sys.argv[2:]:
            p = a if os.path.exists(a) else os.path.join(H, 'corpus_v2', 'work', 'mixes', a + '.m4a'); print(a, detect(p))
    elif sys.argv[1] == 'corpus':
        import mc_dip_corpus; mc_dip_corpus.main(sys.argv[2:])
