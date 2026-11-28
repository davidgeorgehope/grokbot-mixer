#!/usr/bin/env python3
"""Review pack for quarantined pro mixes: per mix a 25 s clip around its worst alert and a PNG (whole-mix alert timeline + 6-minute level curve around the burst).
Cause is NOT guessed. Writes deliver/protrans/quarantine_review_2026-11-28/<n>_<video_id>.{mp3,png} and the list in docs/PRO_QUARANTINE_REVIEW_2026-11-28.md (called by quarantine_review.py build)."""
import os, sys, json, glob, subprocess, tempfile, shutil
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(H); sys.path.insert(0, H)
import mc_dip, pro_anomaly, mc_dip_corpus as M
OUT = os.path.join(ROOT, 'deliver', 'protrans', 'quarantine_review_2026-11-28'); DOC = os.path.join(ROOT, 'docs', 'PRO_QUARANTINE_REVIEW_2026-11-28.md')
def audio(vid):
    p = os.path.join(M.LOCAL, vid + '.m4a')
    if vid in M.EXTRA and os.path.exists(M.EXTRA[vid]): return p if os.path.exists(p) else M.EXTRA[vid], None
    if os.path.exists(p): return p, None
    tmp = tempfile.mkdtemp(prefix='qr_', dir='/workspace/mixes/mc')
    subprocess.run(['yt-dlp', '-q', '-f', 'bestaudio[ext=m4a]/bestaudio', '-o', os.path.join(tmp, vid + '.%(ext)s'), 'https://www.youtube.com/watch?v=' + vid], capture_output=True)
    f = glob.glob(os.path.join(tmp, vid + '.*')); return (f[0] if f else None), tmp
