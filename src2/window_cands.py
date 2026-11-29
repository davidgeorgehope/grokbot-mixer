"""Section-window nominator used to label corpus_v2 features.

The live WINDOW_PLANNER flag and its mid-track selector were removed on
2026-11-29 (yt-dj-crate#29). nominate / section_at / engine_cands /
classify_pro_shape stay so corpus_v2_pipeline and a later rebuild can
still describe mid-track section windows from track structure.
"""
from __future__ import annotations


def phrase(x, q=8):
    return int(round(float(x) / q) * q)


def section_at(s, bar):
    """Return (section, info) at a source bar.

    section is one of intro, drop, breakdown, outro, other.
    A bar sitting on the exclusive end of drop1 (bar == breakdown) is the
    breakdown, so a window that *ends* there (e=breakdown) still plays the
    last bars of drop1 — that is the drop1_end type.
    """
    info = dict(in_drop=False, in_intro=False, in_breakdown=False, in_outro=False,
                hit='other', near_drop1_end=False, drop_i=None, drop_len=None)
    if s is None or bar is None:
        return 'other', info
    bar = int(round(float(bar)))
    intro = int(s.get('intro_end') or s.get('drop1') or 0)
    drops = [list(map(int, d)) for d in (s.get('drops') or [])]
    bd = s.get('breakdown')
    bd = int(bd) if bd is not None else None
    outro = s.get('outro_start')
    outro = int(outro) if outro is not None else None
    end = int(s.get('music_end') or s.get('n_bars') or 0)
    for i, (a, b) in enumerate(drops):
        if a <= bar < b:
            info.update(in_drop=True, hit=f'drop{i+1}', drop_i=i, drop_len=b - a,
                        near_drop1_end=(i == 0 and bd == b and b - 16 <= bar < b))
            return 'drop', info
    if bar < intro:
        info.update(in_intro=True, hit='intro')
        return 'intro', info
    next_drop = drops[1][0] if len(drops) > 1 else None
    if bd is not None:
        hi = next_drop if next_drop is not None else (outro or end)
        if bd <= bar < hi:
            info.update(in_breakdown=True, hit='breakdown')
            return 'breakdown', info
    if outro is not None and bar >= outro:
        info.update(in_outro=True, hit='outro')
        return 'outro', info
    return 'other', info


def legal(e, ib, X, sa, sb, min_in_left=48, min_out_left=None):
    na = int(sa.get('music_end') or sa.get('n_bars') or 0)
    nb = int(sb.get('music_end') or sb.get('n_bars') or 0)
    if X not in (16, 32) or e is None or ib is None:
        return False
    if e - X < 0 or e > na + 8:
        return False
    if ib < 0 or ib + X > nb + 8:
        return False
    if (nb - ib) < min_in_left:
        return False
    return True


def _drop_ibs(drops, min_in_left, sb, X):
    """Incoming cue bars: the start of each drop, every +32 phrase still
    inside a long drop, and the mid phrase of a long drop.
    """
    ibs = []
    seen = set()
    for i, (a, b) in enumerate(drops):
        start = phrase(a)

        def add(ib, is_start):
            ib = phrase(ib)
            if ib in seen or not (a <= ib < b):
                return
            seen.add(ib)
            ibs.append((ib, i + 1, is_start, start))

        add(start, True)
        k = start + 32
        while k < b:
            add(k, False)
            k += 32
        if b - a >= 48:
            add(phrase((a + b) // 2), False)
    return ibs


def nominate(sa, sb, X=16, min_in_left=48):
    """Candidate windows from both decks' sections. Each item is
    dict(type, win=[kind,e,None,ib,X], ...). Types: outro_intro, drop1_end,
    breakdown_drop.
    """
    cands = []
    na = int(sa.get('music_end') or sa.get('n_bars') or 0)
    drops_a = [list(map(int, d)) for d in (sa.get('drops') or [])]
    drops_b = [list(map(int, d)) for d in (sb.get('drops') or [])]
    bd = sa.get('breakdown')
    bd = int(bd) if bd is not None else None

    e = phrase(min(na, (na // 8) * 8))
    drop1 = int(sb.get('drop1') or sb.get('intro_end') or 0)
    ib = phrase(max(0, drop1 - X))
    if legal(e, ib, X, sa, sb, min_in_left=16):
        cands.append(dict(type='outro_intro', win=['n', e, None, ib, X]))

    ibs = _drop_ibs(drops_b, min_in_left, sb, X)
    if bd is not None:
        e1 = phrase(bd)
        for ib, di, is_start, dstart in ibs:
            if legal(e1, ib, X, sa, sb, min_in_left=min_in_left):
                cands.append(dict(type='drop1_end', win=['n', e1, None, ib, X],
                                  in_drop=di, ib_is_start=is_start, drop_start=dstart))
        next_drop = drops_a[1][0] if len(drops_a) > 1 else None
        hi = int(next_drop) if next_drop is not None else int(sa.get('outro_start') or na)
        e_opts = sorted({phrase(bd + X), phrase(min(hi, bd + X)), phrase(hi)})
        for e_bd in e_opts:
            ov = max(0, min(e_bd, hi) - max(e_bd - X, bd))
            if ov < 8:
                continue
            for ib, di, is_start, dstart in ibs:
                if legal(e_bd, ib, X, sa, sb, min_in_left=min_in_left):
                    cands.append(dict(type='breakdown_drop', win=['n', e_bd, None, ib, X],
                                      in_drop=di, ib_is_start=is_start, drop_start=dstart, ov=ov))

    seen, out = set(), []
    for c in cands:
        k = (c['type'], tuple(c['win']))
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out


def engine_cands(sa, sb, X, e_max=None, ia=0, na=None, nb=None):
    """(kind, e, ib) mid-track section windows from nominate()."""
    out = []
    for c in nominate(sa, sb, X=X):
        kind, e, _p, ib, Xx = c['win']
        if Xx != X or kind != 'n':
            continue
        if e_max is not None and e > e_max:
            continue
        if ia is not None and e - X < int(ia):
            continue
        out.append((kind, e, ib))
    return out


def classify_pro_shape(shape, near_drop1_end=False, pair_id=None):
    """Map a pro section-shape label (from locates) to a planner type."""
    if pair_id == 'hybrid_minds_ukf__19' or near_drop1_end and shape == 'drop>drop':
        return 'drop1_end'
    if shape in ('drop>intro', 'outro>intro'):
        return 'outro_intro'
    if shape == 'breakdown>drop':
        return 'breakdown_drop'
    if shape == 'drop>drop':
        return 'drop_drop'
    if shape:
        return 'other'
    return 'unknown'
