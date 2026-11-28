# Blind eval of the test harness on real pro sets (2026-11-28, America/New_York)

the listener (8:39 AM): "if it's tripping up on pro sets it's more likely our harness is wrong." This is that check, plus the reusable pro pass he asked for at 9:01 AM.
**Proposal only. No threshold, test or rule was changed.** Any recalibration below is to the pro p95 (the only allowed kind) and waits for the listener.

## What was run

- **11 anonymised full sets**, each decoded to the same format (44.1 kHz stereo, 16-bit wav, no tags), capped at 75 minutes:
  8 pro sets (Maduk Liquicity Lunar 2025, Netsky Hospital Classics livestream from the music part, MrMoM, Sound Territory, KushSessions, Shogun Audio, Liquicity, Hikari Sakai; 9.5 h, 124 listed transitions) and 3 of our own renders
  (Mix 08 as delivered, Mix 10 r6i, Mix 11 plan A; 3.05 h, 70 transitions). The key is in `/workspace/private/harness_eval_key.json`; the harness never reads it. The pro/ours labels were attached only after the numbers were in.
- **Same boundaries for both:** the listed start time of each next track (tracklist / corpus_v2 times for pros; our own tracklists for ours). No per-deck data. Same code path for every set.
- **Harness used** (`he/harness_blind.py`): the audio-only checks, with the formulas copied from `src/guardrails.py` and `src/tests/checks.py` and the thresholds parsed out of those files at run time: E1, E2, E4, P1 true peak, G1 and `test_global_grid_no_drift`, `test_no_unintentional_energy_drops`, `test_no_abrupt_cuts` (cut half), C1 groove, and N1's level-step branch (`he/n1_exact.py`).
  With no plan there are no "intentional breakdown" excuses, so every dip counts. Our own mixes get the same treatment, so the two columns are comparable. Real guardrails for our mixes (which do have the excuses) passed E1/E2/E4/G1 and failed only Mix 11's P1, L1 and N1 at 42:17.
- **Control that the copy is faithful:** blind N1 on Mix 11 plan A finds the real -7.3 dB step at 42:17 and nothing else over 3.83 dB; Mix 08 and Mix 10 show none, as in the real run.
- Scripts: `he/prep_blind.py`, `he/harness_blind.py`, `he/n1_exact.py`, `he/g1_dist.py`, `he/aggregate.py`, `he/clip_diag.py`. Results: `he/results/*.json`, `he/summary.json`, `he/g1_summary.json`.

## Not runnable on a pro set (listed, not faked)

X1, F1, L1, K1, V1, R1, T1, S1, E3, J1, O1, C2, bass-swap and EQ-lane tests, beat lag / drift / downbeat tests, ears backbeats, halfbeat, drums-only, few-beatless, echo-out, variety, plan-vs-outro tests and the per-deck beat clash. All need the decks rendered alone, the plan or the crossfader log. For the deck-aware checks the only pro data is the earlier 33-clip calibrations (below); those were done with the studio tracks aligned and are already at the pro p95.

## Result: how often pros fail each check, against us

Pro windows = the -45 s to +60 s around a listed entry (124 pro, 70 ours). "Per hour" is events per hour of audio. Ours is blind (no excuses).

| check | threshold now | pros: windows failing | pros: events/h, sets hit | ours: windows failing | ours: events/h | read |
|---|---|---|---|---|---|---|
| E1 energy hole | 6 dB under 30 s median | **8.9%** | 7.6, 8/8 | 1.4% | 2.6 | suspect |
| E4 long lull | 8 bars > 6 dB under set median | **8.9%** | 4.6, 7/8 | 0% | 0 | suspect |
| N1 level step (at listed entry) | 3.83 dB | **12.9%** (25.8% within +-1 bar) | | 1.4% (4.3% +-1 bar) | | suspect, see caveat |
| energy drop | 12.2 dB | 4.8% | 4.5, 7/8 | 0% | 0 | ok (borderline) |
| abrupt cut | 15 dB | 1.6% | 0.7, 4/8 | 0% | 0 | ok |
| E2 near silence | -35 LUFS | 2.4% | 5.9, 6/8 | 0% | 0.3 | ok |
| C1 groove collapse | 30% | 0% | 0 | 0% | 0 | ok |
| P1 true peak | -1 dBTP | 8/8 sets over (up to +2.6) | | 1/3 (lossy 128k decode) | | policy, not quality |
| G1 grid jump (>8 ms between 2-bar windows) | 8 ms | **46% of windows** | | 1.5% | | tempo artifact |
| global grid drift (8-bar, >10 ms) | 3% of windows | 42% of windows | | 0.9% | | tempo artifact |

Already calibrated to the pro p95 on the 33 admitted pro clips (so about 5% by construction): bass gap 9.84 dB, swap dip 4.41 dB, ride tail 0.15, N1 3.83 dB (aligned entries). Hard checks `bass_hole`, `pumping`, `incoming_vanish` (each 2 of 33 = 6.1%) and `hole_v2` (6.1%): marginal, one pro over the 5% line at n=33. `clash_v2` 3.0%.

## Which checks look miscalibrated (suspect = more than 5% of pro blends fail)

