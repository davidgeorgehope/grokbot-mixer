# Pro data we measure but do not learn from (audit, 2026-11-28)

Read-only audit, written 3:06–3:30 PM ET. No code changes. Question: after finding that per-bar low / mid / high EQ curves were measured for about 1,180 pro transitions and never learned from, what else is in that boat?

**Method.** Inventory of `protrans/corpus_v2` (1,339 accepted transitions, 1,261 with per-bar deck levels), `protrans/results`, `protrans/replica`, `src/calib`, `src/eval/control_curves.py`, `analyze_pro_phases.py`, `research_11xx`, talk / MC data, chapter tracklists, per-DJ metadata, and the listener's verdicts. For each signal: does the joint picker use it as a feature or a label, does the default engine use it, is it only measured, is it a hand-coded constant, or is it not captured? Citations are `file:function`.

**EQ is already being built.** `src2/band_eq.py` (`BAND_EQ`, off until it wins) learns per-blend low / mid / high curves from `corpus_v2_pipeline.per_bar_deck_levels` (1,261 of 1,339 feature files carry `deck_levels`). This audit cross-references that work and does not re-propose it.

## Plain-language top list

These are the gaps that would change what you hear, ranked by likely impact. Cheap wins (already measured, not used) are marked.

1. **The fader still has one global shape.** A real mixer has four automations per deck: the fader plus three EQ knobs. The EQ work covers the knobs. The fader is still one formula for every blend (`mix_simple._xpos` / `FADE=tail`, a linear-plus-tail curve; `HIGH_OFS` and `BASS_SWAP_BARS` are global constants). We already store a compact fader and per-band envelope for all 1,339 accepted transitions: `rise_tail.{all,bass,mids,highs}` with `rise_db_per_beat`, `hold_db`, `tail_bars`, `out_p90`, `in_p90` (`corpus_v2_pipeline._curve_summary`, stored on every feature file). Median outgoing tail is about 32 bars on the full band and 40 bars on the highs; hold levels sit around −7 to −9 dB. The joint picker (`joint_picker.triple_feats`) does not use any of those fields as features or labels. The off-by-default `PRO_FADE` flag (`pro_fade.py`) is a single 5-parameter shape fit on dev, not a per-blend choice. **Already measured. High impact. Modest effort** — same pattern as `BAND_EQ`, and it should ship in both engines (`joint_parity`).

2. **Blend length and early section exits are already priced from the 1,339, but the flags are still off.** `data_limits.py` and `section_exit.py` replace hand limits with pro rates (length given incoming intro, skipped-bar exit position, drop-timed cues, Memory Lane–style exit at the end of a drop). The joint picker already reads both flags (`joint_picker.triples`, `prior_nats`; `joint_parity.json`). Default planning still prefers a short list of lengths and a play-floor that forbids 19.6% of real pro exits. The queued plan_search eval (`DATA_LIMITS` + `SECTION_EXIT`) is the remaining step, not new measurement. **Already built. High impact. Low remaining effort.**

3. **Track order does not learn from pro set order, even though we have the tracklists.** The live order planner is `plan_search.search`: a beam search over the crate with a hard Camelot-neighbour filter (`checks.camelot_ok`), vocal and structure costs, freshness, and your loved-track bonuses. It does not learn which track follows which, how energy moves across a set, or how a DJ opens and closes. All 274 discovered corpus mixes, and all 159 mixes with accepted transitions, have YouTube chapter tracklists (`corpus_v2/manifest.json` `tracklist_source=chapters`; 404 of 671 `meta_cache` files have chapters, median 18 tracks). Feature ids are `mix__NN`, so set position is recoverable. A smaller 4-set profile already measured energy arcs of 5–11 dB and median track times from 1 to 5 minutes (`eval/pro_profile.json`, `build_profile.main`). `order_opt.py` is an older hand-weighted shortest path (Camelot + energy step + vocal clash) and is not the live Mix 11 path. **Mostly measured. High impact on the set, not just the blend. Medium effort.**

4. **Key compatibility is a hard neighbour rule, and we never stored keys on the 1,339.** `plan_search._pair_row` drops any pair that fails `checks.camelot_ok` (same key, adjacent number, or relative major/minor). Zero corpus_v2 feature files contain a key or Camelot field. The only pro key numbers we have are chroma estimates on 77 transitions from four old sets (`analyze_pro_set.camelot_dist`): of the 59 with a key on both sides, only about half would pass `camelot_ok` (median estimated distance 3). Those estimates come from the mixed audio, including live sets, so they are noisy — but they are enough to say the hard rule is untested against the big corpus. **Keys are not captured on the 1,339 (the gap to close first). Then a learned compatibility model, not a ban. Medium effort, high impact if the rule is tighter than the pros.**

