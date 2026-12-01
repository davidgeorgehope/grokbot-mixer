#!/usr/bin/env python3
"""Blind A/B for BAND_EQ_LEN_PACK=1 vs live default (pack_v4 + in-bass).
Renders the same window twice, measures bar-by-bar band/RMS difference,
picks the clearest audible pair, writes plain A/B MP3s + a private key.
"""
from __future__ import annotations
import json, os, sys, random, subprocess, shutil
from pathlib import Path
import numpy as np

sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans']
import measure_sx_1128 as SX
M = SX.M

PACK_V3 = '/workspace/mixes/protrans/replica/band_eq/pack'
MEAS = '/workspace/mixes/protrans/research_1130/eval_lenpack/measure_dev27_d_base.json'
OUTD = '/workspace/mixes/deliver/ab'
KEY = '/workspace/private/lenpack_2026-11-30_key.json'
SCRATCH = '/tmp/lenpack_ab_1130'
CANDIDATES = [
    'liquiddnbftw_m6m836_Ic7M__03',   # lenpack added hard fail + hole (tradeoff)
    'alpha_rhythm_u3OiUhgnfkE__04',    # lenpack fixed pump + hard fail
    'sirenity_ofcHup56lME__14',        # backup: hole fixed, large bass-stem delta
]

# audibility: a listener-hearable step on a band in A/B
AUDIBLE_DB = 2.0
MIN_AUDIBLE_BARS = 3
CLEAR_DB = 3.0


def mmss(s):
    s = float(s)
    return f'{int(s // 60)}:{s % 60:04.1f}'


def bands_per_bar(y, sr, bar):
    """Per-bar full RMS + low <150 / mid 150-2k / high >2k, in dB."""
    m = y.mean(1) if y.ndim > 1 else y
    n = int(round(bar * sr))
    k = len(m) // n
    F = np.fft.rfftfreq(n, 1 / sr)
    out = []
    win = np.hanning(n)
    for i in range(k):
        sl = m[i * n:(i + 1) * n]
        rms = 10 * np.log10(np.mean(sl ** 2) + 1e-12)
        X = np.abs(np.fft.rfft(sl * win)) ** 2
        lo = 10 * np.log10(X[F < 150].sum() + 1e-12)
        mid = 10 * np.log10(X[(F >= 150) & (F < 2000)].sum() + 1e-12)
        hi = 10 * np.log10(X[F >= 2000].sum() + 1e-12)
        out.append((rms, lo, mid, hi))
    return np.array(out)


def measure_diff(ya, yb, sr, bar, sn):
    nmin = min(len(ya), len(yb))
    ya, yb = ya[:nmin], yb[:nmin]
    A, B = bands_per_bar(ya, sr, bar), bands_per_bar(yb, sr, bar)
    n = min(len(A), len(B))
    k0 = max(0, int(sn['start'] - sn['s0']))
    k1 = min(n, int(sn['end'] - sn['s0']))
    D = B[:n] - A[:n]
    blend = D[k0:k1]
    names = ('rms', 'low', 'mid', 'high')
    stats = dict(blend_bars=int(k1 - k0), k0=k0, k1=k1)
    for j, nm in enumerate(names):
        d = np.abs(blend[:, j])
        stats[f'{nm}_absdiff_db_per_bar'] = [round(float(x), 2) for x in d]
        stats[f'{nm}_signed_db_per_bar'] = [round(float(x), 2) for x in blend[:, j]]
        stats[f'{nm}_max_db'] = round(float(d.max() if len(d) else 0), 2)
        stats[f'{nm}_mean_db'] = round(float(d.mean() if len(d) else 0), 2)
        stats[f'{nm}_bars_ge_2db'] = int((d >= 2.0).sum())
        stats[f'{nm}_bars_ge_3db'] = int((d >= 3.0).sum())
    # how many unique blend bars are audible on any band
    any2 = int((np.abs(blend[:, 1:]) >= 2.0).any(axis=1).sum())
    any3 = int((np.abs(blend[:, 1:]) >= 3.0).any(axis=1).sum())
    stats['any_band_bars_ge_2db'] = any2
    stats['any_band_bars_ge_3db'] = any3
    # fraction of the blend with a hearable band step
    stats['blend_frac_ge_2db'] = round(any2 / max(1, k1 - k0), 3)
    return stats


