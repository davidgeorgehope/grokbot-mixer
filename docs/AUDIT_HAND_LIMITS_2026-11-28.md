# Hand-coded limits that restrict the options the planner sees (audit, 2026-11-28)

Proposal only, except limit 1 (behind `SECTION_EXIT=1`, off by default). Pro numbers: 1339 transitions in `protrans/corpus_v2/features` (`replica/sectexit/pro_exit_stats.py`, `audit_bind.py`).
Dev/fresh numbers: the current default (ridegate) picks on dev-27 (`joint_work/measure_dev27_base27.json`) and the 18-pair fresh ukf mix (`gate_ckpt/n1126f_rgdef.jsonl`).

| # | limit | where | how often it binds | proposed data-driven replacement |
|---|---|---|---|---|
| 1 | outgoing must play >= 96-X bars AND reach at least half of its remaining bars before the exit (`emin`) | `mix_simple.py:341-343`, `plan_search.py:269-270` (`_emin`) | pro: 19.6% of exits START before half way; 7.8% of pro blend ends fall below emin(ia=0). Dev default: 1/27 picks below it, fresh 0/18. In Mix 11 it removed every pre-breakdown window for Memory Lane (entered at bar 48, so emin=144). | DONE behind flag: section-supported early exit, priced by the pro rate (8.4%), capped per plan. Next: learn the exit-bar distribution per section type instead of any bar floor. |
| 2 | blend length set {XBARS=32, 16} (plus 8/12/... only injected by the picker) | `mix_simple.py:23, 368` | default picks X=16 on 27/27 dev and 18/18 fresh pairs; 0 picks at 32. Pro overlap (both decks above -12 dB): p25 6.9, median 12.3, p75 20, p90 29 bars. | make length a learned per-pair output over 8..40 (JOINT_PICKER already tests 8/16/32). |
| 3 | latest exit is free, earlier exits pay `LW=0.4` per skipped bar | `mix_simple.py:469, 522` (`skipped=(e_max-ea)+ib`) | exit == e_max on 10/27 dev and 9/18 fresh picks (37-50%). Pro exit at >=93% of the track: only 25%; median 70%. | drop the linear skipped-bars cost; use -log of the pro exit-position density (conditioned on section). |
| 4 | exit grid 16 bars, incoming cue grid 0..80 step 16 | `mix_simple.py:371-373, 448-462` (`range(e_max,emin-1,-16)`, `range(0,min(81,..),16)`) | pro incoming cue > 80: 9%; > 64: 15%; within 2 bars of the 16 grid: only 73% (cue) and 64% (exit start); 82% within 2 of the 8 grid. Dev/fresh picks never have ib > 64. | candidates from section boundaries (drop starts/ends, phrase starts on the 8 grid) not a fixed 16 grid and 80 cap. |
| 5 | plan test: >= 70% of blends must reach the outgoing outro | `plan_search.py:487, 521`, `src/build_qa/test_release_structure_tail.py:24` | pro: only 38% of blends reach the outgoing outro by blend end (24% start in the outro). | calibrate to the pro p5-p95 band (project rule: calibrate to pro p95, not by hand). |
| 6 | plan test: >= 1/3 of blends land the incoming drop at the blend end | `plan_search.py:479, 508, 521`, test line 26 (`DROP_FRAC`) | pro: 16% land within 8 bars of the incoming drop 1 at blend end. | same: pro-calibrated band. |
| 7 | loop penalty 40, loop-out 50, short blend 6 | `mix_simple.py:44 (LXPEN), 522 (LOOPPEN, SHORTPEN)` | loop kinds never appear in dev/fresh default picks (0/45). | fold into a learned family prior (pro loop rate). |
| 8 | pair table keeps the top K=40 windows | `plan_search.py:224, 252` (`TABLE_K`) | Mix 11 Memory Lane: pre-breakdown windows existed only because ia=0; sorted below K otherwise (SECTION_EXIT now keeps its best 4). | rank by the learned model, keep per-family floors, not a fixed K. |
| 9 | e_max = outro/tail point, OUTMAX per-plan cap | `mix_simple.py:341, 55` | e == e_max is the modal pick (see 3). | exit-position model per track from sections. |
| 10 | hard-ish pens: HARDPEN 60 (N1 3 dB step / O1 >=8 bars), BOTHMIN 11 (8 in plan_search), SEAMMAX 2, HOLE_DB -31, MELMAX 8, ENTRY_CLIFF_DB 8, E4_BARS 12, BOFFMAX 8 | `mix_simple.py:517-520`, `plan_search.py:15-25, 69, 186` | not measured here; ENTRY_CLIFF_DB 8 and E4 12 caused the Memory Lane rejections. | each to its pro p95 on the real-blend measure (existing rule), with the section type as a covariate (breakdown/drums-only are not lulls). |
| 11 | planner cost weights PROW 0.15, X16PEN 30, COVPEN 50, FRESHPEN 5, REUSEPEN 30, DRIFTPEN 2 | `plan_search.py:17-61, 341-346` | n/a | fit weights from the listener's ratings plus pro likelihood, one at a time. |

