# Mix 11 progress (checkpoint 2026-11-28 07:50 ET)
- plan_mix11_a rendered (render-mix11-a, gain 9.0, 60:09, -9.6 LUFS): FAILED. Guardrails P1 (tp -0.9; remaster 8.5 is the known fix), L1 @36:09 (tr14 hNV8>1WOi), N1 @42:17 (tr17 Memory Lane>Lilies); pytest: beat-lag tr6 (MoYk>5196, -11ms tail) and tr11 (-Lfw>YFMvng, -1389ms lock) + 2 stale rules.json hash pins (updated to the 11-26 RIDEGATE promotion hash).
- Root cause of search miss: plan_search.dry is metadata-only; the search never audio-gated the plan. Run BG.gate_plan on the chosen plan BEFORE rendering.
- RCA N1: Memory Lane (cb2sbJ-ii-I) has a 32-bar mid-track breakdown (src bars 128-160, -12 dB all, -18 dB lows, no drums). Window ['n',160,None,32,32] begins on it -> master -7 dB at entry. plan_search.entry_cliff only looked at the bar BEFORE the blend; fixed (entry_cliff(al,prev,nxt)) + test. Every other exit exposes the breakdown solo (E4/drums_only). N4mz(12B)>Lilies(1A) is not key-compatible, so no direct bridge. Decision: exclude cb2sbJ-ii-I.
- plan_b (repair r1): fixes tr6, tr11, tr14 windows (insert zEvLsOVhg0I between hNV8 and 1WOi) but still has Memory Lane.
- Running: search-mix11-d -> src2/plan_mix11_d.json (exclude 3cOEsXf-ic0,cb2sbJ-ii-I). Next: gate_plan, render via mix11/render11.sh (edit plan/name), remaster 8.5 if P1 only, deliver11.py.

