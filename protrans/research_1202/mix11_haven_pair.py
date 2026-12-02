"""Mix 11 blend 6 (Fred V - Daydreaming -> Etherwood - Haven, the listener ear fault #53): live default window vs the
BASS_ENTRY_SHIFT window, rendered on the live default engine (BAND_EQ pack_v4 + in-bass cut). No pro clip exists for this
pair, so: hardcheck, 90 Hz lows-hole, spectral collision/continuity, in_bass, deck-vs-deck per-bar drum lag, both-full-lows
bars, sum level vs pre. Writes mix11_haven_pair_1202.json and keeps the two snippet mp3s in /tmp/research_1202/ for A/B."""
import json, os, sys, shutil
sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans', '/workspace/mixes/src2']
import numpy as np
import paths, recreate, hardcheck as HC, blend_diag as BD, blend_bench as BB, lows_hole as LH, sections as SEC
import bass_entry_shift as S
from engine import BS
os.chdir(paths.SRC2)
A, B = 'MoYkYkoeb84', '5196v8VY1LI'
W0 = ['n', 128, None, 32, 16]
OUTD = '/tmp/research_1202'; os.makedirs(OUTD, exist_ok=True)
BB.SCR = OUTD
rules = recreate.load_rules(); rules['HARD_FALLBACK'] = 0
env = recreate.apply_rules(rules); os.environ.update(env)
for k in ('BAND_EQ_PICK', 'RIDEGATE_WIN', 'BASS_ENTRY_SHIFT'): os.environ.pop(k, None)
W1, info = S.shift(SEC.get(A), SEC.get(B), W0, A, B)
print('shift', info)
res = dict(shift=info, arms={})
for nm, w in (('live', W0), ('shift', W1)):
    os.environ['RIDEGATE_WIN'] = json.dumps(w)
    c = dict(fam='ridegate_live', win=w, env=env)
    dk, meta = BB.render(c, A, B, f'h6_{nm}')
    mp = f'{OUTD}/h6_{nm}_meta.json'; json.dump(meta, open(mp, 'w'), default=str)
    hc = HC.check(mp); t = meta['trans'][0]
    s0, ya, yb = BD.crop_decks(meta, 0); n = int(round(len(ya) / BS))
    s, e = max(0, int(float(t['start_bar']) - s0)), min(n, int(float(t['end_bar']) - s0))
    hole = LH.measure_sumlo(ya, yb, n, BS, s, e)
    import spectral_score as SS
    sp, _, _, _ = SS.score_mix_transition(meta, 0)
    beat = 60 / 174.0
    loud = list(range(s, e))
    offs = BD.bar_offsets(ya, yb, loud, BS, beat, win_bars=1, prefer_interior=True)
    la = BD.band_bar_db(ya, n, BS); lb = BD.band_bar_db(yb, n, BS)
    res['arms'][nm] = dict(win=w, in_bass=(t.get('band_eq') or {}).get('in_bass'),
                           hc={k: hc.get(k) for k in ('hard_fail', 'beat_clash', 'bass_hole', 'pumping', 'pump_db', 'lows_dip_db')},
                           lows_hole=hole['lows_hole'], lows_hole_flag=bool(hole['lows_hole_flag']),
                           Scol=sp.get('Scol'), Scty=sp.get('Scty'), banger_clash_rate=sp.get('banger_clash_rate'),
                           drum_lag_ms_per_bar=[None if not np.isfinite(x) else round(float(x), 1) for x in offs],
                           deckA_db=[round(float(x), 1) for x in la[s:e]], deckB_db=[round(float(x), 1) for x in lb[s:e]],
                           blend_start_in_snippet_s=round(s * BS / 44100, 2), blend_end_in_snippet_s=round(e * BS / 44100, 2),
                           snippet=f'{OUTD}/h6_{nm}.mp3')
    print(nm, json.dumps({k: v for k, v in res['arms'][nm].items() if k not in ('deckA_db', 'deckB_db')}, default=str), flush=True)
json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mix11_haven_pair_1202.json'), 'w'), indent=1, default=str)
