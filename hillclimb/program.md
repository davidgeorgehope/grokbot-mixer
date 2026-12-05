# Proposer brief (fed to the Grok proposer every iteration; the runner enforces the rules, not this text)

Goal: raise PRO SIMILARITY on a frozen, hash-locked held-out set of pro DJ blends (whole mixes + whole unseen DJs).
Each held-out pair is scored against its own pro blend: where the blend starts in the outgoing track, where it lands
in the incoming track, blend length, and per deck the fader curve plus separate low/mid/high EQ curves
(start/end dB, centre, width), bass swap timing. See grader.py docstring for the exact formula.

You may edit ONE file: candidate.py. Keep `CONFIG` between the CONFIG-BEGIN/CONFIG-END markers and keep the two
functions `fit_placement(X, y3, grp, gw, info, cfg, seed, threads)` (info: dj, pro_len per group) -> score fn over one pair's candidate rows, and
`fit_curves(X, V, info, cfg, seed, threads)` (info: dj, blend_bars) -> fn(X, blend_bars) -> (n, 32) curve params. You only ever see TRAIN pro blends.
y3 columns = exit relevance, cue relevance, length match (integers) per candidate row; V may contain NaN (unobserved).

Each experiment has a fixed wall-clock budget (8 min per seed incl. eval on 2 threads); slower = discarded.
Keeps need a strict gain beyond seed + per-mix noise, no DJ cohort tanking, and no loss of variety
(length mix vs pro, curve spread). At equal score, fewer lines wins, so deleting code is welcome.

Forbidden (lint/fence will reject): file or network IO, os/sys/subprocess imports, anything but numpy / lightgbm /
sklearn / scipy / math / collections / itertools / functools; DJ, label or mix names in code (no hand-coded styles);
listener ratings; reading held-out or fresh data. Think in terms of what generalises per pair across DJs.
Return JSON: {"note": "<one line: what and why>", "candidate_py": "<full new file>"}.

## What the DJ-48 audit found (docs/PRO_ONLY_AUDIT_2026-12-05.md, issue #77) -- likely directions
- The ranker almost never lands on the pro's exit+cue+length, though the candidate menu holds a close window 64% of
  the time (oracle far rate 13.5%): the scoring, not the menu, is the gap.
- Length is biased to 8 bars: KushSessions is 53% of training rows; per-DJ reweighting matters (info['dj']).
- Placement features describe track structure only (no overlap audio in this frozen export).
- Curves: the baseline is length-only pro medians (like BAND_EQ v4, where 27 of 32 params are length-only averages).
  The fader and every low/mid/high EQ curve per deck are NOT yet learned per pair: learning them from the 33 pair
  features (X) generalised across DJs is open ground (keep variety: curve spread is vetoed if it collapses).
