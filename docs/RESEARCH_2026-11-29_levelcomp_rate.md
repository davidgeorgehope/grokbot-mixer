# Midnight Mixer Technique Research — 2026-11-29 (ET)

**Outcome: do not promote. `LEVEL_COMP` and `LEVEL_COMP_RATE` stay off by default. Loudness normalisation stays integrated −16 LUFS. The official pump check is unchanged.** `protrans/rules.json` and all engine defaults/thresholds are unchanged. Ridegate stays the default.

Official `v1` and official `v2` are **higher-is-better** similarity scores, not error metrics. The numbers below are `lcr_1129` minus `b1129_base` (`LEVEL_COMP=1` + `LEVEL_COMP_RATE=2.5` minus today's default). This wrap-up was written from leftover job outputs; the interrupted midnight routine was not rerun.

## 1. What was tested

Carry-over from `docs/RESEARCH_2026-11-27_levelcomp.md`: unrate-limited `LEVEL_COMP=1` failed must-pass `X1` on 10/33 pairs ("gain moves 4.6 dB within 1 beat") and did not beat official `v1`. Tonight's prototype, still off by default, is `LEVEL_COMP_RATE=2.5` (`src2/level_comp.py`): the same incoming-fader refill through a predicted summed-level V-dip, ramped in earlier so the pull cannot exceed 2.5 dB per beat (under the `X1` 3 dB-per-beat cap). Hooked through `mix_simple.py` and `recreate.apply_rules`. Temp rules only (`/tmp/rules_lcr_1129.json`). `rules.json` was never written.

Jobs via `jobs/runjob.sh`:

- `loudcal-1129` (`research_1129/loud_cal.py`, `done rc=0` at 12:01 AM ET) — read-only: do pros gain-stage by integrated loudness (what the engine does) or by the loudness of the loud sections? See section 5.
- `base-cohort-1129` (`research_1129/eval_base.sh`, `done rc=0` at 12:21 AM ET) — first default render. One race-failed row (`joe_syntax_hospital__00`) left this pass at 32 pairs.
- `lcr-cohort-1129` (`research_1129/eval_lcr.sh`, `done rc=0` at 12:47 AM ET) — like-for-like 33-pair cohort, same windows as the base, after repairing that row:
  - `b1129_base` — current rules (`LEVEL_COMP` unset)
  - `lcr_1129` — `LEVEL_COMP=1`, `LEVEL_COMP_RATE=2.5`
  Then `eval_tailexit.py` and official `v2` (`official_v2-place8c` via `protrans/research_1126/eval_v2.py`).

Three read-only probes ran on the default renders and did not change any flag or threshold: a pump-window harness audit (section 6), a two-deck correlation probe (section 7), and an offline `DRUM_PULL` fire check that was dropped before any cohort render (section 8).

## 2. Cohort results (33 pairs: 21 train / 12 held-out test)

CIs are 4000-draw mix-grouped bootstrap deltas vs `b1129_base` (same method as `promotion_judge.py`, seed 20261119). Train is only 2 mixes. **Higher is better.**

| Variant | `v1` Train | `v1` Held-Out | `v1` All | `official_v2` Train | `official_v2` Held-Out | `official_v2` All | Must-Pass (`eval_tailexit`) |
|---|---:|---:|---:|---:|---:|---:|---|
| `b1129_base` (default) | **34.17** | **33.91** | **34.07** | 33.93 | 30.38 | 32.63 | **29/33** (test 10/12, train 19/21: `L1:2`, `N1:2`, `X1:0`) |
| `LEVEL_COMP=1` + `RATE=2.5` (`lcr_1129`) | 34.14 (−0.02 [−0.038, −0.001]) | 33.89 (−0.02 [−0.16, +0.07]) | 34.05 (−0.02 [−0.09, +0.03]) | 34.42 (+0.50 [−0.0, +0.80]) | 31.68 (+1.30 [−0.13, +7.97]) | 33.42 (+0.79 [−0.04, +2.81]) | **29/33** (same four fails, `X1:0`) |

Windows (`pick.win`) were identical on all 33 pairs. Official `v1` changed on **10/33** pairs (3 up, 7 down, 23 unchanged). Official `v2` moved on 11/33.

Must-pass fails are the same four pairs on both arms: `hybrid_minds_ukf__10` `L1` (sum over 3.72 → 3.25 dB at bar 136; still a fail), `joe_syntax_hospital__08` `N1` (half-beat lag −139.32 ms), `netsky_hospital_classics__02` `N1` (lag −11.61 ms), `netsky_hospital_classics__23` `L1` (sum over 4.0 dB at bar 183). `X1` stayed 0. That is the one clear improvement over the 11-27 unrate-limited flag (then `X1:10`, must-pass 20/33). Median summed-lows dip 24.5 → 24.6 dB; banger-clash rate 0.1063 → 0.1004; Manabe collision 0.0369 → 0.036; continuity stayed 2.5468.

Official pump / hole hard checks were not re-run on `lcr_1129` after `/tmp/protrans_bench` was cleared at 3:19 AM ET, and `research_1129/hardcheck_lcr.json` was never written. On the default arm, official hard fails were unchanged from 11-27: 3/33 (`hybrid_minds_ukf__23` pump 5.1 dB, `__40` pump 5.0 dB, `pola_bryson_puzzlewood__00` lows dip 45.4 dB), from `hcinject_b1129_base.json` and `pump_window_b1129_base.json`.

### Official `v1` / `v2` movers (higher = better)

The two large official `v2` lifts are the same kind of one-pair artifact seen on 11-27, not a general win:

- `hybrid_minds_ukf__45` (train): official `v2` 41.74 → 52.54 (**+10.80**) while official `v1` fell 41.60 → 41.07 (−0.53). Drop that pair and train official `v2` is 33.54 → 33.51.
- `wilkinson_boomtown2026__33` (test): official `v1` stayed 24.43; official `v2` 19.23 → 35.39 (**+16.16**). The base official `v2` parts for this pair are `entry=0`, `gone=0`, `swap=0` (a failed match). Drop that pair and held-out official `v2` is 31.39 → 31.34. The entire held-out official `v2` mean lift is this one pair.

Largest official `v1` win: `netsky_hospital_classics__06` 17.66 → 18.06 (**+0.40**). Next: `hybrid_minds_ukf__10` `v1` +0.18, `v2` −0.22. Largest official `v1` loss after `__45`: `maduk_liquicity_lunar2025__05` 26.56 → 25.91 (**−0.65**, same on `v2`). Other moves were ±0.14 or smaller.

## 3. What actually changed in the render

`LEVEL_COMP_RATE` left windows alone and rewrote the incoming gain lane on the pairs where a predicted summed-level V-dip exceeded the trigger, ramping the refill so it could not step 4.6 dB in one beat. That is why `X1` stayed clean, unlike 11-27.

## 4. Recommendation

**Do not promote. Keep the `LEVEL_COMP` / `LEVEL_COMP_RATE` prototype, leave both off by default, do not write `rules.json`.**

- Official `v1` is not better (train CI sits entirely below zero, though the effect is tiny; held-out and overall CIs include 0).
- Official `v2` is not a clear win (every CI includes 0). The train and held-out mean lifts are one pair each, and those two pairs behave like the 11-27 artifacts (including a failed official `v2` match on Wilkinson that then flipped).
- Must-pass checks did not improve (still 29/33). `X1` is fixed relative to 11-27, which is enough to keep the rate-limited flag as a prototype, not enough to turn it on.
- the listener's ship-it rule (meaningfully better on dev+fresh, fewer hard fails, no new audible faults, in both engines) is not met. No default change, no rollback line needed.

## 5. Loudness calibration (`loudcal-1129`)

Read-only, 117 pro blends / 12 DJs with both sources on disk (quarantined mixes excluded). For each blend, the pro's relative deck gain (incoming p90 minus outgoing p90, `corpus_v2` `rise_tail.all`) is compared with what each loudness measure predicts. Lower residual spread = closer to what the pros do. "none" predicts 0 (equal levels). "integ" is integrated LUFS, which is what the engine uses when it gain-stages every track to −16 LUFS.

| Measure | residual SD | MAD | centred MAE | slope | SD 95% CI | paired abs-err minus integ [95% CI] |
|---|---:|---:|---:|---:|---|---|
| none (equal levels) | **5.21** | **1.37** | **2.85** | — | [2.86, 7.29] | — |
| integ (current) | 5.43 | 1.75 | 3.32 | 0.37 | [3.41, 7.38] | — |
| short-term p50 | 5.56 | 2.10 | 3.59 | 0.34 | [3.77, 7.32] | +0.262 [−0.05, +0.54] |
| short-term p75 | 5.53 | 2.18 | 3.53 | 0.31 | [3.57, 7.48] | +0.205 [+0.04, +0.41] |
| short-term p90 | 5.54 | 2.33 | 3.53 | 0.30 | [3.59, 7.49] | +0.202 [+0.05, +0.40] |
| short-term p95 | 5.55 | 2.30 | 3.50 | 0.30 | [3.58, 7.50] | +0.181 [+0.01, +0.41] |
| short-term max | 5.54 | 2.14 | 3.47 | 0.30 | [3.57, 7.50] | +0.146 [−0.05, +0.38] |
| momentary p95 | 5.54 | 2.13 | 3.48 | 0.29 | [3.59, 7.47] | +0.161 [+0.02, +0.35] |
| RMS p90 | 5.54 | 2.26 | 3.51 | 0.30 | [3.59, 7.48] | +0.189 [+0.03, +0.40] |

No section-loudness variant beat integrated, and several are significantly worse (paired CI entirely above 0). "none" is the tightest of all: pro relative deck gains already sit near equal (median bias −0.16 dB, MAD 1.37 dB) and only follow 37% of the integrated-loudness difference. **Leave the engine at integrated −16 LUFS. Do not switch to short-term, momentary, or RMS-of-loud-sections normalisation.**

## 6. Pump-window harness audit (`pump_window_b1129_base.json`)

The official pump check measures our summed-level V-dip over the planned blend `[start, end)`, while its pro p95 was calibrated over each pro's `[incoming entry, outgoing gone)` with the same −12 dB fader "on" rule. When our outgoing is already inaudible before the planned end, dips of the incoming track alone can count as pumping.

Re-measured on the 32 default renders then on disk (this audit ran at 12:17 AM ET, before `joe_syntax_hospital__00` was repaired). Official pump p95 is unchanged at 4.54 dB. Median our planned blend runs **5 bars** past outgoing gone (mean 5.6; `wilkinson_boomtown2026__33` runs 19 bars past).

| Window | Official fails | Notes |
|---|---:|---|
| planned `[start, end)` (official) | **2/32** | `hybrid_minds_ukf__23` 5.07 dB, `__40` 5.00 dB |
| pro-style `[entry, gone)` | **0/32** | those two fall to 2.64 and 4.11 dB, both under the p95 |

**Leave the official pump check and `hardcheck_calib.json` alone.** This is a window mismatch, not evidence to loosen a threshold by hand. A later pass can measure ours on the same `[entry, gone)` window the pro p95 used, then recalibrate that p95, and only then decide whether `__23` / `__40` are real pumping.

## 7. Correlation probe (`corr_probe.json`)

Per-bar Pearson correlation between the two rendered decks, 10 default metas, 158 bars, four bands. If `|rho|` is ~0, a signal-matched (correlation-aware) crossfade law has nothing to fix.

| Band | median ρ | p95 \|ρ\| | max \|ρ\| | median power-error vs incoherent sum (dB) |
|---|---:|---:|---:|---:|
| all | 0.000 | 0.045 | 0.095 | 0.000 |
| low (<150 Hz) | −0.018 | 0.257 | 0.376 | −0.002 |
| mid (150 Hz–2 kHz) | 0.001 | 0.092 | 0.184 | 0.003 |
| high (>2 kHz) | 0.000 | 0.015 | 0.021 | 0.000 |

`|rho|` is essentially zero in the full band and the top end. The low band is only modestly correlated, and the power of the sum is already within about 0.1 dB of an incoherent prediction on almost every bar. **Do not spend a cohort on a correlation-aware crossfade law.**

## 8. `DRUM_PULL` (dropped, not rendered)

`research_1129/dropped/drum_pull.py.txt` was set aside at 12:10 AM ET, before any cohort render. An offline fire check on the 8 default metas then available (`dp_fire_b1129_base.json`, 12:07 AM ET, before the base cohort finished) found 0 onsets and 0 pulls: 2 pairs already had the default high-band swap, and 6 had no incoming breakdown under outgoing drums. Not a candidate tonight.

## 9. What's next

1. Keep `LEVEL_COMP_RATE` as a prototype only. Do not turn it on without a result that is meaningfully better on official `v1` after dropping one-pair official `v2` match flips, on both a dev set and a fresh set, in both engines.
2. If the pump check is revisited, first align the measurement window with the pro calibration, then recompute the pro p95. Do not lower the current threshold by hand.
3. Loudness and correlation-aware crossfade are closed for now.