5. **When two vocals overlap is penalised by a hand weight, not learned from how often pros let it happen.** The default engine charges `VOCPEN` for predicted vocal overlap (`plan_search.vocal_xfade_count`, from our stems). The joint picker does not see a vocal feature. On the 77-transition profile, vocals are active in a median 60% of the overlap (`vocal_active_frac_overlap`), and 58% of those transitions are tagged `vocal_over_transition`. That is a small, messy live-set sample (Wilkinson Boomtown has an MC), but we have never measured the same thing on the 1,339 aligned studio-track transitions, where we already locate both sources. **Partly measured. High impact on busy vocal tracks. Modest effort to measure on corpus_v2, then price both engines to the pro rate.**

6. **Pitch or tempo riding is almost unmeasured, and the engine never does it.** Feature files store both tracks' BPM (`extract_features`). Absolute BPM difference: median 0.03, p90 2.9, max 6.0. The joint feature vector ignores BPM. Renders stamp `pitch_shift_semitones=0` (`mix_simple` plan notes). `drumstretch.py` exists as a step toward per-bar pitch-ride but is not in the default render. The only tempo-ride evidence in the early control-curve work is incidental (Boomtown playing about 1.018×). `ride_vs_pro.py` is about fader ride, not pitch. **Mostly not captured. Audible when tempos differ. Medium-high effort** (extract per-bar tempo / pitch curves from the already-aligned pro mixes, then learn a ride only where the grid actually moves).

7. **Cuts, doubles, drop-on-drop, filter sweeps, and spinbacks are on a menu, but most are unsupported and unlearned.** `techniques.py` lists `quick_cut`, `drop_on_drop`, `double_drop`, and `filter_sweep` with `supported=False`. The 77-transition profile tags 26% `double_drop_or_drop_blend` and 3% `cut`. Loop detection from control curves was called weak, and the hand-limits audit already noted that corpus_v2 has no loop labels, so loop penalties cannot yet be priced (`docs/AUDIT_HAND_LIMITS_2026-11-28.md` row 7). Echo-out and phrase loops (`lx` / `la` / `ab`) are in the engine, with hand caps (`ECHO_MAX`, `LOOP_MAX`, `LXPEN`). **Coarse tags only, on 77 transitions. High impact if we want those moves, but this is a new capability, not a cheap unused table.**

8. **Your ear is wired up, but it barely moves the models yet.** `listener_prefs.jsonl` has 3 verdicts. The joint trainer can turn a verdict that prefers our placement into an extra training group (`listener_prefs.pref_rows`, `joint_picker.export`), but the weight is zero until there are 3 "ours" verdicts and full at 6 (`pref_weight`: ramp 0 below 3 → 1 at 6). Only one of the three is "ours". `ratings.jsonl` has 38 older ratings; the default engine uses 9 of them as `pair_prefs.json` costs and 2 loved tracks in `track_prefs.json`. They do not enter the joint picker. `pref_model.py` (CLAP embeddings of your A/Bs plus pro clips) is not on the live planning path. Quarantine verdicts (4 excluded, 2 reinstated in `results/quarantine.json`) are used to keep bad mixes out of calibration, which is correct, not as blend labels. **Infrastructure exists. The limiting factor is verdict count, not missing code.** Keep logging every A/B into `listener_prefs.jsonl`.

## What we already learn, so the picture stays honest

The joint picker *does* learn placement: exit bar, incoming cue, and blend length in {8, 16, 32} as one triple, labelled against the pro placement (`joint_picker.rel_triple`, `triple_feats`). Features include section fractions across the overlap, section at each quarter of the blend, distance to the next section boundary, and each side's bass / energy level for the mid-blend section (`bass_by_section`). That is real learning from the 1,339, plus optional listener groups.

The default engine learns less. It searches a hand-built window menu (`mix_simple.pair_cands`, `plan_search.table`) with costs that were hill-climbed on pro DJs in places (`LINGERW`, `HIGH_OFS`, `BASS_SWAP_BARS` defaults in `plan_search`). Structure (reach the outro, land a drop) is still a hand floor unless `DATA_LIMITS` is on. Talk / MC detection is used to exclude speech-only stretches (`talk_signals.py`, `mc_dip.py`), not to pick blends, which is the right use.

Hard checks stay veto-only and are calibrated to the pro p95. That is not "learning a style," but it is pro data being used correctly.

## Inventory

Status key: **learned** = used as a feature or label in a live or flagged model; **engine** = the default planner or renderer uses it (including a hand constant or a soft cost); **measured-unused** = stored or summarised, not in either live path; **flag-off** = implemented from pro data, off until an eval wins; **not captured**.

