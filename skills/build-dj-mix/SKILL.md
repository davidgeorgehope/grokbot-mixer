---
name: build-dj-mix
description: >-
  Use this when building a tested, continuous DJ mix (drum & bass or similar)
  from a tracklist with the open-source grokbot-mixer pipeline.
---
# Build a DJ mix with grokbot-mixer

1. Clone https://github.com/davidgeorgehope/grokbot-mixer and read AGENTS.md first, then SETUP.md, docs/PROCESS.md, docs/MIXING_RULES.md and docs/GUARDRAILS.md. Copy config.example.env to config.env and fill in the owner's settings. Copies of this skill live in `skills/` in that repo; keep them in sync when the process changes, and snapshot the mixer to git.
2. Pick 18-22 tracks (about 60 minutes) from the owner's taste profile with an emotional arc and harmonic flow (Camelot steps of 1-2 between neighbours). Never invent tracks. Plan the whole order and every blend window on paper before rendering. Verify true tempos and use drum-and-bass-tempo versions only.
3. Fetch audio only from official uploads, on a machine YouTube doesn't block (cloud IPs usually are), and prep each track: BPM, beat grid, key, sections, stems.
Weekly mixes: use the rule-based pipeline in `weekly/` (`python3 weekly/wk.py ensure`, then `wk.py status <N>`; see `weekly/README.md`). It runs steps 4-8 itself with a deadline ladder that always delivers by Saturday 06:00 ET. The steps below are what it automates (and the manual path for one-off mixes).

4. Write the plan JSON (format in AGENTS.md) and render with the mix engine. Run long steps in the background through `jobs/runjob.sh` (status file, log, and an optional webhook on finish or failure) and checkpoint progress to a notes file so interruptions lose little. Check the status file; never guess.
5. Blend defaults: one monotonic equal-power crossfader with channel faders at unity, a phrase-snapped bass swap, and a separate high-band swap a few bars later when both tracks have drums. Set `BASS_SWAP_BARS` explicitly so the planner and renderer agree (planner default is 2 as of 2026-11-09; `mix_simple.py` still falls back to 4 if the variable is unset). Use echo-outs rarely (at most ~10% of blends, spaced apart, only where the outgoing track runs out of music). Older mixes rebuild with these switched off.
6. Loop render -> tests + guardrails + listening (ears) check until every test passes and there are ZERO guardrail failures. A listening flag only fails a blend when the direct drum-alignment check agrees; otherwise it's a warning to mention. If a pair fails in every window, change the track order rather than forcing it. For a single off-beat bar, nudge that source bar (small negative or positive offsets) and re-render. Never loosen a threshold unless you prove the flag is a measurement artifact, and say so. If a mix fails tests for two or more rounds, send failing clips instead of silently iterating.
7. Hard rules: no stop/start changes; every transition is a real overlapping beat-matched blend with the outgoing groove still playing; never fade toward silence; loops may only repeat the phrase right before the loop point; never two lead vocals at once; keep the owner's approved mastering chain unchanged.
8. Score with the eval scorer, make a share copy (128k MP3), and deliver it with a timestamped tracklist, keeping only the latest version in each destination. The default visual is the twin-turntable renderer in `visuals/code/turntable_viz` (groove-dives on). Render it on the home training Mac after audio delivery (`train_host_render.sh` via `runjob.sh`) so the video never delays the MP3. A rented GPU (`runpod_render.sh`) is opt-in only (`TURNTABLE_RENDER=runpod`). Upload to YouTube as public by default, confirm with oembed, and use the title format in AGENTS.md. Decks alternate by construction (track k on deck k % 2, playing record never moves; `build_segs.py` gate + `src/tests/test_turntable_decks.py`). Record fly-off/spin-in (`FX_RECORD_SWAP`) and lights (`FX_LIGHTS`) are on by default (approved 2026-11-11); preview a window on CPU with `preview_window.sh`.
9. After delivery, and whenever the process or skills change, snapshot the mixer to git with `backup_mixer_to_git.sh` (no audio, video, or secrets). Clean up scratch files.
10. Log the owner's per-timestamp feedback to the ratings file, use it to calibrate the listening check, and turn every repeated complaint into a new guardrail.

## Variety, ratings and cleanup (2026-10-31)
- Ratings: 5 = good, 4 = OK, 3 or below = bad (src2/techniques.py pref_score). Never treat 3/5 as a pass.
- No 32-bar outgoing loops (LOOP32=0): they replayed the outgoing's last phrase 3x and sounded echoey. Echo-outs capped at ECHO_MAX=2 per mix.
- Technique menu + diversity rule in techniques.py (no technique on >40% of blends, never 3 in a row). Pinned plans with 32-bar 'la' windows are refused: re-run plan_search.py.
- render_and_test.sh restores stems/decodes first (restore_audio.py, bit-exact) and runs src/cleanup_after_build.sh at the end (AUTO_CLEAN=1). After delivery only sources, json/guard data, ratings and deliverables remain.
- Structure first (STRUCT=1): outro-over-intro, incoming drop on the outgoing's music end; blend length per pair (16 or 32) from structure + fit.
- Hard rule: no abrupt outgoing fade. FADE=tail, phrase-snapped bass handoff; test_structure_tail.py gates fader (<=3 dB/bar) and rendered tail (<=6 dB/bar).
- Gold reference blend: Mix 05 55:10, goddard. - Lilies -> Just Hold On (incoming loops 48-64, drop at 64 lands as Lilies ends). Lilies is a loved track (track_prefs.json).

