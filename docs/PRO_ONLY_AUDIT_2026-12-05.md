# Pros-only training audit and joint picker diagnosis (2026-12-05)

Rule (the listener, 12:52 PM ET Dec 5): mixer models learn from pro DJ blends only. His ratings, A/B picks, notes and verdicts are evaluation only. This replaces the Nov 27 "feed my verdicts as training signal" rule.

Code guard: `protrans/pro_only.py` (tests: `protrans/tests/test_pro_only.py`). It raises `NonProLabel` on a listener set, rating or preference keys, or a listener-feedback file. There is no override flag.

## Where his feedback reached training, and what changed

| Path | What it did | Now |
|---|---|---|
| `protrans/replica/joint_picker.py` + `listener_prefs.py` | 6 verdict groups (`set='pref'`, weights 5 / 1.25 / 2.5 x4) in the joint pack's training. They were in **`joint_pack_v24lb`, the default joint pack** since Nov 29, and in `joint_pack_v24` | Removed. Export, load and fit guard against non-pro groups. `train` uses dev groups only. `pref_rows()` raises. `load_live` refuses any pack without `pro_only: true`. The default is now `joint_pack_v24lb_pro` (same recipe, pro rows only). v24 and v24lb are marked `pro_only: false` and never load |
| `joint_pack` (r1), `joint_pack_lb`, `joint_pack_lb0` | Nov 28 export had 1 listener group at weight 0, and `_fit` drops groups with weight 0 or less | Effectively pro-only, so marked `pro_only: true` with that provenance |
| `src2/pref_model.py` (`eval/pref_model.npz`) | CLAP preference model fit on his A/B and daily ratings, used as an advisory tie-break in `blend_loop` | `david_pairs()` raises. The model file was moved to `scratch/pro_only_1205/retired/`, so the scorer returns 0 |
| `src2/blend_loop.py` `human_picks()` | His A/B winners overrode model picks | Raises |
| `src2/blend_bench.py` `rated_pairs()` | Bradley-Terry cost weights fit to his ratings | Raises |
| `src2/cue_report.py --fit` | Linear fit of the cue score to his ratings | Rating rows raise |
| `src2/plan_search.py` `prefs()` | His pair ratings (`pair_prefs.json`) fed a planner cost (PREFW, default 60), the suspect penalty filter and a STEPMAX exemption for pairs rated 4+ | Returns `{}`. The weekly env already had PREFW=0 |
| `protrans/loop_guard.py` | Improve-and-measure loops | `start`/`judge` rows must pass `check_rows`, and `pro_only.py` is in the locked grader set |
| `ridegate_live.train_pack`, `band_eq/fit.py`, `fit_len.py` | Pro rows only (1001 dev pro transitions; 597 pro blends) | Guarded, no change needed |

Checked and clean: the hill-climb and daily objective (`score.py` vs the pro clip), `run_admitted_tune`, `daily_round`, `ridegate_live_pack` (Nov 26, n_dev 1001 pro) and BAND_EQ pack_v4 (597 pro blends, 35 DJs).

Kept for evaluation (unchanged): `protrans/log.jsonl`, `ratings.jsonl`, `listener_prefs.jsonl`, `pair_prefs.json` and the LLM-judge human cases (judge accuracy only).

Kept on purpose: `track_prefs.json` (LOVEW). That is crate/track choice for his taste, not how blends are made. `quarantine_verdicts.json` is his ear on which *pro* mixes are clean data (Nov 28 rule). It filters pro data and is not a label.

Hand rules still calibrated on his old ratings. These are follow-ups to recalibrate against pros:
- the ears-gate thresholds (`src/build_qa/test_release_ears_gate.py`, 3 rated blends);
- `plan_search` MELMAX=8 (1/5 vs 5/5 blends);
- the seesaw comments/thresholds ("rated 2B/3B good");
- the `blend_bench` lull exemption (Lilies 5/5);
- the `promotion_judge` epg_drop loosened judge (historic, `like1124_wrap` only).

## Retrain, before and after (decision level, held-out pro pairs)

Held-out set: `fresh` 100 + `protrans` 33 groups, never trained on. The live decision is the model's own argmax (no abstain since Nov 28). "Far" means exit >16 bars or cue >16 bars from the pro, or 8 vs 32 bars.

| Arm | far | exit med (bars) | cue med | length match | 8/16/32 picks | closer to pro than default |
|---|---|---|---|---|---|---|
| default window | 0.902 | 57.7 | 16.6 | 0.368 | 0/132/1 | n/a |
| joint v24lb (with verdicts) | 0.835 | 27.4 | 15.9 | 0.361 | 81/12/40 | 85 vs 44 |
| joint pro-only seed A (new default) | 0.880 | 24.7 | 17.2 | 0.376 | 91/8/34 | 87 vs 46 |
| joint pro-only seed B | 0.865 | 27.4 | 17.2 | 0.383 | 89/10/34 | 86 vs 47 |
| joint pro-only seed C | 0.857 | 24.7 | 16.0 | 0.383 | 90/8/35 | 87 vs 46 |
| joint r1 (`joint_pack`) | 0.895 | 30.5 | 17.2 | 0.353 | 124/3/6 | 84 vs 43 |
| best triple in the menu (oracle) | 0.135 | 1.8 | 1.5 | 1.000 | 44/48/41 | n/a |

