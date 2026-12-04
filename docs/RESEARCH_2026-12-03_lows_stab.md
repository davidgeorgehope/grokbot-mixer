# LOWS_STAB (clean-window search when a blend has a bass hole / pump), research 2026-12-03

Short writeup from existing artifacts (nothing re-run on 12-04). Full run notes: `docs/RESEARCH_2026-12-03.md`.

- **What:** if the rendered blend trips the 90 Hz lows-hole sensor (`protrans/replica/lows_hole.py`, pro-p95 threshold) or a hard check (clash, pump, hole), try same-length alternates on the 8-bar grid (cue +-8/+-16, exit +-8; same legality, linger, lock and pump previews as `bass_entry_shift`), keep the one with no flag and the smallest hole. Clean blends are never moved; if no alternate qualifies the base stays and the reason is logged (no silent fallback). Idea from MixWeaver (Zhou et al., ISMIR 2026): score whole candidates with an energy-stability objective.
- **Code:** `protrans/research_1203/lows_stab.py` (separate script, off by default), `compare.py`, `render_ab.py`. Job `jobs/lows_stab_1203.sh`, done rc=0 12-03 12:18 AM ET.
- **Results** (`protrans/research_1203/eval_lows_stab/compare_lows_stab.json`):
  - Default engine, 7 triggered dev27 pairs: hard fails 3 to 0, lows-hole flags 5 to 0, mean hole 26.6 to 10.6 dB (lower better; it is also the selection criterion), v1 33.7 to 34.8, v2 37.9 to 37.7 (higher better), Scol 0.77 to 0.73 (lower better).
  - Whole dev27 default cohort: v1 37.81 to 38.10, v2 39.11 to 39.05.
  - ML (joint) picker, 2 triggered pairs: flags 2 to 0 but v1 32.9 to 23.3 and bass-stem 52.8 to 24.8 (worse).
  - Fresh18: no blend triggers in either engine, so nothing moved.
- **Verdict:** not promoted, about 50-55% confidence (below the 70% rule). Fixes the flagged default-engine faults with flat official scores, but the trigger count is small (7, all dev27) and the ML picker gets worse.
- **Ears pending:** `deliver/research/2026-12-03/Blend 1 - A/B.mp3`, `Blend 2 - A/B.mp3` (blend starts at the 5 s beep). Key: `/workspace/private/research_2026-12-03_ab_key.json`. Issue #62 (lows-hole veto).
- **Next if the ears like it:** wire it into the default engine's render-verify chain behind a flag and test on fresh pairs with more triggers; the ML engine needs its own variant that ranks alternates by the joint score.