def render_arm(p, win, use_lenpack, tag):
    import paths, recreate, blend_bench as BB
    import soundfile as sf
    os.chdir(paths.SRC2)
    BB.SCR = SCRATCH
    os.makedirs(BB.SCR, exist_ok=True)
    os.environ['RIDEGATE_WIN'] = json.dumps(list(win))
    for k in ('BAND_EQ_PICK', 'BAND_EQ_PACK', 'BAND_EQ_LEN_PACK',
              'BAND_EQ_ADAPTIVE', 'BAND_EQ_NEVER_RIDE', 'JOINT_PICKER', 'JOINT_V24LB'):
        os.environ.pop(k, None)
    rules = recreate.load_rules()
    rules.update({'BAND_EQ': 1, 'BAND_EQ_ADAPTIVE': 0, 'HARD_FALLBACK': 0, 'BAND_EQ_LEN_PACK': int(use_lenpack)})
    env = dict(recreate.apply_rules(rules))
    if use_lenpack:
        env['BAND_EQ_PACK'] = PACK_V3
        os.environ['BAND_EQ_PACK'] = PACK_V3
    else:
        env.pop('BAND_EQ_PACK', None)
        os.environ.pop('BAND_EQ_PACK', None)
    c = dict(fam='ridegate_live', win=win, env=env)
    dk, meta = BB.render(c, p['a']['yt'], p['b']['yt'], tag)
    y, sr = sf.read(f'{BB.SCR}/{tag}_master.wav')
    beq = (meta['trans'][0].get('band_eq') or {})
    return dict(y=y, sr=sr, snip=c['snip'], bar=meta['bar_sec'], meta=meta,
                pack=beq.get('pack') or env.get('BAND_EQ_PACK') or 'pack_v4_default',
                in_bass=beq.get('in_bass'))


def cleanup_tag(tag):
    for ext in ('.mp3', '_master.wav', '_raw.wav', '_plan.json', '_dry_meta.json', '_meta.json'):
        try:
            os.remove(f'{SCRATCH}/{tag}{ext}')
        except OSError:
            pass


def parse_title(t):
    """Titles are already 'Artist - Track'."""
    t = t.strip()
    if ' - ' in t:
        artist, title = t.split(' - ', 1)
        return artist.strip(), title.strip()
    return '', t


