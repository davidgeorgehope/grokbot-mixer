#!/usr/bin/env python3
"""Cheap speech-only pass over the pro corpus (no full re-scan, no whole-mix STT).

For mixes with audio on disk: decode, run speech_only_runs (lookbehind + VAD), drop windows already
covered by an existing MC-dip, then confirm remaining candidates with inaSpeechSegmenter + xAI STT
and the fitted combined score. STT/classifier are only called on those candidates.

For mixes with no local audio: mine already-computed E2 events in results/mc_parts for long quiet
stretches not covered by a dip, and list them as unverified candidates (no download in this pass
unless --fetch is set).
"""
import os, sys, json, glob, time, traceback
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import mc_dip, mc_dip_corpus as M, talk_signals as ts
OUT = os.path.join(H, 'results', 'speech_only.json')
PARTS = os.path.join(H, 'results', 'speech_only_parts')

def existing_dips(vid):
    p = os.path.join(M.PARTS, vid + '.json')
    if not os.path.exists(p): return []
    rec = json.load(open(p))
    return rec.get('dips') or [], rec

def audio_path(vid):
    p = os.path.join(M.LOCAL, vid + '.m4a')
    if vid in M.EXTRA and os.path.exists(M.EXTRA[vid]):
        return M.EXTRA[vid] if not os.path.exists(p) else p
    return p if os.path.exists(p) else None

def e2_clusters(rec, min_span=5.0, min_n=3):
    ev = [e for e in rec.get('events') or [] if e.get('check') == 'E2']
    ev.sort(key=lambda e: e['t'])
    out, cur = [], []
    for e in ev:
        if not cur or e['t'] - cur[-1]['t_end'] <= 8:
            cur.append(e)
        else:
            if cur: out.append(cur)
            cur = [e]
    if cur: out.append(cur)
    dips = rec.get('dips') or []
    hits = []
    for c in out:
        t0, t1 = c[0]['t'], c[-1]['t_end']
        if (t1 - t0) < min_span and len(c) < min_n: continue
        if mc_dip.overlaps(dips, t0, t1, pad=1): continue
        hits.append(dict(t0=round(t0, 1), t1=round(t1, 1), n=len(c), min_mag=round(min(e['mag'] for e in c), 1), kind='e2_cluster'))
    return hits

def one(vid, confirm=True):
    os.makedirs(PARTS, exist_ok=True)
    dest = os.path.join(PARTS, vid + '.json')
    dips, rec = existing_dips(vid)
    src = audio_path(vid)
    out = dict(vid=vid, src=src, new=[], e2=[], errors=[])
    if rec and rec.get('err') and not src:
        out['unscanned'] = rec.get('err'); json.dump(out, open(dest, 'w')); return out
    if src:
        t = time.time()
        y = mc_dip.decode(src)
        so = mc_dip.speech_only_runs(y, 0.0)
        new = [x for x in so if not mc_dip.overlaps(dips, x['t0'], x['t1'], pad=1)]
        # also keep ones that overlap only a much shorter duck (outro starts at a 7s duck) — if so is >= 2x the overlapping dip, treat as new extension
        kept = []
        for x in so:
            ov = [d for d in dips if d['t0'] - 1 < x['t1'] and d['t1'] + 1 > x['t0']]
            if not ov:
                kept.append(x)
            elif (x['t1'] - x['t0']) >= 2 * max(d['t1'] - d['t0'] for d in ov) and (x['t1'] - x['t0']) >= 20:
                x = dict(x, extends=[(d['t0'], d['t1']) for d in ov]); kept.append(x)
        for x in kept:
            if confirm:
                try:
                    a = ts.analyse(src, x['t0'], x['t1'], y=y, y_offset=0.0)
                    x['signals'] = a['scores']; x['signal_errors'] = a['errors']
                    if a['errors']:
                        out['errors'].append({**x, 'stage': 'signals', 'errors': a['errors']})
                    else:
                        c = ts.combined_score(a['scores'])
                        x['combined'] = c
                except Exception as e:
                    x['signal_errors'] = {'combined': f'{type(e).__name__}: {e}'}
                    out['errors'].append({**x, 'stage': 'combined', 'error': str(e)})
            out['new'].append(x)
        out['secs'] = round(time.time() - t, 1)
        out['dur'] = round(len(y) / mc_dip.SR, 1)
    # E2 clusters (always, cheap, no audio needed)
    if rec and not rec.get('err'):
        out['e2'] = e2_clusters(rec)
    json.dump(out, open(dest, 'w'))
    print(vid, 'new', len(out['new']), 'e2', len(out['e2']), 'err', len(out['errors']), flush=True)
    return out