## Beat grid, half-beat gate and diagnostics (2026-11-11)
- Prep runs a half-beat grid check (src2/halfbeat.py: snare-on-2-and-4 template vs the grid shifted half a beat) and moves an off-beat grid; re-check the whole library with halfbeat_library.py via runjob.sh after prep changes.
- Every render checks each blend for decks half a beat apart (drum phase AND onset xcorr must agree); mix_simple.py exits 3 with HALFBEAT FAIL and build QA gates it (test_release_halfbeat.py). Never disable the gate to ship.
- Every build writes one diagnostic figure per blend to deliver/<mix>/diagnostics (src2/blend_diag.py; generate-only); the daily protrans round writes deliver/protrans/diagnostics/daily_<date>.png.
- RCA by default: a mix or blend rated below 4, or a test that keeps failing during mix creation, gets a full root-cause pass (diagnostic figure, compare with the pro/gold blend, find the code path, fix the general rule, re-render, report before/after numbers).

## Long blends (2026-11-11)
- Window length (XBARS, length_pref) does not set how long a blend sounds; the fader shape and the low lanes do. FADE=long (src2/fade_long.py: early-in plateau + decisive outgoing exit on a phrase, one crossfader) is the practice-blend / daily A/B / hill-climb default in protrans/rules.json (held-out 30.09 -> 30.75 after LONG_SOLO_STRUCT + LONG_SWAP=exit). Full mixes stay FADE=tail until the owner rates the long-blend A/B clips.
- The protrans event detector (blend_length / outgoing_cut) is noisy on NNLS gains: judge length/cut changes by the diagnostic figure and ears, not by those subscores alone.
- Long-blend RCA #2 (2026-11-11): FADE=long + LONG_SOLO_STRUCT=1 (exit ends where the outgoing's own energy drops) + LONG_SWAP=exit (bass swap at the exit start) holds held-out (30.09 -> 30.75). Adopted 2026-11-11 for practice blends, daily A/B and hill-climb (listener: "best one yet"); full mixes stay FADE=tail. Per-bar beat offsets on sparse intros and the snare band are not evidence of a half-beat; use the kick band on both-drum bars with xcorr r >= 0.15.

- Ride calibration (2026-11-11): the outgoing-ride rule after the bass swap is RIDE_FRAC=0.15, the p5 of pass_frac on the 33 admitted pros (old 0.35 failed 5/33). 3 dB/bar fader cap unchanged. See docs/PRO_CALIBRATION_2026-11-11.md. Never loosen a threshold by hand.
- FADE=long in a full mix needs its own swap (`swap_at` returns fade_long.swap_pos; no empty-window fallback), a 4-bar bass handoff unless pinned, high-swap x checked at the swap centre, C2 measured on the designed overlap, and vocal-aware exit/hold (`vocal_hold` through the last early clash, `solo_before_incoming_vocal` so the outgoing is under 0.3 when the incoming starts singing, `cap_solo_incoming` vs the incoming's first-half median). Tests: src/tests/test_fade_long.py, test_c2_and_high_swap.py, test_ride_calibration.py. Full-mix render scripts still set FADE=tail until the owner rates the long-blend A/B clips.
- A/B clips of a blend must be a real mix window, clearly marked: start about 16 bars before the blend and end about 8 bars after it, and put the mix time where the blend starts in the filename. Never store an answer key under /workspace/mixes or in any path backup_mixer_to_git.sh copies (it includes json/jsonl).

## Both engines must receive every change (the listener, 2026-11-28 standing rule)
- Any improvement or idea added to the default planner (`src2/mix_simple.py`, `src2/plan_search.py`) must also go into the joint (ML) picker (`JOINT_PICKER=1`, `protrans/replica/joint_picker.py`): its candidates and its costs, priced from the same pro-rate tables. Evaluate and ship per engine (default arms vs default, joint arms vs plain joint).
- Every planning flag gets a line in `protrans/replica/joint_parity.json` (`read` by the joint path, or `exempt` with a reason). `src/tests/test_joint_parity.py` fails when a planning flag has no entry, or is marked read but is not wired.
- First port: `SECTION_EXIT` and `DATA_LIMITS` (pro-rate priors, 16/24/32 lengths, drop-timed cue; the joint picker keeps its learned 8-bar picks, priced the same way). Rollbacks: `DATA_LIMITS_OFF=1`, unset `SECTION_EXIT`. See docs/AUDIT_HAND_LIMITS_2026-11-28.md.
