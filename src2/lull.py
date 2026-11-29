"""E4 preview for planning (joint path): per-bar short-term loudness (ffmpeg ebur128 S, 3 s, the same measure guardrails E4 uses) of each source,
relative to the track's own median; a 'lull' is a run of bars > E4_db under it longer than E4_bars. Cached in st/<id>.lull.json (keyed on the wav's size/mtime)."""
import subprocess, re, json, os, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); E4_DB, E4_BARS = 6.0, 11.82
# planning proxy only (guardrails E4 itself is unchanged): the mix median sits ~2 dB under a track's own median S, so the proxy flags a run > LULL_DB=8 under
# the track's median. Checked on the two rendered Mix 11 plans: at 6 dB it flagged d6's zEvLs/9Hgl runs, which pass E4 in the full mix; at 8 dB it flags
# exactly the one E4 the ML render failed (GgG1Cd9zITE bars 80-94 at 10:53) and nothing in d6.
LULL_DB = float(os.environ.get('LULL_DB', 8.0))
def bar_lufs(y):
    w = f'{HERE}/st/{y}.wav'; c = f'{HERE}/st/{y}.lull.json'; st = os.stat(w); key = f'{st.st_size}:{int(st.st_mtime)}'
    if os.path.exists(c):
        j = json.load(open(c))
        if j.get('key') == key: return np.array(j['bars'])
    o = subprocess.run(['ffmpeg', '-nostats', '-i', w, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True).stderr.replace('-inf', '-120')
    L = np.array([(float(t), float(s)) for t, s in re.findall(r't:\s*([\d.]+)\s+TARGET.*?S:\s*(-?[\d.]+)', o)])
    d = json.load(open(f'{HERE}/st/{y}.json'))['downs']; B = 4 * 60 / 174.0
    bars = [float(L[(L[:, 0] >= x + B) & (L[:, 0] < x + 2 * B), 1].mean()) if ((L[:, 0] >= x + B) & (L[:, 0] < x + 2 * B)).any() else -120.0 for x in d]   # S at t covers the 3 s before t
    json.dump(dict(key=key, bars=bars), open(c, 'w')); return np.array(bars)
def lull_runs(y):
    b = bar_lufs(y); med = np.median(b[b > -60]); low = b < med - LULL_DB; out = []; i = 0
    while i < len(low):
        if low[i]:
            j = i
            while j < len(low) and low[j]: j += 1
            if j - i > E4_BARS: out.append((i, j))
            i = j
        else: i += 1
    return out
def solo_lull(y, s, e):
    return [(a, b) for a, b in lull_runs(y) if min(e, b) - max(s, a) > E4_BARS]