def main():
    os.makedirs(SCRATCH, exist_ok=True)
    os.makedirs(OUTD, exist_ok=True)
    os.makedirs(os.path.dirname(KEY), exist_ok=True)
    import st_pin
    os.environ['PROTRANS_SRC2'] = st_pin.ensure_shadow()
    import paths
    if paths.SRC2 not in sys.path:
        sys.path.insert(0, paths.SRC2)
    import blend_bench as BB  # noqa: F401
    meas = json.load(open(MEAS))
    wanted = CANDIDATES[:2]  # measure the two flagged pairs first
    results = {}
    for pid in wanted:
        p = next(x for x in M.DEV_PAIRS if x['id'] == pid)
        win = meas['picks'][pid]['win']
        print(f'RENDER {pid} win={win}', flush=True)
        arms = {}
        for name, use in (('default', False), ('lenpack', True)):
            tag = f'lpab_{pid}_{name}'
            print(f'  arm {name} ...', flush=True)
            arms[name] = render_arm(p, win, use, tag)
            print(f'    sr={arms[name]["sr"]} n={len(arms[name]["y"])} bar={arms[name]["bar"]:.4f} pack={arms[name]["pack"]} snip={arms[name]["snip"]}', flush=True)
        assert arms['default']['snip'] == arms['lenpack']['snip'], f'windows differ for {pid}'
        assert abs(arms['default']['bar'] - arms['lenpack']['bar']) < 1e-6
        sn = arms['default']['snip']
        bar = arms['default']['bar']
        sr = arms['default']['sr']
        diff = measure_diff(arms['default']['y'], arms['lenpack']['y'], sr, bar, sn)
        print('  DIFF', json.dumps({k: v for k, v in diff.items() if 'per_bar' not in k}), flush=True)
        results[pid] = dict(p=p, win=win, arms=arms, diff=diff, sn=sn, bar=bar, sr=sr)
        # keep audio in memory; drop wavs now to save disk (re-export from memory)
        cleanup_tag(f'lpab_{pid}_default')
        cleanup_tag(f'lpab_{pid}_lenpack')

    # Decision: prefer the tradeoff pair if clearly audible; else the clearest of the two.
    def clearly_audible(d):
        return (d['any_band_bars_ge_3db'] >= MIN_AUDIBLE_BARS
                or (d['any_band_bars_ge_2db'] >= 6 and d['blend_frac_ge_2db'] >= 0.3)
                or max(d['low_max_db'], d['mid_max_db'], d['high_max_db']) >= 6.0)

    def clarity_score(d):
        return (d['any_band_bars_ge_3db'] * 3
                + d['any_band_bars_ge_2db']
                + d['low_max_db'] + d['mid_max_db'] + d['high_max_db']
                + 4 * d['blend_frac_ge_2db'] * d['blend_bars'])

    trade = 'liquiddnbftw_m6m836_Ic7M__03'
    pick = None
    reason = ''
    if trade in results and clearly_audible(results[trade]['diff']):
        pick = trade
        reason = 'tradeoff pair (lenpack added hard fail/hole) is clearly audible across the blend'
    else:
        ranked = sorted(results, key=lambda i: clarity_score(results[i]['diff']), reverse=True)
        best = ranked[0]
        if clearly_audible(results[best]['diff']):
            pick = best
            reason = f'clearest of the two flagged pairs ({best}); tradeoff pair not clearly audible' if best != trade else 'clearest flagged pair'
        else:
            pick = None
            reason = 'neither flagged pair is clearly audible; need backup'

    if pick is None:
        # render backup
        pid = CANDIDATES[2]
        p = next(x for x in M.DEV_PAIRS if x['id'] == pid)
        win = meas['picks'][pid]['win']
        print(f'BACKUP RENDER {pid} win={win}', flush=True)
        arms = {}
        for name, use in (('default', False), ('lenpack', True)):
            tag = f'lpab_{pid}_{name}'
            print(f'  arm {name} ...', flush=True)
            arms[name] = render_arm(p, win, use, tag)
        assert arms['default']['snip'] == arms['lenpack']['snip']
        sn = arms['default']['snip']
        bar = arms['default']['bar']
        sr = arms['default']['sr']
        diff = measure_diff(arms['default']['y'], arms['lenpack']['y'], sr, bar, sn)
        print('  DIFF', json.dumps({k: v for k, v in diff.items() if 'per_bar' not in k}), flush=True)
        results[pid] = dict(p=p, win=win, arms=arms, diff=diff, sn=sn, bar=bar, sr=sr)
        cleanup_tag(f'lpab_{pid}_default')
        cleanup_tag(f'lpab_{pid}_lenpack')
        if not clearly_audible(diff):
            # still pick the globally clearest rather than delivering near-identical clips
            ranked = sorted(results, key=lambda i: clarity_score(results[i]['diff']), reverse=True)
            pick = ranked[0]
            reason = f'backup and flagged pairs measured; delivering clearest ({pick})'
        else:
            pick = pid
            reason = 'flagged pairs not clearly audible; backup pair is clearly audible (hole-fixed, large bass delta)'

    r = results[pick]
    d = r['diff']
    if d['any_band_bars_ge_2db'] < MIN_AUDIBLE_BARS and max(d['low_max_db'], d['mid_max_db'], d['high_max_db']) < 3.0:
        raise SystemExit(f'A and B are too close even on the best pair {pick}: { {k:d[k] for k in d if "per_bar" not in k} }')

    # export clip: 8 bars before blend start to 8 bars after blend end
    sn, bar, sr = r['sn'], r['bar'], r['sr']
    t_bs = (sn['start'] - sn['s0']) * bar
    t_be = (sn['end'] - sn['s0']) * bar
    c0 = max(0.0, t_bs - 8 * bar)
    c1 = min(len(r['arms']['default']['y']) / sr, t_be + 8 * bar)

    lab = ['default', 'lenpack']
    random.SystemRandom().shuffle(lab)
    import soundfile as sf
    files = {}
    for L, arm in zip(('A', 'B'), lab):
        y = r['arms'][arm]['y'][int(c0 * sr):int(c1 * sr)]
        wav = f'{SCRATCH}/export_{L}.wav'
        sf.write(wav, y, sr)
        mp3 = f'{OUTD}/lenpack_2026-11-30_{L}.mp3'
        subprocess.run([
            'ffmpeg', '-y', '-loglevel', 'error', '-i', wav,
            '-map_metadata', '-1', '-vn', '-ar', '44100', '-ac', '2',
            '-c:a', 'libmp3lame', '-b:a', '256k',
            '-id3v2_version', '0',
            mp3,
        ], check=True)
        os.remove(wav)
        files[L] = mp3
        print(f'WROTE {mp3} size={os.path.getsize(mp3)}', flush=True)

    p = r['p']
    a_art, a_ttl = parse_title(p['a']['title'])
    b_art, b_ttl = parse_title(p['b']['title'])
    # drop in-memory audio before writing key
    all_meas = {pid: {k: v[k] if k != 'arms' else {n: dict(pack=v['arms'][n]['pack'], in_bass=v['arms'][n]['in_bass'], snip=v['arms'][n]['snip'], bar=v['arms'][n]['bar']) for n in v['arms']} for k in ('win', 'diff', 'sn', 'bar', 'sr', 'arms')} for pid, v in results.items()}

    key = dict(
        date='2026-11-30',
        comparison='BAND_EQ_LEN_PACK=1 (v3 pack on this 16-bar blend) vs live default (BAND_EQ pack_v4 + incoming-bass)',
        engine='dev27 default (ridegate_live)',
        pair_id=pick,
        track_out=dict(artist=a_art, title=a_ttl, full=p['a']['title'], yt=p['a']['yt']),
        track_in=dict(artist=b_art, title=b_ttl, full=p['b']['title'], yt=p['b']['yt']),
        win=r['win'],
        blend_start_in_clip=mmss(t_bs - c0),
        blend_end_in_clip=mmss(t_be - c0),
        clip_len=mmss(c1 - c0),
        clip_sec=round(c1 - c0, 2),
        key={L: arm for L, arm in zip(('A', 'B'), lab)},
        # default = live pack_v4+in-bass; lenpack = v3 16-bar pack
        A=lab[0],
        B=lab[1],
        files=files,
        measured_audio_difference=d,
        pick_reason=reason,
        candidates_measured={pid: {k: results[pid]['diff'][k] for k in results[pid]['diff'] if 'per_bar' not in k} for pid in results},
        packs={name: r['arms'][name]['pack'] for name in ('default', 'lenpack')},
        in_bass={name: r['arms'][name]['in_bass'] for name in ('default', 'lenpack')},
    )
    Path(KEY).write_text(json.dumps(key, indent=2, default=str))
    print('KEY', KEY, flush=True)
    print('PICK', pick, 'reason=', reason, 'assignment=', {L: arm for L, arm in zip(('A', 'B'), lab)}, flush=True)

    # final cleanup of scratch audio
    if os.path.isdir(SCRATCH):
        for fn in os.listdir(SCRATCH):
            fp = os.path.join(SCRATCH, fn)
            try:
                if os.path.isdir(fp):
                    shutil.rmtree(fp, ignore_errors=True)
                else:
                    os.remove(fp)
            except OSError:
                pass
    # also wipe any leftover protrans_bench tags we might have created if SCRATCH was redirected
    for pat_root in (SCRATCH, '/tmp/protrans_bench'):
        if not os.path.isdir(pat_root):
            continue
        for fn in os.listdir(pat_root):
            if fn.startswith('lpab_') or fn.startswith('export_'):
                try:
                    os.remove(os.path.join(pat_root, fn))
                except OSError:
                    pass
    print('DONE', flush=True)


if __name__ == '__main__':
    main()
