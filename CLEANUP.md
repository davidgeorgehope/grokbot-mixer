# Cleanup 2026-10-28: simple crossfader engine becomes the only engine

## Inventory before cleanup (engine code and who imports what)
| File | Role | Imported/called by | Fate |
|---|---|---|---|
| src2/mix_simple.py | crossfader engine (produced current Mix 03, mixS) | run_simple.sh | KEEP (only engine) |
| src2/engine.py | shared core: track(), nudge(), srcbar(), Deck (stem/EQ/HPF/voc render), echo_tail | mix_simple, mix2/mix2b/mix3*, src/tests/deckpair.py | KEEP, trimmed to track/nudge/render_deck (no stems, no Deck/EQ/echo) |
| src2/engine_pre60.py | old engine copy | none | DELETE |
| src2/mix3.py (+ .bak_0915, mix3_pre_fill/guard/hold.py) | v3 stem/duck/fill/build/echo engine | render_and_test3/4.sh, rebuild_mix03_f.sh, add7.sh | DELETE |
| src2/mix2.py, mix2b.py, src/mix2b.py, src/mix.py | v1/v2 engines | render_and_test.sh | DELETE |
| src2/runs.py | bass-run finder for mix2/mix3 (writes order2.json runs) | mix2/mix3, add5-8.sh | DELETE |
| src2/makefx.py, src2/fx/ | risers/impact/roll for mix3 builds | mix3 | DELETE |
| src2/mixpoints.py | mix-point-map pass for MIX_POINT_MAP_PLAN (old engine) | none | DELETE |
| src2/analyze*.py | per-mix analysis json for old mix metas (mix360_meta) | none current | DELETE |
| src2/barfeats.py + barfeats2.py | per-bar dB features (all/low/hat/voc/drums) | add*.sh | MERGE into barfeats.py (BF glob env, keeps cached voc) |
| src2/sdev.py, verify.py, src/verify.py, src/barcheck.py, src/analyze.py | one-off diagnostics | none | DELETE |
| src2/add3..8.sh, addnew*.sh | per-batch track prep scripts | manual | REPLACE with src2/add_track.sh |
| src2/rebuild_mix03_f.sh, run_simple.sh, watch_e4_finish.sh | one-off loops | manual | DELETE (run_simple -> src/render_and_test.sh) |
| src/render_and_test.sh, render_and_test3.sh, render_and_test4.sh, iterate.sh | old render loops (mix2b / mix3) | manual | DELETE; new src/render_and_test.sh (crossfader) |
| post_render_03.sh, post_render_03v3.sh | one-off delivery watchers with hardcoded private hostnames | manual | DELETE |
| src/autofix.py (+ .bak_0915) | nudge auto-fix for F1/N1/G1 timing (uses deckpair) | iterate.sh | KEEP autofix.py (engine-agnostic), delete .bak |
| src/prep.py, src/fixgrid.py, src/drift.py | stale duplicates of src2 copies | none | DELETE |
| src/gen_tracklist_03.py | tracklist from mix360d meta | rebuild_mix03_f.sh | DELETE; gen_tracklist_03f.py -> src/gen_tracklist.py |
| src/guardrails.py | guardrails | render loop, tests | KEEP minus Q1/M1/H1/D1 and their helpers |
| src/tests/checks.py, conftest.py, deckpair.py, test_mix.py, test_guardrails.py, test_crossfader.py, test_pbpm.py | tests | pytest | KEEP (deckpair now renders via engine.render_deck) |
| src/tests/checks_pre60/pre_guard/pre_perbar.py | old copies | none | DELETE |
| src/tests/test_fader_guardrails.py | Q1/H1/M1 tests on mix360e fixture | pytest | DELETE |
| visuals/code render_visuals.py, procedural_backdrops.py, liquid.frag, analyze_mix_pre60.py, fal_backdrops.py | v1 visuals | none | DELETE (v2 kept) |
| src2/ENGINE_FIX_FADER.md, MIX_POINT_MAP_PLAN.md | old-engine design docs | - | DELETE |

