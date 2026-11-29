# Deck separation diverges with clip width (2026-11-28)

**Status:** open upstream issue. Found while fixing the BAND_EQ bass-swap measure. It probably affects every
pro-derived feature built on `deck_levels` / `real_blend.gains` (rise_tail, bass_swap_bar, band knobs, overlap).

## What we saw
`protrans/replica/band_eq/wide_window.py` re-ran the corpus path (`corpus_v2_pipeline._real_blend_paths` ->
`diagnose_gap.band_gains`, per-band NNLS of the mix onto the two aligned source tracks) on the same 19 pro blends with a
60 s pre-mix-in clip instead of the corpus's 24 s. Same audio, same code, only the clip start moved.

- **The per-deck curves themselves change**, not just the measures read from them. john_b_RyhRkT6DQTQ__31: the
  outgoing bass agrees up to bar -8, then the 24 s clip has it at about 0 to +10 dB, while the 60 s clip has it 30 dB lower,
  coming back after the mix-in. Swap read -1.4 vs -40.5 bars.
- **Incoming energy before its mix-in.** sound_territory_p5JM5r2J8r0__09: the 60 s clip gives the incoming deck
  -5 to -10 dB of bass 25 to 45 bars before the listed mix-in. The 24 s clip (which starts 17 bars before the mix-in)
  shows it at -40 dB. The DJ is unlikely to have had the incoming track up for a minute and then pulled it.
- mrmommusic_nodB5gqt_mU__50: the handoff reads 3.4 vs 13.5 bars before the mix-in.
  Both outgoing curves are jagged (-60 to 0 dB swings) in the extra early bars.

Plots are in `deliver/research/band_eq_handcheck/` (per-blend band levels). Numbers:
`protrans/replica/band_eq/stability_v3.json` (before the filter) and `quality_v3.json` (after it).

## Likely causes (not yet verified)
1. **Alignment is one global lag per source** (`version_match.locate_in` + `refine_lag`). A longer clip includes material
   far from the blend, where tempo drift or an edit / version difference makes the single lag wrong. NNLS then explains
   mix energy with whichever deck correlates, so the gains leak.
2. **The source window for the incoming deck is placed before its real start** in wide clips (`place_source` pads or
   reads intro audio that is not in the mix at that point). A silent or near-silent intro region can soak up energy from
   the outgoing track or from the previous transition.
3. **The clip can contain a third track** (the previous transition into the outgoing track), which a two-deck NNLS
   must assign to A or B.

## What we did for BAND_EQ (workaround, not a fix)
`band_eq.quality(dl)` gates the training rows:
- fader cross and bass handoff must both be observed, with at least 3 dB contrast on each side;
- no incoming ghost (at full, gone, then back before its final arrival);
- the outgoing must not come back on top after the fader cross;
- the solo stretches must be flat (median bar-to-bar change of 3 dB or less).

597 of the 1,016 kept transitions pass. The filter costs some DJs much more than others (John B 2/19, KushSessions 49%),
so it shifts the training mix. See the survival table in `quality_v3.json`.

## Suggested fix (separate job)
- Fit alignment per short window (piecewise lag, or a lag track), and gate each deck's gain to zero outside the region
  where its source is actually placed.
- Model a third "other" deck (the previous track) in wide clips, or keep clips strictly inside the two tracks' overlap.
- Store the NNLS residual per bar in `deck_levels`, so downstream code can weight bars by fit quality instead of guessing
  from curve shape.
- Re-check rise_tail / overlap_bars / bass_swap_bar on the 19-pair sample after the fix. These were all derived from the
  same gains.


## 2026-11-29 adaptive separator test (issue #27)

Prototype: `protrans/deck_sep.py`. Piecewise lag (mid-band xcorr + a short center-hop refine),
STFT complex Wiener / reference cancellation, deck gating, and a per-bar `residual_frac`.
Wired into `_real_blend_paths` / `real_blend.check_row`. **Default stays `DECK_SEP=ls`**
(the original global-lag magnitude NNLS). Opt in with `DECK_SEP=adaptive`. Rollback:
`DECK_SEP=ls` or `DECK_SEP_OFF=1`. Do not flip the default until a full corpus rebuild of
EQ / fader / vocal features is re-checked — a few 19-pair blends are still unstable.

Same 19 blends, same 24 s vs 60 s pre-mix-in clips (results in
`protrans/replica/band_eq/deck_sep_adaptive_1129.json`):

| method | bass both measured | bass within 2 bars | bass max abs diff | fader max abs diff | quality both-ok |
|---|---:|---:|---:|---:|---:|
| ls (current) | 13 | 11 | 39.1 | 15.9 | 4 / 19 |
| lag_nnls (piecewise lag only) | 14 | 11 | 39.1 | 15.9 | 5 / 19 |
| adaptive (Wiener + lag + gate) | 17 | 14 | 8.1 | 8.1 | 7 / 19 |

The poster-child faults moved a lot: john_b_31 bass −1.4 vs −40.5 became −12.4 vs −8.5
(3.9 bars); mrmommusic_50 11.1 / 10.1 became 1.1; sound_territory_09's "stable" +24.5
incoming bass (the early ghost) landed at +0.6 with adaptive. Piecewise lag alone did
not fix john_b_31 — the gate and complex Wiener did the work. Remaining misses:
liquiddnbftw_23 (8.1 bars), kushsessions_44 bass (2.9), john_b_06 still unusable on
the wide clip. Unit tests: `protrans/tests/test_deck_sep.py`.