1. **E4 long lull (8 bars).** Pros run 28-32 bar breakdowns. Pro p95 of the longest lull per window is **12 bars**. Clips A and C below are ordinary breakdowns. Note the planner already uses 12 (`E4_BARS`), so the test is stricter than the planner. the listener's Memory Lane call ("all sound reasonable") points the same way.
2. **E1 energy hole (6 dB).** Pros do 7-12 dB pre-drop dips (riser, then a sub-second gap, then the drop). Clip B. Pro p95 of the worst dip per window is **6.8 dB**; max 11.9. Our plan excuses cover our own breakdowns but not this shape.
3. **N1 level step (3.83 dB).** Measured against tracklist times pros fail 12.9%, and pro p95 is 7.4 dB. Two reasons to hold off: tracklist times are rough (so this is an upper bound), and the earlier 33-clip measure at aligned entries gave p95 = 3.83. Our own mixes fail it 1.4% only because the planner already avoids those entries. Real pros do hit a drop with +5 to +9 dB (clips D, G). **Do not move 3.83 until it is re-measured at aligned entries on the larger corpus.**
4. **G1 and the global grid test.** Not a threshold problem. Both assume a rigid 174.000 BPM grid. Six of eight pro sets run 172-178 BPM or drift, so they fail by construction (most of their windows fail). On the two pro sets that really sit at 174 the failure rate is **0.3% (off-grid) and 2.0% (jump)**, inside the thresholds. Recommendation: keep thresholds for our renders; for any pro-set eval fit the set's own tempo first, or report G1 as not applicable.
5. **P1 true peak.** Every pro set is over -1 dBTP (YouTube AAC decodes and loud masters). That is our delivery rule, not a quality test. Do not calibrate to pros.
6. **energy_drop** is at 4.8%: fine today, no room to tighten.

### Proposed recalibration (to the pro p95; not applied)

| check | now | proposed | basis |
|---|---|---|---|
| E4 lull length | 8 bars | **12 bars** | pro p95 of window-worst lull = 11.96 (n=124, max 31.7) |
| E1 hole depth | 6 dB | **6.8 dB** | pro p95 of window-worst dip = 6.8 (max 11.9) |
| N1 level step | 3.83 dB | keep, re-measure | listed-time p95 7.4 is noisy; aligned-entry p95 was 3.83 |
| G1 / grid | 15 ms, 8 ms, 3% | keep thresholds, add tempo fit for non-174 sources | stable-174 pro p95: dev 10 ms, jump 6 ms, 8-bar 8 ms |
| P1 | -1 dBTP | keep | delivery policy |
| everything else | | keep | pros at or under 5% |

Small sample (8 sets, 124 windows, one pro set had ~2 min of dead air which was excluded, as documented in `he/aggregate.py`), so these are proposals to confirm, not final numbers.

## Listening check (clips A-G in `deliver/he_1128/`, diagnostic PNG for each)

I can't hear audio, so these verdicts come from the loudness curve, spectrogram and onset density next to each clip. the listener's ear overrides.

| clip | harness fire | what the picture shows | verdict |
|---|---|---|---|
| A | E4, 32 bars | drums and bass drop out, pads carry it, then the groove returns | harness artifact (a normal breakdown) |
| B | E1 7.7 dB | riser sweep, 2 s gap, drop | harness artifact (pre-drop gap) |
| C | energy drop 19 dB then E4 28 bars | breakdown with sparse hats | harness artifact |
| D | N1 +9.2 dB | quiet stretch then a full-band drop | harness artifact (drop impact) |
| E | abrupt cut, E1, E4 | the source goes to digital silence at 45:18 for about 2 minutes | bad source file, excluded |
| F | E1 15 dB + E2 | loudness falls from -10 to -32 LUFS for about 15 s mid-set | probably a real audible dip (a pro choice, between tracks); the listener to confirm |
| G | N1 +6.9 dB | step at the entry of a loud track | harness artifact, like D |

## Pro pass: reusable for every eval (the listener 9:01 AM)

`protrans/pro_pass.py` (read-only, tests in `src/tests/test_pro_pass.py`):
- **Pickers vs pro.** For each arm: mean error in bars against the pro's exit bar, incoming cue and overlap length on the same pair, how often it lands within 16 bars, and a shuffled-pair null (a random pro decision) for scale. Arms scored today (`he/pickers_vs_pro_1128.json`): fresh 18, exit error in bars (null 55.9): the pre-ridegate default 71.6 (worse than random), ridegate default 45.0, ridegate_live 41.0, joint r1 57.0, joint r1fix 37.4. Cue error is 25-31 bars for all of them against a null of 33.1; overlap error is about 10.4 against a null of 10.6. dev-27 numbers are approximate (from the window). So no picker is close to the pros on cue or overlap yet.
- **Checks vs pro.** `protrans/pro_pass_rates.json` holds the pro fail rate for every check that can run; `pro_pass.annotate()` and `markdown()` add the rate and a SUSPECT flag (more than 5%) next to a run's fail counts. `python3 protrans/pro_pass.py checks` prints the table; `build-rates` rebuilds it from `he/summary.json` and the calib files.
- **Hook, for the owners of the compare scripts** (not edited, to avoid clobbering the DATA_LIMITS and SX work in `protrans/replica/compare_dl.py` and `compare_sx.py`). Add at the end of each, before the json dump:
  ```python
  sys.path.insert(0, os.path.join(H, '..')); import pro_pass
  out['pro_pass'] = pro_pass.report(arms={k: list(R.values()) for k, R in fr.items()}, check_fails={'hard_fail': <n>})  # fr = the per-arm fresh rows already loaded
  ```
  For the daily and nightly runs: call `pro_pass.report(...)` on the arm rows the run already writes and append `pro_pass.markdown(rep)` to the summary. The nightly card runner `protrans/replica/run_nightly_card.sh` ends in `exec`, so the call has to go into the per-tag runner (`protrans/nXXXX_run.py`) or a line after it.

> 2026-11-28 follow-up: MC dips excluded, anomalies quarantined, staged recalibration: see PRO_MC_EXCLUSION_2026-11-28.md and PRO_QUARANTINE_REVIEW_2026-11-28.md.
