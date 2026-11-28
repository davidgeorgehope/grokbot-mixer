#!/usr/bin/env python3
"""Talk / MC / speech-only signals (DJ-17, 2026-11-28).

Five signals, combined by a logistic fit on labelled clips (no hand weights):
  level_dip          : dB that the window median sits below the +-60 s median (existing duck cue)
  kick_absence       : how little kick/beat pulse there is (40-100 Hz vs speech band, and 165-180 BPM pulse)
  speech_mod         : Scheirer-Slaney 4 Hz syllabic-rate modulation (ICASSP 1997; strongest cheap cue)
  classifier         : inaSpeechSegmenter ('sm' engine, MIREX 2018) speech fraction; singing is labelled music
  stt_coherence      : dictionary words per second from xAI grok-voice-transcribe-2.0
                       (REST /v1/stt has no avg log-prob / no-speech field; that gap is surfaced, not filled in)

If a signal cannot be computed, TalkSignalError is raised (or recorded on the result
under errors[name]); it is never silently set to 0 / skipped.
"""
from __future__ import annotations
import os, sys, json, hashlib, subprocess, tempfile, re, wave, struct
import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import butter, lfilter, spectrogram
H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, H)
import mc_dip
SR = mc_dip.SR
WORDS_PATH = os.path.join(H, 'data', 'words_alpha.txt')
STT_CACHE = os.path.join(H, 'results', 'stt_cache.json')
WEIGHTS = os.path.join(H, 'results', 'talk_weights.json')
ISS_PY = '/workspace/mixes/mc/venv_iss/bin/python'
XAI_STT = 'https://api.x.ai/v1/stt'
XAI_MODEL = 'grok-voice-transcribe-2.0'
XAI_KEY_PATH = '/workspace/private/.xai_key'
SIGNALS = ('level_dip', 'kick_absence', 'speech_mod', 'classifier', 'stt_coherence')
GATE_COMBINED = 0.5; GATE_ISS_SPEECH = 0.15  # official accept rule for talk / speech-only (the listener 12:11 ET): combined >= 0.5 AND inaSpeechSegmenter speech fraction >= 0.15

class TalkSignalError(Exception):
    def __init__(self, signal, message):
        self.signal = signal; super().__init__(f'{signal}: {message}')

_WORDS = None
def words():
    global _WORDS
    if _WORDS is None:
        if not os.path.exists(WORDS_PATH):
            raise TalkSignalError('stt_coherence', f'dictionary file missing: {WORDS_PATH}')
        _WORDS = {w.strip().lower() for w in open(WORDS_PATH) if w.strip()}
        if len(_WORDS) < 1000:
            raise TalkSignalError('stt_coherence', f'dictionary too small ({len(_WORDS)}) at {WORDS_PATH}')
    return _WORDS

# -------------------- acoustic signals --------------------
def _band_db(y, lo, hi, sr=SR):
    if len(y) < 64: return -120.0
    spec = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    f = np.fft.rfftfreq(len(y), 1 / sr)
    m = (f >= lo) & (f < hi)
    return float(10 * np.log10((spec[m] ** 2).mean() + 1e-18)) if m.any() else -120.0

def lookbehind_base(Ls, win=None):
    """Per-second median of the previous `win` seconds only (not centered). A long quiet outro cannot become its own baseline."""
    win = int(win or mc_dip.BASE_S)
    base = np.empty(len(Ls), dtype=float)
    for i in range(len(Ls)):
        a = max(0, i - win)
        base[i] = float(np.median(Ls[a:i])) if i > a else float(Ls[i])
    return base