| Signal | What we have | Joint picker | Default engine | Status |
|---|---|---|---|---|
| Per-bar low / mid / high EQ | `deck_levels` on 1,261 / 1,339 (`corpus_v2_pipeline.per_bar_deck_levels`) | being added in `band_eq.py` | being added in `band_eq.py` | **in progress** (`BAND_EQ`, off until it wins) |
| Bass-swap time | `pro_decision.bass_swap_bar` on 1,261 (median 1.6 bars into the measured window, 27% at 0) | not a label today | global `BASS_SWAP_BARS` + phrase snap (`mix_simple.swap_at`) | **measured-unused** (belongs with `BAND_EQ`) |
| Fader / rise-tail shape | `rise_tail` on all 1,339, four bands | unused (`triple_feats` never reads it) | one global `FADE` curve | **measured-unused** (top cheap win after EQ) |
| Early 5-transition EQ / fader templates | `eval/control_curves_summary.json` (5 reliable of 9) | unused | weak tie-break `plan_search.pro_shape` / `_pro_template` (`PROW=0.15`) | superseded by deck_levels; do not grow this path |
| `PRO_FADE` 5-parameter shape | fit on corpus_v2 dev (`pro_fade.DEFAULT_PARAMS`) | exempt in `joint_parity.json` | flag off | **flag-off**; a global shape, not per-blend |
| Exit, cue, blend length | cue bars, `overlap_bars` (median 12.3), section labels | **learned** as a triple | window search; length still hand-biased unless `DATA_LIMITS=1` | joint: learned; default: **flag-off** for the pro-priced version |
| Section choice (outro/intro, drop land, breakdown exit) | `pro_decision` + track `sections` on all 1,339; `sectexit/pro_exit_rates.json` (19.6% of pro exits start before half-way; 8.4% leave at the first breakdown on 2-drop tracks) | **learned** (section features) + reads `SECTION_EXIT` | play-floor + outro/drop floors; `SECTION_EXIT` off | **flag-off** for the early-exit option |
| Online style from earlier blends in the same set | `picker_1119b.style_feats` (n, leftover bars, cue relative to drop, overlap) | `triple_feats` calls `base_feats` only, not `style_feats` | not used | **measured / coded, unused by joint** (cheap) |
| Per-DJ identity | `dj` on every row, 39 DJs in accepted features (KushSessions 578 of 1,339), 54 DJs in the manifest | used only to group CV (`export` stores `djs`), not as a feature | not used | **measured-unused** as a feature; leave-DJ-out CV is correct and should stay |
| Track BPM | `track_a.bpm`, `track_b.bpm` on all 1,339 | unused | unused for placement | **measured-unused** |
| Pitch / tempo ride | incidental control-curve stretch; no per-bar pro pitch curve | unused | `pitch_shift_semitones=0`; `drumstretch` not default | **not captured** (BPM delta is the only hint) |
| Key / harmonic | none in corpus_v2; 77 chroma estimates in `eval/sets/*.json` | unused | hard `camelot_ok` filter | **not captured** on the 1,339 |
| Track order, energy arc, set pacing | chapters for 159 admitted mixes; `pro_profile` energy_arc and track_time on 4 sets | unused (blend-level only) | `plan_search.search` does not train on pro sequences; `energy_step` is stored on the pair row and never added to the cost | **measured-unused** |
| Vocal-over-vocal | `vocal_active_frac_overlap` on 77; stem overlap on our crate | unused | hand `VOCPEN` | **partly measured-unused** |
| Loudness / gain staging | `real_blend.level_db`, `energy_delta_db`, `overlap_level_db`; entry-step cap `STEPMAX` / N1; `LEVEL_COMP` off | unused | hard step cap; `LEVEL_COMP` off | used as a **veto / cap**, not a learned ride. Control curves found no clear per-bar gain riding. |
| Filter sweeps, FX, spinbacks, cuts, doubles | coarse tags on 77; `techniques.MENU` mostly `supported=False` | unused | echo-out and phrase loops only, hand caps | **not really captured** on the 1,339 |
| Loops / re-cues | control_curves: no clear loops in 5 reliable fits; no loop labels in corpus_v2 | unused | `lx`/`la`/`ab` with hand pens | **not captured** in the big corpus |
| Drop-on-drop | 26% tag on 77; `DROP_SWAP` flag (thin intro → cue the drop onto the bass swap) | exempt, off | off | **flag-off**, small research path |
| Mid hold (incoming mids quieter than highs until the bass arrives) | `research_1125/bandlag.py` compared pro `deck_levels` to our renders | unused | `MID_HOLD` off, hand `MID_HOLD_DB=6` | belongs with `BAND_EQ` rather than a new constant |
| `BASS_WAIT` | delay the outgoing low cut until incoming bass is present (`bass_wait.py`) | exempt, off | off | **flag-off**; also part of the EQ / bass-handoff work |
| Cue-point model | `cue_model.json`, trained on Raveform (`cue.py`, logistic on per-bar dB) | unused | `CUEW` default 0, "off until the listener hears the A/B" | **flag-off**, already trained |
| Learned window ranker v0 | `learned_ranker.py` / `train_ranker_v0.py`; uses `rise_tail` only to label snap/hold/tail options (`pro_labels_from_feat`) | exempt; this is a separate older ranker | `RANKER=0` | **flag-off**. Do not revive in parallel with the joint picker. |
| Phase pairing priors | `results/phase_priors.json` from 27 train transitions (`analyze_pro_phases` / `structure.load_priors`) | unused | `phase_pair_cost` default `PHASEW=0`; `LINGERW=0.15` is on | small old sample; corpus_v2 sections already feed the joint picker |
| Spectral collision score | `spectral_score.py`, calibrated in `src/calib/spectral_vs_pro.py` | unused | used only if `FADE=graphcut` (`fade_graphcut.py`), which is off | **flag-off** research fade |
| `WINDOW_PLANNER`, `SNAP_IN`, `TAIL_SHALLOW` / `TAIL_EXIT`, `ENERGY_STAB` | research flags, some locked to pro p95 hole rates | exempt or unused | off | leave off until a flagged eval wins; do not hand-tune |
| Talk / MC / speech-only | `talk_signals.py` (level dip, kick absence, syllabic modulation, inaSpeechSegmenter, STT coherence) | not a blend feature | exclusion of the stretch, not the whole mix | **correctly used for exclusion**, not a learning gap |
| Locate quality (z, cc) | stored on every cue | unused | unused | low audible impact; maybe a training-weight later |
| Official 33 held-out pairs | protected, eval-only (`corpus_v2` split note) | never featurized (correct) | unused for training (correct) | keep locked |