## 07:55 ET update
- search-mix11-d RUNNING (started 07:46:52, NPAR=3, exclude 3cOEsXf-ic0,cb2sbJ-ii-I; log is empty until the first depth lines; check `ps` + jobs/search-mix11-d.status). Output src2/plan_mix11_d.json (+.pool.json).
- Memory Lane RCA done: deliver/mix11_ml/ (memory_lane_rca.png, clip_A/B/C.mp3, diag/*.png). Cause = the track's 16-bar breakdown (src bars 128-143) + 12 drums/bass-only bars (144-155), measured on the audio; tests are right. Grid/tempo are fine (174.0 BPM, 0.0 ms grid std, phase +/-2 ms).
- Entry-cliff proxy fixed in plan_search.py (+test_plan_search_n1.py); stale rules.json hash pins updated (test_corpus_v2, test_learned_ranker).
- NEXT once plan_mix11_d.json exists AND outside 8:45-9:30 daily slot: `bash jobs/runjob.sh render-mix11-d bash mix11/render11d.sh` (gates every blend, renders, remasters 8.5 if only P1, delivers via mix11/deliver11.py). Then sync_icloud, trash mix10 128k on Drive, turntable viz (command in brief), backup_mixer_to_git, cleanup scratch (_bg_*, _ps_*, st clips).

## 08:41 ET update (DJ-13)
- Box was replaced at ~08:31 (uptime reset; old "running" status files for dead jobs are stale, incl. sx-eval-1128 which was only waiting for the slot). Re-joined the private mesh; the residential machine is reachable again.
- search-mix11-d DONE: src2/plan_mix11_d.json (26 tracks, 3 dry-verify rounds ALL OK). Its status file still says "running" (the box restore cut the wrapper); the log shows it finished.
- The residential machine is not a usable render host right now: no repo, no source audio (src2 is 50 GB), no ffmpeg/numpy for system python, ~17 GB RAM shared with the app + openclaw. Not porting a 60-min render there. Render stays on the box.
- Queued: `render-mix11-d` (jobs/render-mix11-d.*) via mix11/render11d_queued.sh. It waits for the 9 AM daily to finish (starts at the first of: daily done after 09:00, or hard cap 09:35 ET), then runs mix11/render11d.sh (gate every blend -> render gain 9.0 -> remaster 8.5 only if P1/true-peak is the sole fail -> deliver11.py only on all-pass).
- The box render slot belongs to render-mix11-d after the daily; sx-eval-1128 and DATA_LIMITS evals should queue behind it (or use the residential machine for small evals).

## 09:16 ET update (DJ-13 queue, DJ-17 done)
- render-mix11-d is queued (status "running" = waiting for the daily; the 9 AM daily_round is running now). It starts when the daily finishes or at 09:35 ET at the latest, then gates every blend, renders at gain 9.0, remasters at 8.5 only if P1 is the sole fail, delivers only on all-pass.
- DJ-17 blind harness eval done: docs/HARNESS_PRO_EVAL_2026-11-28.md. Suspect checks: E4 (8 -> 12 bars at the pro p95), E1 (6 -> 6.8 dB), N1 (re-measure first), G1/global grid (tempo artifact, not threshold). Nothing changed. Pro pass added: protrans/pro_pass.py.

## 12:25 ET update (executor; Mix 11 rendered + delivered)
- Final plan: src2/plan_mix11_d6.json (25 tracks, 61:04, zGBn-IJ1isg dropped; Memory Lane and 3cOEsXf-ic0 excluded). Pre-render clip gate: all 25 blends PASS (mix-level soft warnings only: P1/true-peak at 9.0 gain on blends 20-21, deck-planned-bar, grid on 6). Render gain 9.0, true peak -1.1 dBFS so no 8.5 remaster. Guardrails n_fail 0; pytest 534 passed, 2 skipped (qa-rerun-mix11-d, after restoring deliver/ab from Drive).
- Delivered: Drive "DJ Mixes Archive/mix11" (master, 128k, 48k, tracklist; sizes verified), mix10 128k trashed, iCloud synced (320k master + tracklist).
- RUNNING: jobs/turntable-mix11 (Runpod, GROOVE_DIVE=1). When done: `bash mix11/yt_upload11.sh` (public, oembed check), then backup_mixer_to_git.sh, scratch cleanup.
- Repairs: blend 6 -> n128 ib32 (5196 has a real +5..+11 ms grid wobble in src bars 16-31), blend 12 -> dropped zGBn, NaY>9Hgl n176 ib16 (9Hgl drifts +10..+18 ms from bar 29), blend 23 -> 5gFu from bar 0. repair.py now audio-gates every candidate (audio_dry) and skips audio-proven bad windows.

## 1:15 PM ET update (turntable moved off the rented GPU)
- Stopped `jobs/turntable-mix11` (SIGTERM, status `failed rc=143` at 1:14 PM ET). Pod `2bjxhyil78ukre` (NVIDIA L4, $0.69/hr, started 12:12 PM ET) is confirmed terminated (API lists 0 pods). Job spend $0.72 (3742 s). Remaining account balance about $0.56. Did not add funds.
- Salvaged and verified 19 of 24 segments (`seg00`-`seg18`) in `/workspace/tt_viz_ckpt/mix11`: 1920x1080 h264, packet counts match `data.json`. Leftover: `seg19`-`seg23` (15.5 min of video). Resume from those checkpoints.
- Default visual render target is now the home training Mac (`visuals/code/turntable_viz/train_host_render.sh`, ssh alias `TRAIN_HOST` in `config.env`, one Chrome WebGL worker, Metal). `runpod_render.sh` is opt-in only (`TURNTABLE_RENDER=runpod`). Docs updated: `AGENTS.md`, `docs/PROCESS.md`, `SETUP.md`, `skills/build-dj-mix/SKILL.md`, the turntable README, `jobs/turntable_mix11.sh`.
- RUNNING: `jobs/turntable-mix11-host` via `jobs/turntable_mix11.sh` (`GROOVE_DIVE=1`, mix audio `deliver/11/mix` / `plan_mix11_d`). The host had a simulator test run at kickoff; the job waits for RAM/CPU headroom before starting Chrome. After it starts, leftover video is about 15.5 min, first-time Metal timing, so expect on the order of 1-2 hours once headroom is free (ETA later this afternoon, refined from the job log). YouTube upload stays queued until the render finishes.

- First host launch (`turntable-mix11-host`, 1:15 PM ET) failed rc=134: default Homebrew `node` (26.7.0) aborted on a missing `libsimdjson` dylib. Pinned the host PATH to `node@24` (v24.22.1, verified) and relaunched as `turntable-mix11-host` again. Render still pending the CPU headroom wait.

- Node on the training Mac is fixed: `brew reinstall node` installed 26.13.1 against simdjson 5.3.0 (the old 26.7.0 needed missing libsimdjson.33). `node -v` is v26.13.1. Homebrew also upgraded one installed dependent (0.26.0 -> 0.71.1) and several libraries (including simdjson 5.0.5 -> 5.3.0). `node@24` is still broken against the new simdjson; the render script uses the default node, not `@24`. Did not reinstall `@24` while waiting for CPU headroom.
- After two failed host launches (rc=134 on the broken node 26, then rc=134 on a short-lived `node@24` PATH pin), `jobs/turntable-mix11-host` was relaunched at 1:20 PM ET and is running: deps ok, WebGL probe `PROBE_OK backend=metal` (ANGLE Metal / M2 Pro). One box process only; no leftover `render_full` on the host. It is waiting for 1-min load to fall to <=8 (the simulator test run has ended; load was 22.8 at 1:21 PM ET and dropping; RAM is fine). Leftover video is still `seg19`-`seg23` (15.5 min).

- 1:35 PM ET `turntable-mix11-host` failed rc=255: a long ssh headroom-wait dropped (`server not responding`). Nothing from seg19-23 had rendered. Cause of the load spikes: a BestWishes UI test (`hvp-tools/uitest.sh speakfull` via xcodebuild / iOS Simulator, launched by Grok Bot) plus standing work (nox-cam webcam encode, Grok Bot itself, WindowServer). Not ours; left running. 1-min load was a bad gate (often 25-55) while idle CPU was frequently high (70%+).
- Script changes: `host_run.sh` is now nohup-detached on the training host (wait + render survive ssh drops; the box polls/reattaches). Headroom is free RAM (`memorystatus_level`) plus idle-CPU percent (about 1.5 cores free), not a fixed load cap of 8. venv is first on PATH (Homebrew python3 has no numpy). `beatgrid_viz.py` is copied next to the renderer; Pillow is in the venv.
- Relaunched as a single job (`jobs/turntable-mix11-host`, status running since 1:40 PM ET). Host render pid 2431. **seg19 pulled and verified** (3641 frames, 121.4 s, 1920x1080). Metal paced that segment at about 1.2x realtime. Leftover: seg20-23 (13.4 min of video). Seg20 was already mid-render at 1:45 PM ET. Timed ETA: about **2:00 PM ET**.

## 2:19 PM ET update (Mix 11 turntable delivered)
- `jobs/turntable-mix11-host` finished rc=0 at 2:04 PM ET. Final video: `visuals/dj-mix-11-visuals-1080p30.mp4` (24/24 segments, 61:04, 2.68 GiB, 1920x1080@30 + 320k AAC).
- QA PASS vs `deliver/11/mix11_d.mp3`: duration delta -0.050 s; xcorr lag +0.00 ms at 300/1800/3000 s (r~0.998); blackdetect 0 events; retuned freezedetect (n=0.00005, d=1.0, full 109933 frames) 0 events, including seams 18/19 (2736.567 s) and 22/23 (3442.767 s). Stills: `deliver/11/diagnostics/viz11_still_02m00.png`, `viz11_still_dive_13m37.png`, `viz11_still_30m00.png`, `viz11_still_55m00.png`.
- YouTube: https://youtu.be/kw6cMvt6TrA (public). oembed returns title "DJ Grok Bot – Mix 11 | Liquid Drum & Bass".
- Drive: `gdrive:DJ Mixes Archive/mix11/dj-mix-11-visuals-1080p30.mp4` copied and verified (`rclone check` 0 differences, md5 3bc9bd2043a4960322bfc91a11117f37, size 2875787763). No public share.
- Runpod cost for this mix: $0.72 only (`jobs/runpod-spend-mix11.log`; no earlier Mix 11 lines in the shared ledger).
- `yt_upload11.sh`: `tee /dev/stderr` fails in a non-tty executor, so the log target is now `/tmp/yt_upload11.log`.

## 3:10 PM ET (Mix 11 ML build; DJ executor)
- Joint-picker full-mix plan: `src2/joint_plan.py` (plan -> decisions, gate -> audio-gate every blend + repair with the picker's own next-best). Plan step flag `inject` makes mix_simple offer the model's out_win as a candidate (2 small blocks next to the RIDEGATE_WIN injection, in `pair_cands`). `ridegate_live.maybe_apply(min_exit_start=...)` adds the full-mix context veto.
- Finding: the shipped joint picker picks X=8 on 24/24 Mix 11 blends (dev27: 25/27). Not a bug in this build; same as nf0 in joint_work.
- Fix: `swap_at` (mix_simple, final `return min(...)` only) crashed for X=8 (no 4-bar boundary in the x 0.2-0.65 swap window). Added ONE line before it: `if X<12: return POS*X` (explicit short-blend placement, not a catch-all). Test: src/tests/test_plan_inject.py. Separate from the BAND_EQ lanes (untouched; no BAND_EQ code in mix_simple at the time of the edit).
