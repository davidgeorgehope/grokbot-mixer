"""Listener verdicts (the listener's blind A/B answers) for EVALUATION ONLY (2026-12-05).

They used to become joint-picker training groups (issue #24, 2026-11-27..12-05). the listener's rule 2026-12-05: models learn
from pro DJ blends only; his ratings are evaluation only. pref_rows() now raises NonProLabel (protrans/pro_only.py);
load()/kind()/usable() stay for scoring how our picks fared with him.
"""
from __future__ import annotations
import copy, json, os, sys
import numpy as np

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, H)
PREFS = os.path.join(H, 'listener_prefs.jsonl')
CRATE = '/workspace/mixes/src2'
STRENGTH = {'strong': 1.0, 'mild': 0.5, 'tiny': 0.25}
ENGINE_AB = {'joint', 'default', 'a', 'b'}


def load():
    if not os.path.exists(PREFS):
        return []
    return [json.loads(l) for l in open(PREFS) if l.strip()]


def strength_of(p):
    return STRENGTH.get(str(p.get('strength') or 'strong').lower(), 1.0)


def parse_win(w):
    """['n'|'lb', end, None, cue0, X] -> (exit_1based, cue_1based, X)."""
    e, ib, X = int(w[1]), int(w[3]), int(w[4])
    return e - X + 1, ib + 1, X


def placement(p, key='win'):
    if p.get('exit') is not None and p.get('cue') is not None and p.get('X') is not None:
        return float(p['exit']), float(p['cue']), int(p['X'])
    w = p.get(key)
    if w:
        ex, cu, X = parse_win(w)
        return float(ex), float(cu), int(X)
    return None


def _ab_wins(p):
    wj, wd = p.get('win_joint'), p.get('win_default')
    if not (wj and wd):
        return None
    pref = str(p.get('preferred') or '').lower()
    if pref == 'joint':
        return wj, wd
    if pref == 'default':
        return wd, wj
    return None


def kind(p):
    pref = str(p.get('preferred') or '').lower()
    if pref == 'pro':
        return None
    if _ab_wins(p):
        return 'engine_ab'
    if pref == 'ours' and placement(p) is not None and p.get('id'):
        return 'ours_vs_pro'
    return None


def usable(prefs=None):
    return [p for p in (prefs if prefs is not None else load()) if kind(p)]


def load_section(yt_id, root=CRATE):
    """Corpus-style sections (phases + bass_by_section) from st/<id>.json, else the simple sections file."""
    gp = os.path.join(root, 'st', f'{yt_id}.json')
    sp = os.path.join(root, 'st', f'{yt_id}.sections.json')
    if os.path.exists(gp):
        here = os.path.dirname(H)  # /workspace/mixes/protrans
        if here not in sys.path:
            sys.path.insert(0, here)
        import structure as ST
        g = json.load(open(gp))
        B = g['bar']
        drums = np.asarray(B.get('drums') or B.get('all'), float)
        bass = np.asarray(B.get('bass') or B.get('low') or drums, float)
        n = int(min(len(drums), len(bass)))
        labels = ST.label_phases(dict(drums=drums[:n], bass=bass[:n], n=n))
        spans = ST.phase_spans(labels)
        drops = [(int(s), int(e)) for name, s, e in spans if name == 'drop']
        brks = [(int(s), int(e)) for name, s, e in spans if name == 'breakdown']
        outro = next((s for name, s, e in spans if name == 'outro'), None)
        first = drops[0][0] if drops else 0

        def mean_band(seg):
            s, e = seg
            e = min(n, e); s = max(0, min(s, e))
            if e <= s:
                return None
            return dict(bass=round(float(np.mean(bass[s:e])), 2),
                        drums=round(float(np.mean(drums[s:e])), 2),
                        energy=round(float(np.mean(np.maximum(bass[s:e], drums[s:e]))), 2))

        return dict(n_bars=n, intro_end=int(first), drop1=int(first) if drops else 0,
                    breakdown=int(brks[0][0]) if brks else None,
                    drop2=int(drops[1][0]) if len(drops) > 1 else None,
                    outro_start=None if outro is None else int(outro), music_end=n, drops=drops,
                    phases=[{'name': name, 'start': int(s), 'end': int(e)} for name, s, e in spans],
                    bass_by_section={name: mean_band((s, e)) for name, s, e in spans},
                    intro_len=int(first), n_drops=len(drops))
    if os.path.exists(sp):
        s = json.load(open(sp))
        s.setdefault('intro_len', s.get('intro_end') or s.get('drop1') or 0)
        s.setdefault('n_drops', len(s.get('drops') or []))
        return s
    raise FileNotFoundError(f'no sections for {yt_id} under {root}/st')


def pref_rows(*a, **k):
    """Removed: verdicts are not training rows any more. Fails loudly for any stale caller."""
    sys.path.insert(0, os.path.dirname(H))
    import pro_only
    pro_only._fail('listener_prefs.pref_rows', 'listener verdicts cannot become training rows')
