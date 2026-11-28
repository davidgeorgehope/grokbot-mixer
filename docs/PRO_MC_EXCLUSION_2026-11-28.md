# Pro mixes: MC dips excluded, anomalies quarantined, pro pass rates re-run (2026-11-28)

Scanned 167 of 172 pro mixes (5 could not be scanned: 3eaok3XEKQA, 9jyBJYxpy4s, m5J1HWZ4csU, pWetjED0C7s, xPGKuWiPWLA). MC dips found: 356 in 114 mixes.

## Corpus transitions dropped (blend window = t_b +-40 s; MC dip +5 s pad)

| source | total | MC dip | quarantined mix | unscanned | kept |
|---|---|---|---|---|---|
| accepted | 1339 | 28 | 10 | 50 | 1251 |
| legacy_33 | 33 | 2 | 5 | 3 | 23 |
| admitted | 33 | 2 | 5 | 3 | 23 |

Exclusions are built INACTIVE (`results/mc_excluded.json` active=false) so no run in flight changes inputs. Switch on with `python3 protrans/pro_exclusions.py activate` when dl-eval-1128 is done.

## Quarantined whole

Rule: alerts per clean hour or per 5 minutes above max(pro p95, Q3+3*IQR) of the pro mixes. Density fence 49.87/h (median 13.87, p95 31.03), burst fence 16.0/5 min. Quarantined (detector + the listener's verdicts): 0yIOFIW4Eow, imZjEt78YXs, lDm7CmhTPzE, Lm2VlTogWvY. Reinstated by listener: Dq1euyltNBs, zYANUM_lubI. E2 counts toward anomaly density only below -45.0 LUFS (10 dB under the E2 line). Review list with clip + PNG per mix: `docs/PRO_QUARANTINE_REVIEW_2026-11-28.md`.

## Pro fail rate per check, before and after

| check | before | after |
|---|---|---|
| E1 | 8.9% | 9.2% SUSPECT |
| E2 | 2.4% | 2.5%  |
| E4 | 8.9% | 6.7% SUSPECT |
| energy_drop | 4.8% | 4.2%  |
| abrupt_cut | 1.6% | 1.7%  |
| C1 | 0.0% | 0.0%  |
| N1_level_step | 12.9% | 12.6% SUSPECT |
| P1 | 28.6% | 28.6% SUSPECT |
| G1 | 46.3% | 46.3% SUSPECT |
| test_global_grid_no_drift | 42.4% | 42.4% SUSPECT |
| G1_tempo_fit | 2.7% | 2.7%  |
| grid_tempo_fit | 1.2% | 1.2%  |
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

## the listener's verdicts on the quarantine (11:13 ET) and what E2 does
- `Dq1euyltNBs`: **reinstated** (quiet melodic breakdown). `0yIOFIW4Eow`, `imZjEt78YXs`, `lDm7CmhTPzE`, `Lm2VlTogWvY`: **excluded**. Recorded in `protrans/results/quarantine_verdicts.json` (his ear overrides the detector) and in `docs/PRO_QUARANTINE_REVIEW_2026-11-28.md`.
- E2 over-fires on quiet passages: of 1,290 pro E2 events (167 mixes) the median depth is -38.4 LUFS, **46% are within 3 dB of the -35 line** and only 13% are deeper than -50. The E2 limit itself passes pros (2.5% of transition windows), so it is not recalibrated; the anomaly detector now counts E2 only when 10 dB under the line (-45 LUFS). With that, Dq1 drops from 115.9 to 29.8 alerts/h (fence 52.1) and is no longer flagged even without the verdict. The four mixes the listener excluded are also no longer flagged by the detector at this floor; they stay out through his verdicts. The fix also flagged one new mix, `zYANUM_lubI` (E1-heavy: 50 E1 / 17 deep E2 / 16 E4 alerts, burst 19 in 5 min vs fence 16), which is **pending the listener's ear** and stays out until he hears it.
- Pro fail rates after: E1 9.2% (was 8.9%), E2 2.5% (2.4%), E4 7.5% (8.9%), N1 at listed entries 12.5% (12.9%), G1 on the rigid grid 46.3% (tempo fit 2.7%), grid 42.4% (tempo fit 1.2%). The 8 harness pro sets contain no quarantined mix, so quarantine moves those rates by nothing; MC dips removed 16 events in 3 sets.

## Staged recalibration (not applied)
Staged in `src/patches/recal_staged.json` by `src/patches/apply_recal.py build`; `check` is a dry run, `apply --mix11-passed` applies, `revert` undoes (backups `*.pre_recal`). Tests: `src/tests/test_recal_pro_p95.py` (applies to copies only).
- E1 6 -> **7.65 dB**, E4 8 -> **11.82 bars** (pro p95 after MC-dip exclusion and quarantine; before exclusion 6.8 and 11.96). E2 held at -35 (see above).
- G1 and test_global_grid_no_drift: limits unchanged (8 / 15 / 10 ms, 3%); the grid follows a fitted local tempo (`src/tempo_fit.py`). Pro fail rate rigid 174 -> tempo fit: G1 jump 46.3% -> 2.7%, off-grid >15 ms 33.0% -> 0.4%, 8-bar grid 42.4% -> 1.2% (7 pro sets; Netsky source not on disk). A 45 ms slip still fires (40 ms jump).
- N1 **held at 3.83**: the listed-time pro p95 is 8.2 dB (12.5% of listed entries exceed 3.83), but listed times are tracklist times, not aligned entries, and 8.2 would let Mix 11 plan A's real -7.3 dB step at 42:17 pass. A true aligned re-measure needs each pro deck's audible entry time (not stored); not done.
- P1 stays. Deck-lag: no pro data exists (needs raw placed decks of pro blends); not recalibrated.
- Switching on waits for Mix 11 to pass render QA on the current grading.

## Exclusions: where they are on and off
- ON now: `pro_pass.py` (picker scoring and the random-pro null use the 1,247 kept pro transitions) and `he/aggregate.py` with `AGG_MC=1` (`he/summary_mc.json`; `pro_pass_rates.json` is built from it, with `rate_before_mc_exclusion` next to each rate).
- OFF (decision needed): `admit.load_admitted()` / `run_admitted_tune.load_recs()`. Switching it on (`python3 protrans/pro_exclusions.py activate`) cuts admitted.json from 33 to 23 pairs (2 MC dip, 5 quarantined, 3 unscanned) and breaks `test_ridegate_live::test_rendered_window_matches_map_for_pinned_pairs`, because the pinned pairs include quarantined Netsky / Hybrid Minds rows. It was switched on, seen to fail, and switched back off.
- Hooks: `compare_dl.py`, `compare_sx.py` and `run_nightly_card.sh` call `protrans/pro_pass_hook.py` inside try/except (output: `datalimits/compare_dl_pro_pass.md`, `sectexit/compare_sx_pro_pass.md`, `replica/<tag>_pro_pass.md`).
- `daily_diag.py` draws the offset panel with `diag_offset_v2` (`blend_diag.figure(..., offset_panel='v2')`; other callers keep the legacy panel).

## the listener's verdict on zYANUM_lubI (11:23 ET) and the speech-only extension
- `zYANUM_lubI` is **reinstated**. The burst was an emotional radio speech-only section (Hospital Records 25-year outro, London Elektricity: "Well, if you stay till the end, thank you" ... "Okay, peace out."), not a broken mix. **Exclude only 8582.9-8652.6 s**; the rest of the mix stays in calibration and training. Recorded in `protrans/results/quarantine_verdicts.json`.
- Why `mc_dip` missed it: this is **speech with no / a very low music bed at the end of the mix**, not MC talk over a lowered-but-present bed. The centered +-60 s median collapses with the 70 s outro (centered depth 0.0 dB vs lookbehind depth 14.9 dB), and floor-silent pauses (-70 dBFS) would split a duck run. A short duck *is* detected at 8575-8582 (the music drop just before he starts talking) but the speech sits *after* that run, so containment does not attach it.
- Detector extension: `mc_dip.speech_only_runs` (lookbehind 120 s, merge across floor pauses, max 180 s, then Silero). Combined talk score in `talk_signals.py` / `results/talk_weights.json` (L2 logistic, no hand weights) uses five signals: lookbehind level dip, kick/beat absence, 4 Hz speech modulation, inaSpeechSegmenter, and xAI `grok-voice-transcribe-2.0` STT coherence (dictionary words/s). The REST STT endpoint has no avg log-prob / no-speech field (surfaced, not filled in). Service default `vad_threshold=0.5` missed noisy MC (`JecaUiXHPVg`); we use 0.0 and report that. inaSpeechSegmenter runs in `/workspace/mixes/mc/venv_iss` (TensorFlow 2.21).

## Speech-only corpus pass (2026-11-28, after the zYANUM verdict)
Cheap re-scan of all 172 mixes (no whole-mix STT; acoustic lookbehind on the 69 mixes with audio on disk; E2-cluster mine on all 167 scanned parts). Then ISS + xAI STT + fitted combined score only on 154 priority candidates (end-of-mix zYANUM-pattern or duration >= 20 s).
- Acoustic speech-only windows not already in an MC dip: **329 in 63 mixes**. E2 clusters not in a dip: 164.
- Of 154 confirmed: combined score >= 0.5 gave **79** hits, of which **46** have inaSpeechSegmenter speech >= 0.15 (likely talk) and **30** are sung-vocal false positives (ISS ~0, STT transcribes lyrics). Three more are high-score with empty STT (odd short fades).
- The same failure mode as zYANUM shows up as a family of **end-of-mix outros** the old centered duck missed (lookbehind 10-30 dB, centered depth 0). At least **18 Kush Sessions "thank you for listening" bumpers** plus DJ outros on `_fNcLmH-CYQ` and `Lm2VlTogWvY` (the latter already whole-mix excluded). These are reported, not auto-added to the exclusion file.
- Combined @0.5 over-fires on lyrics; the cheap gate that cuts those FPs is inaSpeechSegmenter speech fraction (singing is labelled music; standalone LOO P=1.00 R=0.80). STT coherence alone is a poor discriminator when sung vocals are the negative class (LOO P=0.33).
- Full numbers: `protrans/results/talk_weights.json`, `protrans/results/speech_only.json`.

## Gated talk exclusions (12:11 ET)
Talk is a known cause, so it uses the dedicated detect-and-exclude process (not a quarantine / ear review). Official accept rule, now the detector default (`talk_signals.passes_gate`, test in `test_mc_dip.py`): **combined >= 0.5 AND inaSpeechSegmenter speech fraction >= 0.15**.
- **46 windows in 29 mixes** added as `speech_only` dips (including the Kush Sessions “thank you for listening” bumpers and `_fNcLmH-CYQ` DJ talk). Sung-vocal false positives (30 windows: ISS ~0, STT transcribes lyrics) are not excluded.
- Three high-score empty-STT fades are on a review list, not excluded: `docs/PRO_TALK_FADE_REVIEW_2026-11-28.md` (clips under `deliver/protrans/talk_fade_review_2026-11-28/`).
- `detect()` no longer attaches ungated acoustic speech-only hits. List of accepted windows: `protrans/results/talk_gated.json`. Exclusions file rebuilt (still inactive for in-flight runs; `pro_pass` uses force=True). Recal is not applied.