def main():
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    q = json.load(open(os.path.join(H, 'results', 'quarantine.json'))); mixes = json.load(open(mc_dip.OUT))['mixes']; os.makedirs(OUT, exist_ok=True); rows = []
    for n, (vid, s) in enumerate(sorted(q['quarantined'].items(), key=lambda kv: -kv[1].get('density', 0)), 1):
        rec = mixes[vid]; ev, _ = pro_anomaly.clean(rec); p, tmp = audio(vid)
        if not p: rows.append((n, vid, s, None)); continue
        stem0 = vid
        ts = sorted(e['t'] for e in ev); best = max(ts, key=lambda t: sum(1 for u in ts if t <= u < t + 300)); mid = best + 150
        mid = min(max(mid, 180), max(180, rec['dur'] - 180)); t0 = max(0, mid - 180)
        y = mc_dip.decode(p, t0, t0 + 360); L = mc_dip.level_db(y)
        w = max(e['mag'] if e['check'] != 'E2' else 0 for e in ev if t0 <= e['t'] <= t0 + 360) if any(t0 <= e['t'] <= t0 + 360 for e in ev) else 0
        worst = max((e for e in ev if t0 <= e['t'] <= t0 + 360), key=lambda e: abs(e['mag']), default=dict(t=mid))
        c0 = max(0, worst['t'] - 12); stem = vid
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(c0), '-t', '25', '-i', p, '-ac', '2', '-b:a', '96k', os.path.join(OUT, stem + '.mp3')], check=True)
        fig, ax = plt.subplots(2, 1, figsize=(11, 6.5)); col = {'E1': 'tab:red', 'E2': 'k', 'E4': 'tab:orange'}
        for e in ev: ax[0].axvline(e['t'] / 60, color=col[e['check']], alpha=0.5, lw=0.8)
        ax[0].set_xlim(0, rec['dur'] / 60); ax[0].set_yticks([]); ax[0].set_xlabel('minutes into the mix'); ax[0].set_title(f"#{n} {vid}: {len(ev)} alerts in {s['hours']:.2f} h = {s['density']:.1f}/h (fence {q['fence_density']}/h; median {q['median_density']}/h), burst {s['burst']} in 5 min   red E1  black E2  orange E4")
        ax[1].plot(t0 + np.arange(len(L)), L, lw=0.8); ax[1].axvspan(c0, c0 + 25, color='g', alpha=0.2, label='clip (25 s)')
        for e in ev:
            if t0 <= e['t'] <= t0 + 360: ax[1].axvline(e['t'], color=col[e['check']], alpha=0.5, lw=0.8)
        ax[1].set_ylabel('1 s level, dBFS'); ax[1].set_xlabel('seconds into the mix'); ax[1].legend(loc='lower right'); fig.tight_layout(); fig.savefig(os.path.join(OUT, stem + '.png'), dpi=90); plt.close(fig)
        rows.append((n, vid, s, dict(clip=stem + '.mp3', png=stem + '.png', at=round(c0, 1)))); 
        if tmp: shutil.rmtree(tmp, True)
    L = ['# Pro mixes quarantined whole (anomaly review list, 2026-11-28)', '',
         'Rule (data-driven, `protrans/pro_anomaly.py`): level alerts E1/E2/E4 per clean hour (MC-dip time removed) or most alerts in any 5 minutes, above the Tukey far-outlier fence '
         f"(max of the pro p95 and Q3+3*IQR) of all {q['n_mixes']} scanned pro mixes. Density fence {q['fence_density']} /h (median {q['median_density']}, p95 {q['p95_density']}); burst fence {q['fence_burst']} alerts / 5 min.",
         '**Cause not guessed.** Each mix is out of calibration and training until the listener has looked at it.', '',
         f"E2 alerts count only when >= 10 dB under the E2 line (< {q.get('e2_floor_lufs')} LUFS): 46% of all pro E2 events sit within 3 dB of -35 LUFS (quiet passages rippling around the line), so an E2-heavy but shallow mix is not an anomaly (the listener 11:13: Dq1euyltNBs, a quiet melodic breakdown, was exactly that and is reinstated).", '',
         '| # | mix (YouTube id) | verdict | alerts | per hour | worst 5-min burst | E1 / E2(deep) / E4 | clip + PNG |', '|---|---|---|---|---|---|---|---|']
    for n, vid, s, f in rows:
        vd = (s.get('verdict') or 'PENDING the listener').replace('excluded', 'EXCLUDED (the listener 11:13)'); vd += ' ' + (s.get('note') or '') if s.get('verdict') else ''
        L.append(f"| {n} | `{vid}` | {vd} | {s['n']} | {s['density']:.1f} | {s['burst']} | {s['by_check']['E1']} / {s['by_check']['E2']} / {s['by_check']['E4']} | " + (f"`deliver/protrans/quarantine_review_2026-11-28/{f['clip']}`" + (f" (25 s from {f['at']:.0f} s)" if f['at'] is not None else '') + f", `{f['png']}`" if f else 'source audio unavailable') + ' |')
    if q.get('reinstated'):
        L += ['', '## Reinstated (back in calibration and training)', '']
        import json as _json
        try:
            verdicts = _json.load(open(pro_anomaly.VERDICTS))
        except Exception:
            verdicts = {}
        for v, s in q['reinstated'].items():
            vd = verdicts.get(v) or {}
            wins = vd.get('exclude_windows') or []
            wtxt = '; '.join(f"{w['t0']:.1f}-{w['t1']:.1f}s ({w.get('kind','window')})" for w in wins)
            extra = (f' Exclude only: {wtxt}.' if wtxt else '')
            L.append(f"- `{v}`: {vd.get('note') or s.get('note')} (by {vd.get('by') or 'verdict'}.{extra} Detector flagged the mix: {s.get('detector_flagged')}; alerts/h {s.get('density', 0):.1f} vs fence {q['fence_density']})")
            if vd.get('why_mc_dip_missed'):
                L.append(f"  - Why the MC-dip detector missed it: {vd['why_mc_dip_missed']}")
            if v == 'zYANUM_lubI':
                L.append('  - Clips: `deliver/protrans/quarantine_review_2026-11-28/zYANUM_lubI.mp3` (25 s from 8609 s, the burst the listener heard) and `zYANUM_lubI_speech_only.mp3` (the full 8582.9-8652.6 s outro).')
    open(DOC, 'w').write('\n'.join(L) + '\n')
if __name__ == '__main__': main()