## Track-selection planner vs pro set order

The planner that orders the crate is `plan_search.search` (and a pinned `ORDER` when a mix freezes the sequence). It knows Camelot neighbours, a stored but unused `energy_step`, vocal clash, predicted structure, your pair ratings, and two loved tracks. It does not fit those costs to pro set sequences.

What we could learn from the 159 chaptered admitted mixes, without new downloads:

- opener / closer habits and typical track counts (chapters already have length)
- adjacency: which kinds of track follow which (once we attach key, energy, and vocal density to each chapter)
- set-level energy arc and pacing (the 4-set profile already shows 5–11 dB arcs and very different median track times by DJ)
- per-DJ length and section habits, as a prior, not a costume (the overuse rule still applies)

That work belongs in the track-selection planner and, for any placement side-effects, in the joint picker too.

## Already-coded flags that are cheaper than new research

Eval and ship, or drop, rather than re-measuring:

- `DATA_LIMITS` + `SECTION_EXIT` (queued full-plan eval)
- `BAND_EQ` (in flight)
- A per-blend fader-shape model from `rise_tail` / `deck_levels['all']`, in both engines
- `CUEW` A/B (model already trained)
- Keep writing A/B verdicts to `listener_prefs.jsonl` so the joint weight can actually turn on

`PRO_FADE`, `MID_HOLD`, `BASS_WAIT`, and `LEVEL_COMP` should not become competing hand shapes once `BAND_EQ` plus a learned fader are in place. Fold whatever they got right into that model, then retire the extra flags.

## Recommended order after the EQ work

1. Learned per-blend **fader** curve from `rise_tail` / `deck_levels['all']`, both engines, same ship rule as `BAND_EQ`.
2. Finish the **DATA_LIMITS + SECTION_EXIT** eval and ship if it wins (length and early exits).
3. Extract **keys** (and keep BPM) onto the 1,339, then replace the hard Camelot ban with a priced pro compatibility term in both the pair table and the joint features.
4. Measure **vocal overlap** on the 1,339 the same way we measure deck levels, and price `VOCPEN` from that rate.
5. Learn **set order / energy arc** from the 159 chapter tracklists for the track-selection planner.
6. Only then spend the larger effort on **pitch-ride extraction** and on unsupported techniques (doubles, cuts, filter sweeps), which need new engine moves as well as labels.

Parameters stay learned, not hand-coded. Pros stay the gold standard. Anything that ships on the default also goes into the joint picker.
