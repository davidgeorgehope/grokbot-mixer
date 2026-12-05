"""Listener preference labels for the learned picker (2026-11-27; engine A/B + Mix 11, 2026-11-29).

A verdict becomes a training group for the joint (exit, cue, length) picker. Nothing is pinned
at render time: the pair only enters training, like any pro row.

Kinds
  ours_vs_pro  preferred "ours" (or an explicit win/exit) over the pro. Labels are our placement.
  engine_ab    preferred "joint" or "default" (or A/B) between two of our windows. Labels are the
               winner's placement, so blend length is learned from the comparison (Mix 11: 32 vs 16).
  preferred "pro" is already the pro label on that official row; it is not duplicated.

Weight: joint_picker.pref_weight(n_usable) * strength, with strength mild=0.5, tiny=0.25, else 1.
The ramp is 0 below 3 usable verdicts and full at 6, so a single verdict cannot swing the pack.
Usable = ours_vs_pro + engine_ab (not "preferred == ours" only).

Data: listener_prefs.jsonl (one JSON per verdict). Used when a pack is trained with these rows;
the live pack is untouched until a retrain is promoted.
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


def _menus(r, default_win=None):
    import picker_1119b as B
    if default_win is not None:
        ex, cu, X = parse_win(default_win)
        r['dex'], r['dcue'], r['dX'] = float(ex), float(cu), int(X)
    r['E'] = B.exit_cands(r, r['dex'])
    r['C'] = B.cue_cands(r, r['dcue'])
    r['Erel'] = np.array([B.rel(__import__('picker_1119').acc_err(c['v'], r['pro_out'], __import__('picker_1119').bnd_a(r['sa']))) for c in r['E']])
    r['Crel'] = np.array([B.rel(__import__('picker_1119').acc_err(c['v'], r['pro_in'], __import__('picker_1119').bnd_b(r['sb']))) for c in r['C']])
    return r


def _label(r0, ident, ex, cu, X, strength, kind_, default_win=None, extra=None):
    r = {k: v for k, v in r0.items() if not k.startswith('X')}
    r = copy.deepcopy(r)
    r['id'] = ident
    r['pro_out'], r['pro_in'], r['pro_ov'] = float(ex), float(cu), float(X)
    r['set'] = 'pref'
    r['pref_strength'] = float(strength)
    r['pref_kind'] = kind_
    if extra:
        r.update(extra)
    return _menus(r, default_win)


def crate_row(a, b, default_win, pref_win, ident, strength, kind_, root=CRATE):
    sa, sb = load_section(a, root), load_section(b, root)
    ex, cu, X = parse_win(pref_win)
    r0 = dict(id=ident, src='listener', dj='listener', mix='listener', idx=0,
              sa=sa, sb=sb, bpm=(None, None), feat_cands=[], hist=None, def_src='listener')
    return _label(r0, ident, ex, cu, X, strength, kind_, default_win=default_win,
                  extra=dict(pref_wins=[default_win, pref_win], pref_a=a, pref_b=b))


def pref_rows(built_by_id, prefs=None, root=CRATE):
    """Training rows for every usable verdict. Engine A/B on crate-only pairs (Mix 11) use st/ sections."""
    out, skipped = [], []
    for i, p in enumerate(prefs if prefs is not None else load()):
        k = kind(p)
        if k is None:
            continue
        st = strength_of(p)
        if k == 'ours_vs_pro':
            r0 = built_by_id.get(p['id'])
            if r0 is None:
                skipped.append((p.get('id'), 'no built row'))
                continue
            ex, cu, X = placement(p)
            out.append(_label(r0, p['id'] + '#pref', ex, cu, X, st, k,
                              extra=dict(pref_wins=[p.get('win')] if p.get('win') else [])))
        elif k == 'engine_ab':
            win, lose = _ab_wins(p)
            ex, cu, X = parse_win(win)
            ident = str(p.get('id') or f'ab_{i}') + '#ab'
            r0 = built_by_id.get(p['id']) if p.get('id') else None
            if r0 is not None:
                out.append(_label(r0, ident, ex, cu, X, st, k, default_win=lose,
                                  extra=dict(pref_wins=[win, lose])))
            elif p.get('a') and p.get('b'):
                try:
                    out.append(crate_row(p['a'], p['b'], lose, win, ident, st, k, root=root))
                except FileNotFoundError as e:
                    skipped.append((ident, str(e)))
            else:
                skipped.append((ident, 'no built row and no a/b'))
    if skipped:
        print('listener_prefs skipped:', skipped, flush=True)
    return out
