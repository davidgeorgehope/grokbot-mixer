"""Cut a blind A/B pair for one blend: base (deck A + deck B as rendered) vs RESID_SYNC (deck B shifted by the measured
residual lag). 20 s, blend start 5 s in, identical beep at 5 s in both, identical gain. usage: render_ab.py meta blend lag_ms out_base out_cand"""
import sys, os, json, subprocess, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resid_sync as R
meta, i, lag, oa, ob = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4], sys.argv[5]
M = json.load(open(meta)); t = M['trans'][i]
s0, yA, yB = R.BD.crop_decks(M, i)
MODE = os.environ.get('AB_MARK', 'start')   # 'start' = beep at blend start; 'mid' = beep at overlap midpoint (both decks in)
sb = float(t['start_bar']) if MODE == 'start' else (float(t['start_bar']) + float(t['end_bar'])) / 2 - 4
st = int(round((sb - s0) * R.E.BS)); a0 = max(0, st - 5 * R.SR); a1 = a0 + 20 * R.SR
base = (yA + yB)[a0:a1]; cand = (yA + R.shift(yB, lag))[a0:a1]
beep_at = st - a0; n = int(0.12 * R.SR); tt = np.arange(n) / R.SR
beep = (0.25 * np.sin(2 * np.pi * 1000 * tt) * np.hanning(n)).astype(np.float32)[:, None]
g = 0.89 / max(np.abs(base).max(), np.abs(cand).max(), 1e-9)
diff = float(np.sqrt(np.mean((base - cand) ** 2)) / np.sqrt(np.mean(base ** 2)))
# drum-band (kick+snare onset envelope) difference in the overlap part only
ov = slice(beep_at, None)
def oe(y): return R.env(y.mean(1))
da, db = oe(base[ov]), oe(cand[ov]); m = min(len(da), len(db))
env_diff = float(np.linalg.norm(da[:m] - db[:m]) / (np.linalg.norm(da[:m]) + 1e-9))
for y, o in ((base, oa), (cand, ob)):
    y = y * g; y[beep_at:beep_at + n] += beep
    p = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'f32le', '-ar', str(R.SR), '-ac', '2', '-i', '-', '-b:a', '192k', o], input=np.clip(y, -1, 1).astype(np.float32).tobytes())
    assert p.returncode == 0, o
print(json.dumps(dict(meta=meta, blend=i, lag_ms=lag, rel_rms_diff=round(diff, 3), drum_env_diff=round(env_diff, 3), mark=MODE, beep_s=round(beep_at / R.SR, 2), blend_bars=[t['start_bar'], t['end_bar']])))