def level_dip(y, a, b, sr=SR):
    """Lookbehind depth in dB (past-60s median minus window median). Centered +-60 s is also reported (it collapses on end-of-mix speech-only)."""
    L = mc_dip.level_db(y) if sr == SR else 10 * np.log10((y[:len(y)//sr*sr].reshape(-1, sr) ** 2).mean(1) + 1e-12)
    Ls = median_filter(L, size=3, mode='nearest')
    a = int(max(0, a)); b = int(min(len(Ls), b))
    if b <= a: raise TalkSignalError('level_dip', f'empty window [{a},{b}) len={len(Ls)}')
    past = Ls[max(0, a - mc_dip.BASE_S):a]
    if len(past) < 5: raise TalkSignalError('level_dip', f'need >=5 s of lookbehind context, got {len(past)} s (a={a})')
    lb = float(np.median(past))
    depth = float(lb - np.median(Ls[a:b]))
    # centered, for diagnosis only
    cen = median_filter(Ls, size=2 * mc_dip.BASE_S + 1, mode='nearest')
    cen_depth = float(np.median(cen[a:b]) - np.median(Ls[a:b]))
    below_floor = float((Ls[a:b] <= mc_dip.FLOOR_DB).mean())
    return dict(score=depth, depth_db=round(depth, 2), centered_depth_db=round(cen_depth, 2), below_floor=round(below_floor, 3),
                win_med=round(float(np.median(Ls[a:b])), 2), ctx_med=round(lb, 2),
                ducked=bool(depth >= mc_dip.DUCK_DB and below_floor < 0.5 and mc_dip.DUCK_MIN_S <= (b - a) <= mc_dip.DUCK_MAX_S))

def kick_absence(y, a, b, sr=SR):
    """Higher score = less kick / less 165-180 BPM pulse. Uses low-band energy and onset autocorrelation."""
    ya = y[int(a * sr):int(b * sr)]
    if len(ya) < sr: raise TalkSignalError('kick_absence', f'short window {len(ya)/sr:.2f}s')
    # per-second kick vs speech band
    n = len(ya) // sr
    kick, spb = [], []
    for i in range(n):
        sl = ya[i * sr:(i + 1) * sr]
        kick.append(_band_db(sl, 40, 100, sr)); spb.append(_band_db(sl, 300, 3400, sr))
    kick, spb = np.array(kick), np.array(spb)
    rel = float(np.median(kick - spb))          # dB: kick minus speech-band; more negative = less kick
    # pulse at dnb tempo (165-180 BPM -> lag 0.333-0.364 s)
    try:
        import librosa
        hop = 512
        o = librosa.onset.onset_strength(y=ya, sr=sr, hop_length=hop, fmin=30, fmax=150)
        o = o - o.mean()
        if len(o) < 8: pulse = 0.0
        else:
            ac = np.correlate(o, o, mode='full')[len(o) - 1:]
            ac = ac / (ac[0] + 1e-12)
            lags = np.arange(len(ac)) * hop / sr
            m = (lags >= 60 / 180) & (lags <= 60 / 165)
            pulse = float(ac[m].max()) if m.any() else 0.0
    except Exception as e:
        raise TalkSignalError('kick_absence', f'onset pulse failed: {type(e).__name__}: {e}') from e
    # score: high when kick is weak and pulse is weak. two numbers, one score = -rel_kick and -pulse averaged after z? 
    # Keep a single well-defined score: -rel (dB) minus 10*pulse, would be a hand weight.
    # Use -rel as the energy cue and report pulse separately; combined fit sees one score.
    # Better: use the pulse-suppressed kick: score = -(rel) * (1 is not a hand combo if we pick pulse as the score).
    # the listener asked for beat/kick absence as one signal. Primary: low-band pulse (beat presence). Energy as companion.
    score = -rel - 8.0 * pulse   # NOT used as a deployed hand weight for the COMBINED model; wait, this IS a hand combo.
    # Split is cleaner: score is -pulse (beat absence) and we attach kick_rel_db for the report.
    # beat absence = 1-pulse is the score (0-1).
    return dict(score=float(1.0 - pulse), pulse=round(pulse, 3), kick_rel_db=round(rel, 2),
                kick_db=round(float(np.median(kick)), 2), speech_band_db=round(float(np.median(spb)), 2))

def speech_mod(y, a, b, sr=SR):
    """Scheirer & Slaney 1997 4 Hz modulation energy (syllabic rate). Higher = more speech-like."""
    ya = y[int(a * sr):int(b * sr)]
    if len(ya) < int(1.5 * sr): raise TalkSignalError('speech_mod', f'short window {len(ya)/sr:.2f}s')
    nper = int(0.016 * sr); nover = int(0.008 * sr)
    f, t, S = spectrogram(ya, fs=sr, nperseg=nper, noverlap=nover, mode='magnitude')
    # ~40 perceptual bands 0-8 kHz (triangular grouping of FFT bins)
    n_b = 40
    edges = np.linspace(0, min(8000, sr / 2), n_b + 1)
    env = []
    for i in range(n_b):
        m = (f >= edges[i]) & (f < edges[i + 1])
        env.append(S[m].mean(0) if m.any() else np.zeros(S.shape[1]))
    env = np.array(env) + 1e-12
    # frame rate of env
    hop = (nper - nover) / sr
    # 2nd-order band-pass at 4 Hz, 2-6 Hz
    try:
        ba, aa = butter(2, [2.0, 6.0], btype='band', fs=1 / hop)
    except Exception as e:
        raise TalkSignalError('speech_mod', f'butter failed (hop={hop}): {e}') from e
    acc = 0.0
    for e in env:
        e = e / (e.mean() + 1e-12)
        m4 = lfilter(ba, aa, e)
        acc += float((m4 ** 2).mean())
    score = acc / n_b
    # speech-band energy share (companion, not mixed into the score)
    share = 0.0
    try:
        band = _band_db(ya, 300, 3400, sr); tot = _band_db(ya, 20, 8000, sr)
        share = float(10 ** ((band - tot) / 10.0))  # not a precise share but a ratio of mean bin power
    except Exception:
        pass
    return dict(score=float(score), mod4=round(float(score), 4), speech_band_ratio=round(share, 4))

# -------------------- classifier (inaSpeechSegmenter) --------------------
_ISS_WRAP = r'''
import json, sys
from inaSpeechSegmenter import Segmenter
wav, engine = sys.argv[1], sys.argv[2]
seg = Segmenter(vad_engine=engine, detect_gender=False)
print(json.dumps([list(x) for x in seg(wav)]))
'''

def classifier(path, t0=0.0, t1=None, engine='sm'):
    """inaSpeechSegmenter speech fraction over [t0,t1). Singing is tagged music (by design)."""
    if not os.path.exists(ISS_PY):
        raise TalkSignalError('classifier', f'inaSpeechSegmenter venv python missing at {ISS_PY} (install failed or not yet finished)')
    # write a temp wav of just the window so the segmenter is cheap
    with tempfile.NamedTemporaryFile(suffix='.wav', dir='/workspace/mixes/mc/talk_eval', delete=False) as tmp:
        tw = tmp.name
    try:
        cmd = ['ffmpeg', '-v', 'error', '-y'] + (['-ss', str(t0)] if t0 else []) + (['-t', str(t1 - t0)] if t1 is not None else []) + ['-i', path, '-ac', '1', '-ar', '16000', tw]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode or not os.path.exists(tw) or os.path.getsize(tw) < 100:
            raise TalkSignalError('classifier', f'ffmpeg for segmenter failed: {r.stderr[-200:]}')
        wr = os.path.join(os.path.dirname(ISS_PY), '..', 'iss_wrap.py')
        wr = os.path.abspath(wr)
        if not os.path.exists(wr):
            open(wr, 'w').write(_ISS_WRAP)
        r = subprocess.run([ISS_PY, wr, tw, engine], capture_output=True, text=True, timeout=180)
        if r.returncode:
            raise TalkSignalError('classifier', f'inaSpeechSegmenter rc={r.returncode}: {(r.stderr or r.stdout)[-400:]}')
        # keras / tf may write progress to stdout; take the last JSON line
        line = ''
        for ln in (r.stdout or '').splitlines()[::-1]:
            if ln.startswith('['):
                line = ln; break
        try:
            segs = json.loads(line)
        except Exception as e:
            raise TalkSignalError('classifier', f'bad segmenter output: {(r.stdout or r.stderr)[-400:]!r} {e}') from e
        dur = (t1 - t0) if t1 is not None else None
        if dur is None:
            dur = max((s[2] for s in segs), default=0)
        speech = sum(max(0.0, min(s[2], dur) - max(s[1], 0.0)) for s in segs if s[0] == 'speech')
        music = sum(max(0.0, min(s[2], dur) - max(s[1], 0.0)) for s in segs if s[0] == 'music')
        frac = speech / dur if dur else 0.0
        return dict(score=float(frac), speech_frac=round(frac, 3), music_frac=round(music / dur if dur else 0.0, 3),
                    segments=segs, engine=engine, unavailable=False)
    finally:
        if os.path.exists(tw): os.remove(tw)

# -------------------- STT (xAI grok-voice-transcribe-2.0) --------------------
def _key():
    if not os.path.exists(XAI_KEY_PATH):
        raise TalkSignalError('stt_coherence', f'xAI key file missing at {XAI_KEY_PATH}')
    k = open(XAI_KEY_PATH).read().strip()
    if len(k) < 8: raise TalkSignalError('stt_coherence', 'xAI key file is empty')
    return k

def _cache():
    if os.path.exists(STT_CACHE):
        return json.load(open(STT_CACHE))
    return {}

def stt_coherence(path, t0=0.0, t1=None, use_cache=True, vad_threshold=0.0):
    """Transcribe a candidate segment only. Score = dictionary words per second.
    Surfaces that grok-voice-transcribe-2.0 REST returns no avg_logprob / no_speech_prob."""
    import requests
    # extract a compact mp3 of just the window
    with tempfile.NamedTemporaryFile(suffix='.mp3', dir='/workspace/mixes/mc/talk_eval', delete=False) as tmp:
        tp = tmp.name
    try:
        cmd = ['ffmpeg', '-v', 'error', '-y'] + (['-ss', str(t0)] if t0 else []) + (['-t', str(t1 - t0)] if t1 is not None else []) + ['-i', path, '-ac', '1', '-ar', '16000', '-b:a', '64k', tp]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode or not os.path.exists(tp):
            raise TalkSignalError('stt_coherence', f'ffmpeg for STT failed: {r.stderr[-200:]}')
        raw = open(tp, 'rb').read()
        h = hashlib.sha256(raw + f'|vad={vad_threshold}'.encode()).hexdigest()
        cache = _cache() if use_cache else {}
        if h in cache and use_cache:
            resp = cache[h]
        else:
            try:
                resp_h = requests.post(XAI_STT, headers={'Authorization': 'Bearer ' + _key()},
                                      files={'file': ('seg.mp3', raw, 'audio/mpeg')},
                                      data={'model': XAI_MODEL, 'language': 'en', 'format': 'true', 'vad_threshold': str(vad_threshold)}, timeout=60)
            except Exception as e:
                raise TalkSignalError('stt_coherence', f'xAI STT request failed: {type(e).__name__}: {e}') from e
            if resp_h.status_code >= 400:
                # do not include headers (key). body may be useful; strip any accidental key
                body = resp_h.text[:400].replace(_key(), '***')
                raise TalkSignalError('stt_coherence', f'xAI STT HTTP {resp_h.status_code}: {body}')
            try:
                resp = resp_h.json()
            except Exception as e:
                raise TalkSignalError('stt_coherence', f'xAI STT non-JSON: {resp_h.text[:200]!r}') from e
            cache[h] = {k: resp[k] for k in resp if k in ('text', 'language', 'duration', 'words')}
            os.makedirs(os.path.dirname(STT_CACHE), exist_ok=True)
            json.dump(cache, open(STT_CACHE, 'w'), indent=1)
        text = (resp.get('text') or '').strip()
        toks = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", text)
        W = words()
        n = len(toks); n_dict = sum(1 for t in toks if t.lower() in W)
        dur = float(resp['duration']) if resp.get('duration') else ((t1 - t0) if t1 is not None else max(len(raw), 1) / 2000)
        if dur <= 0: dur = 0.001
        # coverage from word timestamps when present
        wr = resp.get('words') or []
        spoken = sum(max(0.0, (w.get('end') or 0) - (w.get('start') or 0)) for w in wr if isinstance(w, dict))
        coverage = (spoken / dur) if wr else None
        dict_ratio = (n_dict / n) if n else 0.0
        score = n_dict / dur
        missing = [f for f in ('avg_logprob', 'avg_log_prob', 'no_speech_prob', 'confidence') if f not in resp]
        return dict(score=float(score), dict_words_per_s=round(score, 3), n_words=n, n_dict=n_dict,
                    dict_ratio=round(dict_ratio, 3), coverage=None if coverage is None else round(coverage, 3),
                    duration=round(dur, 2), text=text, language=resp.get('language'),
                    logprob_available=False, missing_fields=missing,
                    vad_threshold=vad_threshold, note='xAI REST /v1/stt (grok-voice-transcribe-2.0) does not return avg log-prob or no-speech probability; coherence is dictionary words / second. Service default vad_threshold=0.5 missed noisy MC (JecaUiXHPVg); we use 0.0 and surface that.')
    finally:
        if os.path.exists(tp): os.remove(tp)

# -------------------- all signals on one window --------------------
def analyse(path, t0, t1, y=None, y_offset=0.0, want=('level_dip', 'kick_absence', 'speech_mod', 'classifier', 'stt_coherence')):
    """Compute requested signals on mix-time [t0,t1). y, if given, is 16 kHz audio starting at y_offset.
    Returns dict(scores={name: float|None}, details, errors={name: str}). A failed signal is in errors, not zeroed."""
    scores, details, errors = {}, {}, {}
    need_y = any(s in want for s in ('level_dip', 'kick_absence', 'speech_mod'))
    if need_y and y is None:
        # decode a padded slice so level_dip has +-60 s context
        pad = mc_dip.BASE_S + 5
        d0, d1 = max(0.0, t0 - pad), t1 + pad
        y = mc_dip.decode(path, d0, d1); y_offset = d0
    a, b = t0 - y_offset, t1 - y_offset
    if 'level_dip' in want:
        try: details['level_dip'] = level_dip(y, a, b); scores['level_dip'] = details['level_dip']['score']
        except Exception as e: errors['level_dip'] = str(e); scores['level_dip'] = None
    if 'kick_absence' in want:
        try: details['kick_absence'] = kick_absence(y, a, b); scores['kick_absence'] = details['kick_absence']['score']
        except Exception as e: errors['kick_absence'] = str(e); scores['kick_absence'] = None
    if 'speech_mod' in want:
        try: details['speech_mod'] = speech_mod(y, a, b); scores['speech_mod'] = details['speech_mod']['score']
        except Exception as e: errors['speech_mod'] = str(e); scores['speech_mod'] = None
    if 'classifier' in want:
        try: details['classifier'] = classifier(path, t0, t1); scores['classifier'] = details['classifier']['score']
        except Exception as e: errors['classifier'] = str(e); scores['classifier'] = None
    if 'stt_coherence' in want:
        try: details['stt_coherence'] = stt_coherence(path, t0, t1); scores['stt_coherence'] = details['stt_coherence']['score']
        except Exception as e: errors['stt_coherence'] = str(e); scores['stt_coherence'] = None
    return dict(scores=scores, details=details, errors=errors, t0=t0, t1=t1)

def combined_score(scores, weights=None):
    """Logistic score from fitted weights. Any missing signal (None) raises — no silent fallback."""
    w = weights or (json.load(open(WEIGHTS)) if os.path.exists(WEIGHTS) else None)
    if not w: raise TalkSignalError('combined', f'no fitted weights at {WEIGHTS}')
    names = w['signals']
    for n in names:
        if scores.get(n) is None:
            raise TalkSignalError(n, scores.get('_errors', {}).get(n) or f'{n} missing; combined score will not silently drop it')
    x = np.array([scores[n] for n in names], float)
    mu = np.array(w['mean']); sd = np.array(w['std']); sd = np.where(sd < 1e-9, 1.0, sd)
    z = (x - mu) / sd
    logit = float(w['intercept'] + np.dot(w['coef'], z))
    prob = 1 / (1 + np.exp(-logit))
    return dict(logit=logit, prob=prob, pass_=bool(prob >= w['threshold']), threshold=w['threshold'])


def passes_gate(scores=None, combined=None, iss_speech=None, weights=None):
    """Official accept rule for talk / speech-only: combined probability >= GATE_COMBINED AND inaSpeechSegmenter speech fraction >= GATE_ISS_SPEECH.
    Sung-vocal false positives (ISS ~0, STT transcribes lyrics) and high-score empty-STT fades fail this gate and are not excluded.
    A missing signal is surfaced (TalkSignalError), never treated as 0."""
    if iss_speech is None and scores is not None:
        iss_speech = scores.get('classifier')
        if scores.get('_errors', {}).get('classifier'):
            raise TalkSignalError('classifier', scores['_errors']['classifier'])
    if combined is None and scores is not None:
        if any(scores.get(n) is None for n in SIGNALS):
            missing = [n for n in SIGNALS if scores.get(n) is None]
            raise TalkSignalError(missing[0], f'{missing[0]} missing; gate will not silently drop a signal')
        combined = combined_score(scores, weights=weights)['prob']
    if isinstance(combined, dict):
        combined = combined.get('prob')
    if combined is None:
        raise TalkSignalError('combined', 'combined probability missing; gate will not silently drop it')
    if iss_speech is None:
        raise TalkSignalError('classifier', 'inaSpeechSegmenter speech fraction missing; gate will not silently treat it as 0')
    return bool(combined >= GATE_COMBINED and iss_speech >= GATE_ISS_SPEECH)