Pro length mix on held-out: 8: 44, 16: 48, 32: 41. On dev: 8: 500, 16: 324, 32: 177.

Removing the verdicts moves far from 0.835 to 0.867 ±0.012 across 3 seeds. That is a small effect, and the verdicts were not why the joint sounds off.

Render level (Nov 29, `joint_work_v24/compare_v24lb_1129.json`):
- dev27 audio pro-match v2: default 39.94, joint r1 37.69, joint v24lb 36.42.
- bass-stem match: 53.05, 45.26, 38.89.
- fresh18 fade error: default 7.9, v24lb 9.82. v24lb picked 8 bars on 16 of 18 pairs.

Today's daily (technimatic_liquicity2025__36): joint exit start bar 97, cue 33, 8 bars (score 20.52), vs default exit start 177, cue 49, 16 bars (35.64). That pair is not in the built placement set, so its pro exit and cue were not measured.

## Root cause

1. **The ranker barely learns where to blend.** On held-out pairs its top pick is within 4 bars of the pro on exit, cue and length 0 of 133 times. The menu has such a triple 64% of the time (oracle). In-sample it is only about 7%. The objective is LambdaMART NDCG over about 400 triples per pair, with coarse integer grades (exit and cue each bucketed 0 to 4, plus 4x the length match). The top grade is tied across many triples, and the length term outweighs position.
2. **Length is chance level, biased to 8 bars.** Length match is 36 to 38%, and the pro classes split 33/36/31%. The dev set is 53% KushSessions (61% 8-bar), and dev labels are 50% 8-bar against 33% for liquid held-out. DJ and length balancing only partly correct it, so the model picks 8 bars 61 to 68% of the time (r1: 93%). Today's 8-bar pick is this bias.
3. **The features are structure-only.** They are section fractions and boundary distances from automatic section labels, with no per-bar audio of the actual overlap (vocal, energy contour) and nothing about the fader or EQ moves that will be applied.
4. **There is no confidence check.** Since Nov 28 the joint always takes its argmax, even when its margin over the default is small, so a weak model ships its guess.
5. **The listener verdicts were a small effect** (see the table above). No pro-to-feature label leakage was found: `triple_feats` uses track structure only.

## What the joint picker learns from pros vs hard-codes

| Decision | Status |
|---|---|
| Exit and cue placement | Learned ranking over **hand-coded menus**: exit every 8 bars from bar 33 plus drop/outro/breakdown anchors; cue 0 to 80 step 16 plus drop-32/-16/-8, drop, breakdown, drop2. The menu is not the bottleneck (oracle 64% exact, 13.5% far) |
| Blend length | Learned, but only among the hand set {8, 16, 32} (24 under DATA_LIMITS). Pro overlaps are bucketed at 11 and 23 bars |
| Channel fader curves and per-deck low/mid/high EQ curves | **Not learned by the joint.** They are chosen after placement by BAND_EQ pack_v4 (pro-fitted, shared with the default engine). Of 32 knob and fader parameters, only 5 have per-pair learned refiners (mids.out.end_db, mids.inn.start_db, mids.inn.centre_rel, fader.inn.hold_db, bass.pair.both_full_bars). The other 27 (all bass and highs curves, fader out, bass swap vs fader) are pro averages that depend only on blend length, so every pair of a given length gets the same curve |
| Crossfader shape and swap timing | Hand constants in the env and rules: FADE tail/long, BASS_SWAP_BARS=3, HIGH_OFS=8, SWAP_POS, LONG_XP. BAND_EQ applies its own record per window, but these constants are still set |

## Recommendation

Retire the joint picker from the daily blind tests and research arms now. Full mixes already use the default (`weekly/env.sh` unsets JOINT_PICKER). Then rebuild it as one pro-only model that covers every decision, gated on held-out pro DJs:

1. **Placement**: score exit and cue with section-relative continuous targets (bars to the next phrase, drop end, outro), weighted per DJ and toward liquid. Objective: top-1 placement error, not NDCG over tied grades.
2. **Length**: regress the pro overlap length directly instead of using 3 buckets, with the length prior from liquid DJs.
3. **Fader and EQ curves**: put BAND_EQ's pro curve templates into the candidate, so the model scores (placement, length, curve) together. Learn all 32 per-deck fader and low/mid/high parameters per pair from the 597 pro curves (`band_eq_pro.json`). Today only 5 are per pair.
4. **Crossfader shape and swap timing**: derive them from the pro curves and remove the FADE, BASS_SWAP_BARS and HIGH_OFS constants from the learned path.
5. **Features**: add per-bar audio of both overlaps (vocal, drums, bass, energy).
6. **Gate**: use `loop_guard` with the grader locked (`score.py`, the pro clips), a fenced scope (`joint_picker.py` plus the new pack), the ratchet against the default on the held-out audio score and the decision-level far rate, at least 3 seeds, and simpler wins. Keep the joint out of the dailies until it beats the default on held-out pros.