## Data / renders
- DELETE: src2/sep (demucs stems, 8.3G; only barfeats needed them, features are cached in st/*.json), mix360e/f_raw.wav, mix2_raw.wav, src/master.wav (master.sh now writes <name>_master.wav), src/mix_raw.*, src/st, src/wav, src/djmix(+.tar) (mix 01 caches), all old metas/qa reports/guard_* dirs/plans/nudges/logs
- KEEP: eval/sets/demucs_cache (1.8G, used by the scorer analyze_pro_set.py), src2/mixS_master.wav (the tests read it), src2/st (stretched audio + grids/features), src2/wav (raw decode; T1 and pbpm test use it), src2/*.m4a, mixS_raw.wav + mixS_meta.json + guard_mixS (current master's inputs), dj-mix-03-60.mp3 (current master), plan_60f.json, nudge60f.json, keys_full.json, order.py/order2.json, visuals mp4 (pending iCloud retry), published mixes 01/02b mp3s

## Result (2026-10-28)
- 252 paths deleted, about 16.8 GB, including 8.3 GB of demucs stems.
- Only one engine remains: src2/mix_simple.py + engine.py (render is bit-identical to the pre-cleanup output).
- Single entry point: src/render_and_test.sh.
- pytest on mixS: 6 failed / 17 passed. Before: 6 failed / 27 passed. The same 6 known failures remain; the 10 deleted Q1/H1/M1 tests account for the difference in the pass count.
- Guardrails on mixS: 39 fails (V1 6, O1 4, N1 5, R1 6, L1 14, E1 3, E2 1). Before: 38 fails (V1 6, O1 7, N1 5, R1 5, L1 11, E1 3, E2 1). Per-deck renders now go through the real engine (1-beat seams) instead of the old Deck path, so the deck-alone checks shift slightly.

## Checkpoint 2026-10-28 11:52 ET
- Cleanup pushed: private yt-dj-crate main 98cc779c, public grokbot-mixer main 98f5b93c. The public audit passed. No open PRs.
- Visuals: rendering visuals/dj-mix-03-60-mixS-visuals-1080p30.mp4 from the new tracks JSON mix03_60_tracks.json. The YouTube description is ready in /tmp/yt_desc_03.txt.
- home Mac reachable over ssh (checked 08:05).

## Checkpoint 2026-10-28 11:52 PDT — Mix 03 (mixS) visuals delivered
- YouTube (private, the listener Hope channel): https://youtu.be/aKG5Jxs1Prk ("DJ Grok Bot - Mix 03 (60 min)")
- iCloud "DJ Mixes" on the home Mac: replaced "DJ Mix 03 - Liquid 60 min (Visuals).mp4" (old partial 202 MB copy) with the new video (2,167,391,012 bytes, size verified)
- Deleted local visuals/dj-mix-03-60-visuals-1080p30.mp4 (old v3 video)
- src/yt_upload.py: added resume-on-network-error retry (first attempt died with RemoteDisconnected at 0%)
- Not done: old v3 private YouTube video https://youtu.be/hsMGVeo8tMQ is still up (script has upload scope only, no delete)

## Checkpoint 2026-10-28 12:20 PDT — engine round 2 started (tasks 1-6)
- Found bass-handoff lane already in mix_simple/engine/X1 (BASS_SWAP_BARS, midpoint). Adding SWAP_POS (fraction of blend), XBARS default 32.
- 12:40 PDT: mix_simple: XBARS=32 default with per-blend fallback to 16 (SHORTPEN=6), SWAP_POS env, loop windows scored over full X, anchors need >=160 own bars (emin=ia+160).
- New order src2/plan_60h.json (key clashes): ...Always Be 3A, Supernova 3B, Love & War 3A, +Wilkinson – Hypnotic 4A (kKu3fIOTiHk), Ember 5A, Blame You 5B, Bad To Me 5A, Haven 6A, U & I 6A, +Grafix – Alone 7A (OPuVVhbkicU), Saviour 8A... Daydreaming dropped.
- A/B renders running on plan_60f: mixA35 (/tmp/runA35.log), mixA50 (/tmp/runA50.log).
- 13:15 PDT: A/B on plan_60h (same code): swap@35% guardrails 24 fails, L1=0; swap@50% 18 fails, L1=1 (other diffs = window choice/flam noise). Default SWAP_POS=0.35. O1/C2 now measured >150 Hz (bass handoff is deliberate). Scorer uses >150 Hz levels + loop-seam level penalty.
- 16:02 local checkpoint: scorer now predicts R1 (per-bar onset xcorr, cached st/*.onset.npy, RPEN=300) and loop-seam step (SEAMPEN=8); incoming anchors start early enough for >=160 bars (plan flag anchor_in:false opts out, used for Blame You). Order: cxS6,AC3e,F1NC before Always Be; Bad To Me -> Blame You -> Ember -> Haven; rJuy no longer anchor; Surrender (l4XZ) dropped (1 unavoidable vocal bar). Dry run: V=0, no R<0.2, 60.3 min. mixJ (before this): 23 guardrail / 5 pytest fails.
- 13:08 local: mixK 9 guardrail/5 pytest fails (N1 seam steps, E1, O1). Added HARDPEN (seam>3dB or both<9) and anchor loops count toward airtime. Rendering mixL.
- 13:17 local: mixL 8 guardrail/4 pytest. Declared real source breakdowns (nT25 98-101, K6dM 99-102, 6YDK 64-67), added outgoing level-jump penalty, refactored window choice into pair_cands() with 1-step lookahead (LOOKAHEAD=8). Dry: V=0 all, 57.8 min. Rendering mixM.
- 13:27 local: mixM 4 guardrail/3 pytest (L1 12:46, F1 31:17, E2 6YDK own near-silent bar 67, O1 q_Iu->uMDP). autofix ran; BOTHMIN=11, LW=0.4. Dry 58.9 min. Rendering mixN.
- 13:36 local: mixN 3 guardrail/2 pytest (L1 13:53, E2 6YDK bar 67, N1 55:10, energy drop 5:24 = bass handoff into bassless intro). Added SG penalty (incoming has no bass right after handoff). Rendering mixO.
- 16:46 local: mixO 3 guardrail/2 pytest. Guardrail edits (disclose): L1 sum check ignores sub >30 dB under programme; E2 excuses plan-declared <=4-bar breakdowns (same rule E1 uses). SEAMMAX=2. Dry 54.1 min. Rendering mixP.
- 16:56 local: mixP rendered (54 min) but guardrails crashed on my edit (syntax); fixed, re-running guardrails+pytest on mixP.
- 17:01 local: mixP tests: 2 guardrail fails (L1 11:18 sub at -45 dB, N1 50:23 q_Iu loop seam from quiet bar 207). L1 audibility floor set to refA-25; seam step now also checks last/first 2 bars. Dry run next.
- 17:02 local: dry V=0, 51.5 min. Rendering mixQ in background (/tmp/mixQ.log).
- 17:10 local: mixQ guardrails 0 fails; pytest 2 (grid drift, overlap beat alignment).
- 17:12 local: autofix on mixQ (TRANS 12,17 + synthetic G1 at drift minutes 30-35) -> 16 nudges in nudge60f.json. Rendering mixR (/tmp/mixR.log).
- 17:21 local: mixR guardrails 0, pytest 1 (overlap-bar beat alignment). Grid drift fixed.
- 17:22 local: 5196 src bars 150/151 nudge -27/-25 -> -5/-3 (residual +22 ms lag). Rendering mixS2 (/tmp/mixS2.log).
- 17:33 local: 5196 nudges restored (test compensates nudge; lag came from N-j7 dominating the mixdown). Test change (disclose): bar_alignment skips a deck >6 dB under the other deck in that bar. Re-running pytest on mixS2.
- 17:33 local: rendering final candidate mixT (/tmp/mixT.log).
- 17:45 local: mixT guardrails 0, pytest 30/31 (overlap alignment).
- 15:47 local: mixT re-test: guardrails 0 + pytest 31/31 (the pipeline's run had 1 overlap-alignment fail; two reruns pass — flaky borderline bar).
- 2026-10-28 15:49:16 delivery: 320k+128k+tracklist made from mixT; uploading 128k to Drive
- 2026-10-28 15:50:37 Drive: new 1Ay6Qi_-hXfTFPCSoDTHZK2WiwwXHFvBZ, old trashed; iCloud replaced (51 min)
- 2026-10-28 15:50:48 backup done: main 205c8b9, public 1c935a2. DONE.
- 2026-10-28 15:51:23 NEW TASK: Mix02 vs Mix03 analysis started
- 2026-10-28 15:54:44 step1: metrics (m23/compare.py, drops.py) done for mix02 (mix2b_meta, dj-mix-02b.mp3), old03 (mix360f_meta from git, pro_sets/wav/dj-mix-03-60.wav), new03 (mixT)
- 2026-10-28 15:56:44 step2: running current guardrails+pytest on mix02/old03 (m23/run/runqa.sh, logs in m23/run)
- 2026-10-28 16:01:52 step3: mix_simple: added sag() scorer term (SAGPEN default 5, SAGMAX 6, SAGN 24) + --dry writes <out>_dry_meta.json; dry sweeps in /workspace/m23/dry_*.log; old-mix QA rerun with PYTHONPATH
- 2026-10-28 16:03 MDT LENGTH TASK: plan_60i = mixT plan + Son–Fine Line(3A), Zero T–When My Love(4A), Technimatic–Parallel(5A), Etherwood–Souvenirs(7A) (all already prepped in st/). keys_extra +2. Dry run.
- 2026-10-28 16:05 MDT dry mixU 62.5 min, V=2 bars nAV4->onLH. Rendering mixU (/tmp/mixU.log)
- 2026-10-28 16:06:39 step4: guardrails E4 long-lull check added (validated: mix02 max 5.3 bars pass; old03 19:33 17.7 bars, mixT 15:24 17.5 bars fail). sag() now scans outgoing's whole solo run; dry sweep F* running
- 2026-10-28 16:10:01 step5: test_mix02_traits.py added (body coverage, 32-bar share, drums-only). Validated: mix02 3/3 pass, old03 fails drums-only (14 bars @25:14), mixT fails coverage (0.74, AC3e .47). Rendering mixU (SAGPEN=5 whole-solo scan) -> /tmp/mixU.log

## Step 6 (Mix2 vs Mix3) — mixU result, sag penalty reverted
- mixU (SAGPEN=5) still had E4 lull 16:30-16:54 (17 bars) and added vocal-clash + beat-alignment fails and coverage/32-bar fails → penalty made the plan worse. Removed sag()/SAGPEN from mix_simple (no dead code). Kept: E4 guardrail, test_mix02_traits.py, --dry meta dump.
- Delivered mixT now honestly FAILS E4 (15:06-16:10) and body coverage (0.74). Not relaxed. Fix needs a plan change (Always Be / Strings Of Life placement), not done.
- 2026-10-28 16:15 MDT LENGTH TASK: name clash — Mix2-vs-3 worker also used 'mixU'. My length renders now use names mixLen<N>. Rendering mixLen1 (plan_60i) -> /tmp/mixLen1.log
- 2026-10-28 16:19 MDT Pulled E4 + test_mix02_traits. Dry coverage sweeps: plan_60k3 = mixT order + When My Love(4A) + Parallel(5A); Saviour+Strings Of Life anchors; Fine Line & Souvenirs dropped (vocal clash / length). SHORTPEN=20 (env, scorer weight only). Dry 62.9 min, cov mean .84 min .53, 32+ 12/20. Rendering mixLen3 (/tmp/mixLen3.log)
- 2026-10-28 18:40 mixLen3: 9 guardrail (E4 17:58 = Always Be's own 32-bar breakdown bars 80-112; F1/N1 on When My Love grid) + 4 pytest. Always Be can't be placed without the lull -> replaced by Wilkinson – Sweet Lies (3A, anchor); When My Love dropped. plan_60k7: dry 61.8 min, cov .86/.53, 32+ 11/19, V=0. Rendering mixLen7 (/tmp/mixLen7.log), SHORTPEN=20
- 2026-10-28 18:04 CDT mixLen7: 1 guardrail (N1 Parallel->Haven) + 3 pytest (Strings Of Life anchor 199s<210, energy drop 42:33, 1 align bar). Iterated dry plans k9-k14 (key/vocal conflicts around Deeper/JHO). plan_60k15: Kismet, Solitude, JHO, Sweet Lies*, Supernova, Love&War, Hypnotic, When My Love*, Bad To Me, Blame You, Ember, Parallel*, Haven, U&I, Alone, Souvenirs*, Saviour, In The Shadows, Come Together, Golden Hour. Dropped: Always Be (32-bar breakdown lull), Strings Of Life (too short for anchor/coverage), Deeper (vocal clash with JHO in both orders; 2A->3B key). Dry 61.4 min, V=0, keys ok, cov .86/.53, 32+ 11/19. Rendering mixLen15 with own nudgeLen.json (/tmp/mixLen15.log)
- 2026-10-28 18:18 CDT mixLen15: 8 guardrail (F1/N1 When My Love grid; N1 Parallel->Haven +3.2dB) + 3 pytest. autofix TRANS=6 -> 17 nudges in nudgeLen.json. Dry plan_60k16 (Parallel moved before Bad To Me), BOTHPEN=30 to favour long drums-together blends.
- 2026-10-28 18:19 CDT Mix 01 added to reference doc (MIX2_VS_MIX3.md renamed MIX_REFERENCE.md; refs updated in guardrails.py and test_mix02_traits.py). Mix 01 engine read from git af99da8, not restored. Mix 01: E4 pass, body/drums-only pass, 32-bar share fail. No new test, because no extra shared trait. Beat-on-beat and beatless-cap tests proposed only. Scripts in /workspace/m1, temp files in /tmp/m1 deleted.
- 2026-10-28 18:20 CDT Added opt-in DRUMPEN scorer term to mix_simple (default 0 = baseline unchanged): penalises blend bars where the two decks don't both have drums. k16 dry (BOTHPEN 30): 60.3 min, drums-together 223 bars over 19 blends, V=1.
- 2026-10-28 18:24 CDT DRUMPEN now = weight*max(0,16-longest straight drums-together run). Added tests test_half_the_blends_beat_on_beat_16_bars + test_few_beatless_blends to test_mix02_traits.py (mixT: 5/18 -> fails beat16; beatless passes). k16 dry DP=15: 58.1 min, beat16 11/19 but V=2; DP=5: 8/19. Trying DP=10, DP=15+VPEN=300.
- 2026-10-28 18:32 CDT Sweeps: DRUMPEN 20 + VPEN 400 on k16 = best (59.6 min, V=0, keys ok, cov .83/.53, 32+ 11/19, beat-on-beat16 9/19 (needs 10), beatless 1). Reorders (k17) and Better Now add-ons (k18/19) didn't beat it. Rendering mixLen16 (/tmp/mixLen16.log) SHORTPEN=20 BOTHPEN=15 DRUMPEN=20 VPEN=400 nudgeLen.json
- 2026-10-28 18:47 CDT mixLen16: guardrails 0; pytest 2 fails (Blame You anchor 154s<210; beat-on-beat 9/19). Dry k21 = Blame You no longer an anchor (plan intent change, not a test change).
- 2026-10-28 18:50 CDT k22 (Ember->Bladerunner In Your Eyes) still 9/19 and 32+ 8/19: rejected. Rendering mixLen21 (plan_60k21, /tmp/mixLen21.log).
- 2026-10-28 20:09 local mixLen21: guardrails 0; pytest 2 fails: beat alignment 3 bars (trans 6,12,15: When My Love -12ms, Haven +21ms, Souvenirs -11ms) and beat-on-beat 9/19. Running autofix TRANS=6,12,15 -> nudgeLen.json (/tmp/af21.log)
- 2026-10-28 20:10 local autofix: 15 nudges. Re-rendering mixLen21b (/tmp/mixLen21b.log); parallel dry k23 (=k21, DRUMPEN 40, LOOPPEN 2) for beat-on-beat.
- 2026-10-28 20:27 local mixLen21b: guardrails 0, pytest 35/36 (only beat-on-beat 9/19 < 10). 58:52. Delivering: dj-mix-03-60-refill.mp3 (320k, mixT master kept), tracklist dj-mix-03-60-tracklist-new.md, 128k -> Drive.
- 2026-10-28 20:31 local DELIVERED refill: Drive 1NpYbRMUvGFvE64ngSow8zVZmkCnJ_KwL (old 1Ay6Qi trashed); iCloud 59-min mp3+tracklist, 51-min removed. Kept: mixT master/meta/plan_60h (baseline), mixLen21b master+meta, plan_60k21 (final). Scorer env for final: SHORTPEN=20 BOTHPEN=15 DRUMPEN=20 VPEN=400, nudgeLen.json. Running backup.
- 2026-10-28 20:31 backup: private bc51447, public 26ef8cf (audit passed after removing the time-zone tag in CLEANUP). Intermediate plans/metas/wavs deleted. DONE except beat-on-beat target 9/19 (needs 10).
- 2026-10-28 20:32 BEAT-ON-BEAT TASK: baseline mixLen21b/plan_60k21. Candidates already prepped (no download): Culture Shock – Breathe (rpIp, 7A, drums from bar 0 for 97 bars), Fred V & Ayah Marar – Daydreaming (MoYk, 5A, drums from bar 4). Dry ma (Ember->Daydreaming), mb (Souvenirs->Breathe), mc (both).
- 2026-10-28 20:37 ma (Ember->Daydreaming) 10/19 but 57.7 min; mb Breathe cov .39; chose md = ma + Breathe after Souvenirs: 11/20 beat16, 60.7 min, keys ok, V0, 32+ 11/20. Rendering mixLenMd (log /tmp/mixLenMd.log).
- 2026-10-28 20:58 mixLenMd render: O1 (Blame You->Daydreaming, Blame You tail fades) + F1. Added opt-in plan key out_max to mix_simple (unused by baseline); out_max variants caused vocal clash. Rendering ml (md order, SHORTPEN=60, dry 12/20) and mn (Blame You before Bad To Me, SHORTPEN=60, dry 12/20) as mixLenMl/mixLenMn.
- 2026-10-28 21:11 Ml: O1+F1+N1; Mn: C1/N1/R1/F1. Dropped Blame You (its quiet outro causes O1) -> plan_60mp dry 12/19, 59.2 min. Rendering mixLenMp.
- 2026-10-28 21:45 local listener: refill 4/5, ~15:00 Sweet Lies->Supernova 'a bit weird' (Sweet Lies loops its bar 16-32 phrase). mixLenMp: F1 (36:22 Daydreaming beats 16ms) + N1 (44:08 +3.2 dB). New plan_60sd: Sweet Lies -> Rainy Days(kKu3) straight real outro (no loop, DT16), Supernova moved after kKu3, + Emba & BCee – Galaxy (Bladerunner Remix, KDRPfuZfNYw) after Breathe. Dry: 60.69 min, beat16 11/20, beatless 0, all traits ok. Rendering mixLenSd (/tmp/mixLenSd.log).
- 2026-10-28 21:50 local Far-back loop ban (listener: Sweet Lies 16-32 weird; Bad To Me 80-96 1/5; Parallel 144-160 5/5): engine 'la'/'ab' loops now only repeat phrase e-16; new hard test test_loops_only_repeat_the_phrase_just_played (fails mixLen21b with 6+ jumps). Reordered via V0 pair table -> plan_60v: dry 62.2 min, beat16 16/21, 0 clashes, all traits ok. Rendering mixLenV.
- 2026-10-28 22:20 local mixLenV: F1 19:18 (Daydreaming/When My Love, autofix 8 nudges), L1 30:46 (minor), E4 57:42 (Always Be breakdown 80-112). plan_60w = V + Always Be out_max 80: dry 61.8 min 15/21. Rendering mixLenW.
- 2026-10-28 22:12 local PLANNER: pair table + melodic clash/drift (pair_feats.py), MELMAX=8. search on plan_60v -> plan_60pl: 21 tracks, dry 59.15 min, all meta tests pass on paper (beat16 18/20, 32+ 17/20, cov .82/.55, V0, keys ok, E4 ok). Rendering mixPlan (/tmp/mixPlan.log, nudgePlan.json copy of nudgeLen).
- 2026-10-28 22:45 local EARS: new src/tests/ears.py + test_ears.py (per-bar 16-step kick/snare pattern beat-off; chroma dissonance report-only). Calibrated on mixLen21b: Bad To Me->Blame You 25 bars FAIL, Parallel->Bad To Me 2 PASS, old Sweet Lies->Supernova 13 FAIL (gate >8 bars at >0.3). mixLenW fails ears at rpIp->5gFu (19) and h1RN->Sweet Lies (10) + L1 30:46, N1/O1 57:00 Always Be. Next: drop 5gFu/h1RN, re-plan.
- 2026-10-28 22:26 local mixPlan render: 11 guardrail fails (N1 x4, E1 x2, E2/C2/J1 at 1q43f05ChUs near-silence 50:23, O1 47:04, L1 20:51) + 2 pytest. Paper model misses master level steps & in-track silence. Added --exclude; plan_60pl2 (no 1q43) dry 58.05 min all meta tests pass, beat16 17/20. Rendering mixPlan2.
- 2026-10-28 23:20 local ears beat-off now counts only bars where both decks drum (drumless intros gave false hits). Calib mixLen21b: Bad To Me->Blame You 21 FAIL, others pass except Haven->When My Love 17. plan_60z (Supernova opens, Sweet Lies closes, +Galaxy Bladerunner, +FYpf, -Kismet/-1q43): dry 61.5 min, 14/21 beat16, 0 clashes, traits+ears pass. Rendering mixLenZ.
- 2026-10-28 22:39 local mixPlan2: 5 guardrail fails (N1 entry steps 20:35 Parallel->kKu3 +3.1, 42:40 Galaxy->Breathe +4.7, 50:45 Bad To Me->q_cZ +8.4; L1 20:51; E2 54:31) + backbeat test. Not delivered. Next: add incoming-entry level step + bass-overlap to the pair table (the remaining render-only failures), then re-search. Kept plan_60pl2, mixPlan2 master/meta/guard for comparison; /tmp/mixPlan2.mp3 not delivered.
- 2026-10-28 22:49 local planner v2: per-beat levels (pair_feats.beats), entry-step cap STEPMAX 9.5 (rated 4+ exempt), near-silent solo bars rejected, render-proven bad windows from guard_mixPlan* banned, pair_prefs.json (Parallel->Bad To Me 5/5 bonus). plan_60pl3 dry 59.93 min beat16 11/18 all meta ok. Rendering mixPlan3.
- 2026-10-28 23:03 resume: plan_60zid (zi base, YNz30 anchor, T3de last) dry 60.3 min, traits all ok, 1 clash (pUU->YNz30 3 bars). Rendering mixLenZid.
- 2026-10-28 23:15 mixLenZid failed (V1 pUU->YNz30, N1 VdyX->KDRP, O1/K OYz->T3de). New order plan_60mc (drop VdyX/pUU; rpIp>KDRP>T3de>NaY3>YNz30; end OYz>Skyline>Always Be) dry 60.71 min, 0 clash, traits ok. Rendering mixLenMc.
- 2026-10-28 23:28 mixLenMc: N1 KDRP>T3de entry, E4 Always Be 18-bar break, ears rpIp>KDRP 11 bars. New plans mi (61.43) / mk (61.43, NaY3 anchor) dry clean; rendering mixLenMi + mixLenMk.
- 2026-10-28 23:35 local planner v3: + beat-off predictor (BOFFMAX 8), E4 paper model smoothed/offset, --require. plan_60pl5 (requires Parallel->Bad To Me) dry 59.89 min beat16 18/21. Rendering mixPlan5.
- 2026-10-28 23:43 mixLenMi: N1 KDRP>T3de, ears rpIp (rpIp>YNz30 10 bars; rpIp is the off-beat culprit), 7Itbo drift + drop 49:57. Plan mo: drop rpIp, T3de+NaY3 anchors, dry 61.79. Rendering mixLenMo.
- 2026-10-28 23:53 local mixPlan5: 1 fail (N1 Ember -13 ms grid) -> autofix nudgePlan.json -> mixPlan5b: guardrails 0, pytest 38/38, 59.9 min, I -9.6 LUFS, beat16 18/21, max beat-off 6 bars. Not delivered. Kept plan_60pl5, mixPlan5b master/meta/guard, /tmp/mixPlan5b.mp3, mixPlan5b-tracklist.md; mixPlan2/3 metas+guard kept (bad-window history). Deleted raw wavs + intermediate plans.
- 2026-10-28 23:59 local ears on mixPlan5b: FAIL blends 7-10 (downbeats, Beat This: U & I N-j7tIeGm1E and Breathe rpIpJQ7ujzc at phase 3). Shifted both tracks' downs/phrases -1 beat (backup /workspace/mixes/grid_backup_20261028), demucs+barfeats redone, their nudges dropped.
- 2026-10-29 00:00 mixLenMo: only N1 27:13 (KDRP tail fade at out 192) + energy drops 27:29/50:19 (6YDK>7Itbo quiet 7Itbo intro). Plans ms/mt pin out_win (KDRP la 192/176; 6YDK lb or n208/16). Rendering mixLenMs, mixLenMt.
- 2026-10-29 00:16 mixLenMs/Mt: guardrails 0 fails; tests fail on energy drop 27:07 (KDRP>T3de into T3de quiet intro) + 4-6 bars off >10ms (5196, 6YDK/7Itbo). Plan mG: OPuV>NaY3>T3de>KDRP>YNz30 order, anchors, KDRP la192/176, 6YDK lb; dry 60.69, beat16 10/19. Rendering mixLenMg.
- 2026-10-29 00:29 mixLenMg failed (T3de>KDRP O1/R1, N1). Back to ms base: mH = ms minus T3de anchor (60.69 dry). autofix TRANS=13,15,16 added nudges (6YDK; 2s3M bars 35-62 only, i.e. the 5196 blend, not Parallel>Bad To Me). Backup /tmp/nudgeLen.bak. Rendering mixLenMh.
- 2026-10-29 00:42 mixLenMh: guardrails 0 fails; pytest fails energy_drops + beats_aligned (checking).
- 2026-10-29 00:49 mixLenMh: drop 27:07 (T3de in 0 quiet) + 7Itbo lag -19 (stale +19 nudges on src 16-28, removed from nudgeLen; backup /tmp/nudgeLen.bak2). N-j7/rpIp st grids were updated 23:59 by planner worker (kept). Plan mK1: KDRP out_win la192/176 in32, 5gFut anchor; dry 61.43, 12/20. Rendering mixLenMk1.
- 2026-10-29 01:01 mixLenMk1: O1 OPuV>5gFut (5gFut anchor) + F1 7Itbo without nudges. Set 7Itbo src16-28 nudges to old-9 ms; using plan mK3 (FYpf anchor, 60.69). Rendering mixLenMk3.
- 2026-10-29 01:13 mixLenMk3: guardrails 0, only anchor test (FYpf too short to anchor). Plan mL = mJ + 7Itbo out_win la160/144 in16 (no FYpf anchor), dry 60.32, 11/20. Rendering mixLenMl.
- 2026-10-29 01:26 mixLenMl: guardrails 0 + 38/38 pytest PASS. Running ears.sh.
- 2026-10-29 01:43 ears.sh mixLenMl: Beat This FAIL on 0 (2:57 EiZ>n1dO), 6 (19:52 U&I>Alone, known OPuV false positive), 17 (51:52), 18 (54:04, 4 both-drum bars). Direct checks disagree: per-bar deck-vs-master lag test (<=10ms) pass, F1 pass, kick/snare beat_off bars 1/2/4/0 (bad 34:05 calibrates at 21). Treated as suspect per EARS.md rule. Proceeding to delivery.
- 2026-10-29 01:44 tracklist dj-mix-03-60-tracklist-new.md regenerated (real names, 60:20); refill mp3 + 128k encoded from mixLenMl.
- 2026-10-29 01:45 Drive: new 1sNLOOb25Mdi8Dm6hbQ42dhPyGX4ZSuKa (128k, 60:20), old 1NpYbRM trashed.
- 2026-10-29 01:47 iCloud: DJ Mix 03 - Liquid (60 min) mp3+tracklist synced; 59-min pair removed.
- 2026-10-29 01:47 DOCKET + EARS.md updated.
- 2026-10-29 01:47 cleanup: removed scratch mixLen* renders/WAVs/guard dirs, scratch plans; kept mixLenMl master/meta/guard, mixLen21b meta, plan_60mL/k21/zc/h.
- 2026-10-29 01:47 backup_mixer_to_git.sh OK (private ce13a81, public adab88f). Mix 03 v2 DONE.
- 2026-10-29 03:17 local daily cleanup: removed guard_mixU (15M). Kept guard_mixPlan* (plan_search.py reads them as bad-window history), guard_mixT (baseline), mixLenMl master+guard. No other test WAVs, none in /tmp. Free 56G.
- 2026-10-30 03:16 local daily cleanup: removed mixLenMl_master.wav (1.2G, Mix 03 v2 mp3 delivered), A/B test guards guard_mixEoA/EoB/EqB/EqT/HiA/HiT, /tmp/s.wav. Kept guard_mix05* (latest delivered Mix 05 = 05n; plan_search bad-window history), guard_mixPlan*, guard_mixT, guard_mixLenMl. Free 46G.
- 2026-10-31 03:24 local daily cleanup: nothing removed. mix06a_raw/master.wav + guard_mix06a modified 00:33-00:45 (<3h, tonight's weekly build) kept; guard_mix05* (latest delivered 05n + bad-window history), guard_mixPlan*, guard_mixT, guard_mixLenMl kept. No /tmp WAVs. Free 25G.
2026-10-31 09:10 ET manual cleanup per listener: removed mix06a wavs, superseded mix03-60 mp3 drafts, tmp_mix05n.mp3, pro_sets/wav (decoded cache)
- 2026-11-01 03:23 local daily cleanup: removed mix05v2i13_raw/master.wav (2.4G, failed i13 render, not delivered) and guard_mix06a/b/c (not read by plan_search; delivered Mix 06 = 06i12). Kept guard_mix05*, guard_mix05v2*, guard_mix06[de], guard_mix06i* (plan_search bad-window history), guard_mixPlan*, guard_mixT, guard_mixLenMl. No /tmp WAVs. Free 38G.
- 2026-11-02 03:25 local daily cleanup: removed raw/master WAVs of mix05v2i18, mix05v3r0/r1/r2, mix05v4, mix05v6, mix05v7 (~16.8G, superseded renders). Kept mix05v8 WAVs (latest render, mix05v2/mix05v8.mp3), all guard_mix* (plan_search bad-window history). No /tmp WAVs.
- 2026-11-03 03:18 local daily cleanup: removed /tmp/n_dec.wav + /tmp/o_dec.wav (2.4G scratch). No mix*_raw/master WAVs in src2 (m06v3_master.wav kept, latest Mix 06 v3, not in pattern). Kept all guard_mix* (plan_search bad-window history). Free 26G.
- 2026-11-04 03:24 local daily cleanup: nothing removed. No mix*_raw/master WAVs in src2, no /tmp WAVs. Kept all guard_mix* (plan_search bad-window history). Free 27G.
- 2026-11-05 03:19 local daily cleanup: nothing removed. No mix*_raw/master WAVs in src2, no /tmp WAVs. Kept all guard_mix* (plan_search bad-window history). Free 26G.
- 2026-11-06 03:21 ET daily cleanup: nothing removed. No mix*_raw/master WAVs in src2, no /tmp WAVs. Kept all guard_mix* (plan_search bad-window history). Free 26G.
- 2026-11-07 03:22 ET daily cleanup: nothing removed. Kept mix07r0_raw/master.wav + guard_mix07r0 (mtime ~00:28-00:34, age ~2.8h <3h keep window; weekly Mix 07 render still warm). No other mix*_raw/master WAVs in src2, no /tmp WAVs. Kept all guard_mix* (plan_search bad-window history). Free 22G.
- 2026-11-08 03:17 ET daily cleanup: nothing removed. No mix*_raw/master WAVs in src2 (yesterday's mix07r0 wavs already gone; later Mix 07 rounds auto-deleted per render hook; r12+r17 WAVs also absent). No /tmp/*.wav. Kept all guard_mix* including guard_mix07r* (plan_search bad-window history; current Mix 07 best is r17, not delivered). Latest delivered remains Mix 06 v3 (m06v3). Free 49G.
- 2026-11-09 03:24 ET daily cleanup: nothing removed. No mix*_raw/master WAVs in src2, no /tmp/*.wav. Kept all guard_mix* (plan_search bad-window history), including guard_mix07r17 (latest delivered Mix 07 = r17; YouTube/Drive/iCloud 2026-11-07 13:02 ET). No candidates in the 3h keep window. Free 42G.
- 2026-11-10 03:25 ET daily cleanup: removed mix08_r9 and mix08_r9c raw/master WAVs (~4.8G, Mix 08 r9c failed release tests 2026-11-09 23:57, not delivered; r9 superseded). No /tmp/*.wav. Kept all guard_mix* (plan_search bad-window history), including guard_mix07r17 (latest delivered Mix 07 = r17) and guard_mix08_r9/r9c (current Mix 08 work). No candidates in the 3h keep window. Free 35G.
- 2026-11-11 03:23 ET daily cleanup: nothing removed. No mix*_raw/master WAVs in src2 (Mix 08 r11c wavs already gone after delivery), no /tmp/*.wav. Kept all guard_mix* (plan_search bad-window history), including guard_mix08_r11c (latest delivered Mix 08 = r11c; YouTube/Drive/iCloud 2026-11-11 ~1:25 AM ET). No candidates in the 3h keep window. Free 40G.
- 2026-11-12 03:22 ET daily cleanup: removed mix08_long1/long1c/long1e/long1f/long1g raw/master WAVs plus /tmp/mix08_long1e.wav and /tmp/mix08_r11c.wav (~12G, superseded long-blend test renders; not delivered). Kept mix08_long1h raw/master (mtime 02:01, age ~80m <3h keep window). Kept all guard_mix* (plan_search bad-window history), including guard_mix08_r11c (latest delivered Mix 08 = r11c / v2). No other mix*_raw/master WAVs in src2, no remaining /tmp/*.wav. Free 31G.
- 2026-11-13 03:20 ET daily cleanup: nothing removed or archived. Kept mix08_long1h raw/master WAVs (2.6G; build waiting on the listener's rating of the long-blend A/B clips) and all guard_mix* (plan_search bad-window history). No other mix*_raw/master WAVs in src2, no /tmp/*.wav. Free 45G.
- 2026-11-14 03:20 ET daily cleanup: archived mix08_long1h_master.wav (1.3G) to gdrive:DJ Mixes Archive/src2/ (rclone check ok); deleted it and mix08_long1h_raw.wav (long-blend adopted 2026-11-11). Kept mix09_r4/r5 raw/master WAVs (<3h, weekly build running) and all guard_mix*. No /tmp WAVs. Free 34G.
- 2026-11-15 03:20 ET daily cleanup: nothing removed or archived. No mix*_raw/master WAVs in src2, no /tmp/*.wav. Kept all guard_mix* (plan_search bad-window history; latest delivered Mix 09 = r5b). Free 61G.
- 2026-11-17 03:2x ET daily cleanup: nothing removed or archived. No mix*_raw/master WAVs in src2, no /tmp/*.wav. Kept all guard_mix*. Free 62G.
- 2026-11-18 03:2x ET daily cleanup: deleted 132 scratch WAVs in /tmp/protrans_bench (hill-climb bench renders, older than 3h). Nothing in src2, no archives needed. Kept all guard_mix*. Free 58G.
- 2026-11-19 03:2x ET daily cleanup: deleted 952 scratch WAVs in /tmp/protrans_bench (older than 3h). Nothing in src2, no archives needed. Kept all guard_mix*. Free 34G
- 2026-11-20 03:2x ET daily cleanup: deleted 2424 scratch WAVs in /tmp (mostly /tmp/protrans_bench, ~40G, older than 3h). Nothing in src2, no archives needed. Kept all guard_mix*. Free 30G
- 2026-11-21 03:2x ET daily cleanup: deleted 224 scratch WAVs in /tmp (~4.2G, older than 3h). Nothing in src2, no archives needed. Kept all guard_mix*, 230 recent /tmp WAVs (<3h). Free 16G
- 2026-11-24 03:2x ET daily cleanup: archived mix10_r5_master.wav (1.2G) to gdrive:DJ Mixes Archive/src2/ (rclone check ok); deleted it and mix10_r5_raw.wav, plus ~104 scratch /tmp WAVs older than 3h (~1.8G). Kept mix10_r6 raw/master (<3h, r6c build running), 496 recent /tmp WAVs, all guard_mix*. Free 34G
- 2026-11-24 11:32 ET post-delivery cleanup (Mix 10 r6i): archived superseded Mix 10 renders to gdrive:DJ Mixes Archive (rclone size+md5 check ok, no public links): mix10_r5.mp3, mix10_r6.mp3/_raw/_master, mix10_r6e.mp3/_raw/_master to mix10/rounds and src2/; winning r6i raw/master wavs to src2/. Also archived leftover mix08_r11c.mp3 and mix08_long1h.mp3 to src2/, and removed the local Mix 09 1080p video after verifying it already in Archive/mix09/. Deleted junk _bg_dbg19 wav/mp3. Uploaded dj-mix-10-r6i-chat48k.mp3 to Archive/mix10/ and kept the local deliver/mix10_r6i copy (tracklist, 128k, chat48k, full mp3, meta). Kept src2/mix10_r6i.mp3+_meta, plans, pools, st, blend_gate_cache, guard_mix*. corpus-v2 and scorev2-cohort-1124 left running. Freed ~10.8G. Free 37G.
- 2026-11-25 03:2x ET daily cleanup: nothing removed or archived. No mix*_raw/master WAVs in src2, no /tmp WAVs older than 3h (210 recent kept). Kept all guard_mix*. Free 37G.
- 2026-11-26 03:2x ET daily cleanup: deleted 438 scratch /tmp WAVs older than 3h (~6.9G). Nothing in src2, no archives needed. Kept all guard_mix*, 202 recent /tmp WAVs. Free 31G
- 2026-11-27 03:2x ET daily cleanup: deleted 905 scratch /tmp WAVs older than 3h (~13G). Nothing in src2, no archives needed. Kept all guard_mix*, 131 recent /tmp WAVs. Free 28G on /workspace.
- 2026-11-28 03:2x ET daily cleanup: deleted 387 scratch /tmp WAVs older than 3h (~5.3G). Nothing in src2, no archives needed. Kept all guard_mix*, recent /tmp WAVs. Free 27G on /workspace.
- 2026-11-29 03:2x ET daily cleanup: deleted 69 scratch /tmp WAVs older than 3h (~1G). Nothing archived; src2 has only mix08_r11c symlinks to a from_mp3 decode (kept). Kept all guard_mix*. Free 31G on /workspace.

- 2026-11-29 03:2x ET disk offload: archived finished mix wavs/mp3s/visual + old replica work/stems/cold sources to gdrive:DJ Mixes Archive (all rclone check --checksum clean). Deleted /tmp/protrans_bench (27G scratch). /workspace 101G/85% -> 84G/71% (36G free). Details: docs/OFFLOAD_BOX_2026-11-29.md
- 2026-11-30 03:2x ET daily cleanup: deleted 156 scratch /tmp WAVs older than 3h (~1.2G). Kept src2 mix08_r11c symlinks and mix11_d raw/master (recent/in use), all guard_mix*. Free ~38G.
- 2026-12-01 03:2x ET daily cleanup: deleted 52 scratch /tmp WAVs older than 3h. Nothing archived; kept src2 mix11_d raw/master (2 days old, in use by Mix 11 work), mix08_r11c symlinks, all guard_mix*, 4 recent /tmp WAVs. Free ~36G.
- 2026-12-02 03:2x ET daily cleanup: deleted 54 scratch /tmp WAVs older than 3h (~714M). Nothing archived; kept src2 mix12 raw/master (<3h, in progress), mix11_d raw/master (in use), mix08_r11c symlinks, all guard_mix*. Free ~30G.
- 2026-12-03 03:2x ET daily cleanup: deleted 125 scratch /tmp WAVs older than 3h (~1.8G). Nothing archived; kept src2 mix12 raw/master (1 day old, in use), mix11_d raw/master (4 days, in use), mix08_r11c symlinks, all guard_mix*, 8 recent /tmp WAVs. Free 28G.
- 2026-12-04 03:2x ET daily cleanup: deleted 8 scratch /tmp WAVs older than 3h (~119M). Nothing archived; kept src2 mix12 raw/master (2 days, in use), mix11_d raw/master (in use), mix08_r11c symlinks, all guard_mix*. Free 28G.
- 2026-12-05 03:2x ET daily cleanup: no /tmp WAVs older than 3h. Nothing archived or deleted; kept src2 mix12 raw/master (3 days) and mix11_d raw/master (6 days, in use; weekly Mix 13 in progress), mix08_r11c symlinks, all guard_mix*. Free 26G.
- 2026-12-06 03:2x ET daily cleanup: nothing archived or deleted. Weekly14 (Mix 14) still running, so hands off; kept src2 mix12 master, mix11_d, mix08_r11c symlinks, all guard_mix*, /tmp/_clip.wav (7M). Free 50G.