## Replacements (2026-11-28 ~9 AM ET, the listener "Good let's fix this shit up"), umbrella flag `DATA_LIMITS=1`, rollback `DATA_LIMITS_OFF=1`

Code: `src2/data_limits.py`; pro tables `protrans/replica/datalimits/data_limits_pro.json` (`pro_limits_stats.py`). Off by default; `rules.json` untouched.

| # | status | what replaced it |
|---|---|---|
| 2 length | DONE (flag) | engine tries 16/24/32 (was 32/16) and pays UNIT·-ln(p(X \| incoming intro length)/max p) instead of SHORTPEN (mix_simple) / X16PEN·(X<32) (plan_search). Pro mix measured like-for-like (pro real_blend overlap vs our crossfader's measured overlap per X: 16 bars -> 10.1): 8 25%, 16 26%, 24 18%, 32 31%. 8 bars is not offered: `swap_at` needs >= 12 bars and guardrail O1 (both audible >= 8 bars, a hard check, not moved) prices it out. |
| 3 exit cost | DONE (flag) | LW·(e_max-e) replaced by UNIT·-ln(p(unplayed-bars bin)/max p); pros leave at the tail 39%, 48-80 bars early 31%. Incoming-side LW·ib kept (next: pro cue-position prior). |
| 4 cue grid | PARTIAL (flag) | 'n' cues also every 16 bars up to the incoming drop and at drop-X (was capped at bar 80). 8-bar exit grid not done. |
| 5 outro 70% | DONE (flag) | floor = pro per-mix p5 (71 pro mixes with >= 8 blends) = 0.0 (median 0.31). Same in `src/build_qa/test_release_structure_tail.py`. |
| 6 drop 1/3 | DONE (flag) | floor = pro per-mix p5 = 0.0 (median 0.125). Explicit DROP_FRAC env still wins. |
| 7 loop pens | not done | no pro loop labels in corpus_v2; can't price without them. |
| 8 TABLE_K | not done | needs the learned ranker in plan_search; SECTION_EXIT keeps its best 4. |
| 9 e_max/OUTMAX | not done | e_max is the track's own loud tail (data); OUTMAX is an opt-in plan field. |
| 10 hard pens | not done by rule | hard checks only move by pro-p95 calibration on real blends; not changed here. |
| 11 cost weights | not done | needs the listener ratings; one at a time. |

Overuse guard: every option is priced by -ln(pro share); `protrans/replica/compare_dl.py` reports usage vs pro (length mix renormalised over 16/24/32, tail exit, outro reach, drop landing, section exit, loops) and flags anything above pro. Current default on dev-27 is above pro on len16 (100% vs 34%), tail exit (56% vs 39%), outro (59% vs 38%), drop landing (44% vs 16%).

## Standing rule (the listener 2026-11-28 9:00 AM ET): both engines get every change
Any improvement added to the default planner must also go into the joint (ML) picker (`JOINT_PICKER=1`). Enforced by `src/tests/test_joint_parity.py` + `protrans/replica/joint_parity.json` (each planning flag is `read` by the joint path or `exempt` with a reason; an unlisted new flag fails the test).

Joint port of SECTION_EXIT and DATA_LIMITS (`joint_picker.py` `triples` / `prior_nats` / `decide_live(r, env)`, `ridegate_live.maybe_apply` passes env):
- candidates: SECTION_EXIT adds drop-end exits before a breakdown (below the old play-floor bar); DATA_LIMITS adds 24-bar blends and the drop-timed cue (d1-X). The learned 8/16/32 stay.
- prices: S_adj = S - nats, nats = -ln(pro share) with weight 1 (no free parameter): length given the incoming intro, unplayed-bars bin, and the section-exit rate. The default window is priced the same way.
- usage cap: a per-pair picker has no plan, so the guard is the price plus the compare_dl.py usage-vs-pro report (every arm; anything above the pro rate is flagged). The per-plan cap stays in plan_search (ceil(rate x blends)).
- arms: dev-27 + fresh-18 for default, SX, SX+DL, joint, joint+SX, joint+SX+DL (`datalimits/run_dl_eval.sh`, queued after sx-eval-1128). Ship-it per engine: default arms vs default, joint arms vs plain joint.
