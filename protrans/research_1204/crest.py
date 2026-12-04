"""Flam proxy on the mixed clip: bar-folded kick+snare onset template of the summed audio after the beep; crest = peak/mean
(higher = hits stack in one place = tighter; a flam splits each hit into two smaller peaks)."""
import sys, os, json, subprocess, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resid_sync as R
def load(p):
    b = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', p, '-f', 'f32le', '-ac', '2', '-ar', '44100', '-'], capture_output=True).stdout
    return np.frombuffer(b, np.float32).reshape(-1, 2)
from scipy.ndimage import gaussian_filter1d
out = {}
for p in sys.argv[1:]:
    y = load(p)[int(5.2 * R.SR):]; e = gaussian_filter1d(R.env(y.mean(1)), 0.5 * R.FR / 1000)
    nb = int(len(y) / R.E.BS); f, c = R.fold(e, range(nb))
    out[os.path.basename(p)] = round(float(f.max() / (f.mean() + 1e-9)), 3)
print(json.dumps(out))
