# Pro mixes: MC dips excluded, anomalies quarantined, pro pass rates re-run (2026-11-28)

Scanned 167 of 172 pro mixes (5 could not be scanned: 3eaok3XEKQA, 9jyBJYxpy4s, m5J1HWZ4csU, pWetjED0C7s, xPGKuWiPWLA). MC dips found: 309 in 107 mixes.

## Corpus transitions dropped (blend window = t_b +-40 s; MC dip +5 s pad)

| source | total | MC dip | quarantined mix | unscanned | kept |
|---|---|---|---|---|---|
| accepted | 1339 | 26 | 13 | 50 | 1250 |
| legacy_33 | 33 | 2 | 5 | 3 | 23 |
| admitted | 33 | 2 | 5 | 3 | 23 |

Exclusions are built INACTIVE (`results/mc_excluded.json` active=false) so no run in flight changes inputs. Switch on with `python3 protrans/pro_exclusions.py activate` when dl-eval-1128 is done.

## Quarantined whole

Rule: alerts per clean hour or per 5 minutes above max(pro p95, Q3+3*IQR) of the pro mixes. Density fence 60.47/h (median 15.88, p95 45.8), burst fence 24.0/5 min. Quarantined: Dq1euyltNBs, Lm2VlTogWvY, 0yIOFIW4Eow, imZjEt78YXs, lDm7CmhTPzE. Review list with clip + PNG per mix: `docs/PRO_QUARANTINE_REVIEW_2026-11-28.md`.

## Pro fail rate per check, before and after

| check | before | after |
|---|---|---|
| E1 | 8.9% | 9.2% SUSPECT |
| E2 | 2.4% | 2.5%  |
| E4 | 8.9% | 7.5% SUSPECT |
| energy_drop | 4.8% | 4.2%  |
| abrupt_cut | 1.6% | 1.7%  |
| C1 | 0.0% | 0.0%  |
| N1_level_step | 12.9% | 12.5% SUSPECT |
| P1 | 100.0% | 28.6% SUSPECT |
| G1 | 46.3% | 46.3% SUSPECT |
| test_global_grid_no_drift | 42.4% | 42.4% SUSPECT |
| G1_tempo_fit |  | 2.7%  |
| grid_tempo_fit |  | 1.2%  |
| bassgap | 5.0% | 5.0%  |
| swapdip | 5.0% | 5.0%  |
| N1_33clip_p95 | 5.0% | 5.0%  |
| ride_tail | 5.0% | 5.0%  |
| hardcheck_bass_hole | 6.1% | 6.1% SUSPECT |
| hardcheck_pumping | 6.1% | 6.1% SUSPECT |
| hardcheck_incoming_vanish | 6.1% | 6.1% SUSPECT |
| hardcheck_v2_hole | 6.1% | 6.1% SUSPECT |
| hardcheck_v2_clash | 3.0% | 3.0%  |

## Recalibration to the pro p95 (proposal; nothing changed)

| metric | pro p95 before | pro p95 after MC exclusion | current limit |
|---|---|---|---|
| E1 | 6.8 | 7.65 | 6 |
| E4 | 11.96 | 11.82 | 8 |
| N1_window | 10.6 | 12.2 | 3.83 |
| energy_drop | 0.0 | 0.0 | 12.2 |
| abrupt_cut | 0.0 | 0.0 | 15 |
| N1 exact (step_at) | 7.4 | 8.2 | 3.83 |
| N1 exact (max_pm1bar) | 9.25 | 9.85 | 3.83 |

## Staged recalibration (not applied)
Staged in `src/patches/recal_staged.json` by `src/patches/apply_recal.py build`; `check` is a dry run, `apply --mix11-passed` applies, `revert` undoes (backups `*.pre_recal`). Tests: `src/tests/test_recal_pro_p95.py` (4 pass; applies to copies only).
- E1 6 -> **7.65 dB**, E4 8 -> **11.82 bars** (pro p95 after MC-dip exclusion and quarantine; before exclusion 6.8 and 11.96).
- G1 and test_global_grid_no_drift: limits unchanged (8 / 15 / 10 ms, 3%); the grid follows a fitted local tempo (`src/tempo_fit.py`). Pro fail rate rigid 174 -> tempo fit: G1 jump 46.3% -> 2.7%, off-grid >15 ms 33.0% -> 0.4%, 8-bar grid 42.4% -> 1.2% (7 pro sets; Netsky source not on disk). A 45 ms slip still fires (40 ms jump).
- N1 **held at 3.83**: the listed-time pro p95 is 8.2 dB (12.5% of listed entries exceed 3.83), but listed times are tracklist times, not aligned entries, and 8.2 would let Mix 11 plan A's real -7.3 dB step at 42:17 pass. A true aligned re-measure over the corpus needs each pro deck's audible entry time (not stored); not done.
- P1 stays. Deck-lag: no pro data exists (needs raw placed decks of pro blends); not recalibrated.
- Switching on waits for Mix 11 to pass render QA on the current grading (render-mix11-d gate failed at 09:40 ET, 3 blends; repair running at last look).

## Exclusions: where they are on and off
- ON now: `pro_pass.py` (picker scoring and the random-pro null use 1,250 kept pro transitions) and `he/aggregate.py` with `AGG_MC=1` (`he/summary_mc.json`; `pro_pass_rates.json` is built from it, with `rate_before_mc_exclusion` next to each rate).
- OFF (decision needed): `admit.load_admitted()` / `run_admitted_tune.load_recs()`. Switching it on (`python3 protrans/pro_exclusions.py activate`) cuts admitted.json from 33 to 23 pairs (2 MC dip, 5 quarantined, 3 unscanned) and breaks `test_ridegate_live::test_rendered_window_matches_map_for_pinned_pairs`, because the pinned pairs include quarantined Netsky / Hybrid Minds rows. It was switched on, seen to fail, and switched back off.
- Hooks: `compare_dl.py`, `compare_sx.py` and `run_nightly_card.sh` call `protrans/pro_pass_hook.py` inside try/except (output: `datalimits/compare_dl_pro_pass.md`, `sectexit/compare_sx_pro_pass.md`, `replica/<tag>_pro_pass.md`).
- `daily_diag.py` now draws the offset panel with `diag_offset_v2` (`blend_diag.figure(..., offset_panel='v2')`; other callers keep the legacy panel).