def confirm_all():
    """Run ISS + STT + combined score on already-found acoustic candidates only (no whole-mix transcription)."""
    files = sorted(glob.glob(os.path.join(PARTS, '*.json')))
    for i, f in enumerate(files, 1):
        p = json.load(open(f)); new = p.get('new') or []
        todo = [x for x in new if 'combined' not in x and 'signals' not in x]
        if not todo:
            continue
        src = p.get('src') or audio_path(p['vid'])
        if not src or not os.path.exists(src):
            p.setdefault('errors', []).append(dict(stage='confirm', error='no local audio for STT/ISS'))
            json.dump(p, open(f, 'w')); continue
        # decode once per mix
        y = mc_dip.decode(src)
        for x in todo:
            try:
                a = ts.analyse(src, x['t0'], x['t1'], y=y, y_offset=0.0)
                x['signals'] = a['scores']; x['signal_errors'] = a['errors']
                if a['errors']:
                    p.setdefault('errors', []).append(dict(t0=x['t0'], t1=x['t1'], stage='signals', errors=a['errors']))
                else:
                    x['combined'] = ts.combined_score(a['scores'])
                    x['stt_text'] = (a['details'].get('stt_coherence') or {}).get('text', '')[:300]
                    x['iss_speech'] = (a['details'].get('classifier') or {}).get('speech_frac')
            except Exception as e:
                x['signal_errors'] = {'combined': f'{type(e).__name__}: {e}'}
                p.setdefault('errors', []).append(dict(t0=x['t0'], t1=x['t1'], stage='confirm', error=str(e)))
        json.dump(p, open(f, 'w'))
        print(f'confirm {p["vid"]} {i}/{len(files)} n={len(todo)}', flush=True)
    merge()

def merge():

    parts = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(PARTS, '*.json')))]
    new, odd, e2, errors = [], [], [], []
    for p in parts:
        for x in p.get('new') or []:
            rec = dict(vid=p['vid'], **x)
            new.append(rec)
            # odd: high combined or acoustic hit on a mix we didn't expect, or signal errors
            cm = (x.get('combined') or {}).get('prob')
            if x.get('signal_errors'): odd.append(dict(rec, why='signal_error'))
            elif cm is not None and cm >= 0.5 and x.get('kind') == 'speech_only':
                pass
            elif cm is not None and 0.2 <= cm < 0.5:
                odd.append(dict(rec, why='borderline_combined'))
        for x in p.get('e2') or []:
            e2.append(dict(vid=p['vid'], **x))
        errors.extend(p.get('errors') or [])
    passed = [x for x in new if (x.get('combined') or {}).get('pass_')]
    unconfirmed = [x for x in new if not (x.get('combined') or {}).get('pass_')]
    rep = dict(n_parts=len(parts), n_new_acoustic=len(new), n_combined_pass=len(passed),
               n_unconfirmed=len(unconfirmed), n_e2_clusters=len(e2), n_odd=len(odd),
               passed=passed, unconfirmed=unconfirmed, e2_clusters=e2, odd=odd, errors=errors)
    json.dump(rep, open(OUT, 'w'), indent=1)
    print('merge', {k: rep[k] for k in ('n_parts','n_new_acoustic','n_combined_pass','n_unconfirmed','n_e2_clusters','n_odd')})
    return rep

def main(args):
    os.makedirs(PARTS, exist_ok=True)
    if args and args[0] == 'merge':
        merge(); return
    if args and args[0] == 'confirm':
        confirm_all(); return
    V = M.vids()
    # prefer already-scanned + local first
    k, n = (int(args[0]), int(args[1])) if args else (0, 1)
    confirm = '--no-confirm' not in args
    for v in V[k::n]:
        dest = os.path.join(PARTS, v + '.json')
        if os.path.exists(dest): continue
        try: one(v, confirm=confirm)
        except Exception as e:
            print('ERR', v, e, flush=True)
            json.dump(dict(vid=v, new=[], e2=[], errors=[dict(error=str(e), tb=traceback.format_exc())]), open(dest, 'w'))
    merge()

if __name__ == '__main__':
    main(sys.argv[1:])
