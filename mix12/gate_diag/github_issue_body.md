## Mix 12 findings (2026-12-01)

Live default only: `simple_crossfader`, FADE=tail, BAND_EQ pack_v4 (`band_eq_v4_len_2026-11-29`). No research flags. Related: #53 (Daydreaming→Haven late in_bass).

### 1. v5 pack leaked into the first Mix 12 render-gate (~09:41–09:50)

`mix12/env12.sh` originally unset the research flags (`BAND_EQ_ADAPTIVE`, `LEN_PACK`, `NEVER_RIDE`, `LATE_HANDOFF`, …) but did **not** unset or pin `BAND_EQ_PACK`. With `BAND_EQ_ADAPTIVE` defaulting on in some parent shells, the first `jobs/render-mix12` gate ran `band_eq_v5_adaptive` (X1 `fader.inn.centre_rel`).

Fix now in `env12.sh` (locked, do not rely on unset alone):

- `unset BAND_EQ_PACK` (and the research flags)
- then `export BAND_EQ_PACK=/workspace/mixes/protrans/replica/band_eq/pack_v4`

`jobs/render-mix12b` (failed rc=2 at 10:00:46, 12/20 PASS) logged pack_v4 / `band_eq_v4_len_2026-11-29`. `src2/_bg_m12_dry_meta.json` is v4 `simple_crossfader`. Rollback remains: unset `BAND_EQ_PACK` only after the explicit v4 pin is also removed.

### 2. Late in_bass window #16 escaped `veto_windows.py` (LATE_BARS=2)

Plan window `6JmrdpH1B5M>J3oTRY7AdE4` `['lb', 128, None, 32, 32]` (Blur → Listen). Official `in_bass` on the dry meta: `kind=first`, `at=32.0` of `X=32`, `src_bar=48`, `cut_anchor=in_bass`. Same pattern as Haven (#53): first incoming bass lands at the end of the fade as the outgoing fader dumps.

**Why the veto missed it:** `classify()` called `source_bass_entry(lo, ib, ib+X)` in linear source-bar space (`ib=32`, `X=32` → first bass at src 48 → `at=16`, not late). The engine's `incoming_bass_in_blend` walks `full_map`, so an `lb` window that loops phrase 32–48 through the whole 32-bar fade places src 48 at **mix-relative bar 32**.

Fix: `mix12/veto_windows.py` now builds the same incoming map as `plan_search.windows()` (lb/ab loop the 16-bar phrase, then continue from `ib+16`) and uses `incoming_bass_in_blend`. Haven `['n',128,None,32,16]` still flags `first@14/16`. The #16 window is now banned. Rebuild counts: late_in_bass 1882 → 2030, banned windows 3835 → 3900 (341 → 343 pairs). Thresholds were not loosened (`LATE_BARS` still 2).

Audio of this blend: mix sum drops to about −29 dB in the last bar (incoming still in the pre-drop loop at about −29) then jumps to about −16.7 when bass arrives after the fade. Also `test_every_deck_on_its_planned_bar` lag 376 ms, corr 0.2. Real fail; must rewindow.

### 3. `test_outgoing_audio_tail_never_drops_abruptly` vs shipped Mix 11 v4

The same test logic was run on shipped `src2/mix11_d_meta.json` (`band_eq_v4_len_2026-11-29`, the v4 mix the listener loved except Haven). **6/24 blends would fail** with the same shape: pack_v4 phrase-exit 1-bar dump (rel 14–15 or 30–31, often fader to silence on the last bar of a 16-bar fade) and incoming a few dB shy of its level 4 bars after the blend (exemption needs `inn >= full+4 − 3 dB`):

| Mix 11 blend | kept rel | shy dB (full+4 − inn) |
|---|---|---|
| #0 PVa_LRlOqBE>GSzweUBnRYM | 30 | 3.7 |
| #3 GgG1Cd9zITE>2s3M6oX2lfo | 30, 31 | 5.3, 6.6 |
| #7 5196v8VY1LI>T3deOQPJ2H8 | 30, 31 | 4.0, 3.1 |
| #9 KDRPfuZfNYw>rpIpJQ7ujzc | 14, 15 | 5.7, 3.6 |
| #21 SqzxwPEa-DI>q_IuTV23x7Q | 14, 15 | 4.8, 4.3 |
| #23 5gFutO20uKA>VdyXzg3nxfU | 30, 31 | 4.7, 6.8 |

Haven's own tails (#6) were exempt (shy 0.8 / 1.2). Thresholds were not loosened.

Mix 12 v4 dry-meta tails, for comparison:

| Mix 12 blend | kept rel | shy dB | verdict |
|---|---|---|---|
| #2 HpfQ0bus688>3f-XOhfDhxk | 31 | 5.4 | same family as Mix 11; incoming is in; do not replace solely for this |
| #5 n1dOiesZS1g>AC3eEHeLd8A | 15 | 3.7 | same as Mix 11 #0; SoL intro still quiet; fader to silence is pack_v4; do not replace solely |
| #7 F1NCnCxyhqc>OYzCe1T_Gpg | 14, 15 | 3.9, 3.1 | same as Mix 11 #7; do not replace solely |
| #9 kKu3fIOTiHk>EpHrodtTiK0 | 14 | 7.5 | **real**: mix dips from about −16 to −24 for two bars, then incoming body at −15.2; waveform shows a hole |
| #16 6JmrdpH1B5M>J3oTRY7AdE4 | 30, 31 | 12.1, 11.1 | **real** late bass (above) |

### Other Mix 12 gate notes (not a test change)

- #1 `xENmcMSvZFI>HpfQ0bus688` `test_mixdown_beats_aligned_every_overlap_bar` lag −11 ms (corr 0.89) at mid-blend rel 16, plus mix-level `test_global_grid_no_drift` 14.4 / 12.4 ms. Per-bar xcorr of the rendered decks vs dry sources is 0 ms on the audible incoming (corr 0.94 at rel 16). Likely a 1 ms-over measurement, not an audible wreck. Not used as a repair-only reason.
- #12 `sObzaBqaBRQ>zGBn-IJ1isg` `test_no_bass_gap_in_overlaps` at rel 12, 2 bars (tails were exempt). Outgoing Remedy source bars 156–157 are 12+ dB under body (a fill); incoming White Lies is still intro (10–17 dB under body), so the source-breakdown exemption (both decks must dip vs their neighbours) does not fire. Real mid-blend lows hole; rewindow.

Repair is proceeding with same-pair next-best windows first for #9, #12, and #16 only. Full audio gate will be re-run after; phrase-exit tails that match Mix 11 are not loosened and are not replaced solely for the shy-of-full+4 measurement.
