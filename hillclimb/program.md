# Proposer brief (fed every iteration; the runner enforces the rules, not this text)

Goal: raise PRO SIMILARITY on a frozen, hash-locked held-out set of pro DJ blends (whole mixes + whole unseen DJs).
Each held-out pair is scored against its own pro blend: exit, cue, length, and per deck the fader + low/mid/high EQ
curves. See grader.py. Secondary report: far rate (exit/cue >16 bars or 8-vs-32).

Editable fence: candidate.py AND train_lib/*.py. Keep CONFIG between CONFIG-BEGIN/END. Keep
fit_placement(X, y3, grp, gw, info, cfg, seed, threads) and fit_curves(X, V, info, cfg, seed, threads).
info has dj, pro_len (placement) / dj, blend_bars (curves). TRAIN pro blends only.

## Search space (HOW the model is trained, not just knobs)
- Families: LightGBM LambdaMART / pairwise GBM / direct regression of pro exit/cue/length; multi-task heads;
  small nets only if they fit the 10-min wall-clock + free RAM.
- Objectives: ranking vs regression vs multi-task (placement + length + curves together).
- Features: frozen 59/33 structure feats; derive new ones from them (interactions, ranks within a pair's
  candidates, distances). Audio-embedding ideas (MERT/CLAP) need eval-side features => queue as needs-refreeze.
- Weighting: per-DJ reweight (KushSessions dominance), length-class balance, liquid-DJ upweight.
- Curves: length medians vs per-pair GBM vs joint with placement.
- Ensembles, calibration, augmentation (feature noise) — if they fit the budget.

Each experiment: fixed 10-min wall-clock per seed on 2 threads, train + eval (timeout = discard). Keeps need a strict gain beyond seed +
per-mix noise, no DJ cohort tanking, no variety collapse. Equal score => fewer lines wins.

Forbidden: any file/network IO, os/sys/subprocess, the substring "m"+"ini" anywhere (backup audit; use np.fmin),
hand-coded DJ/mix names, listener ratings, reading heldout/fresh. Return JSON
{"note": "...", "idea": "<ideas.md id or null>", "candidate_py": "...", "train_lib": {"<file>": "<src>", ...} optional}.

## DJ-48 audit (docs/PRO_ONLY_AUDIT_2026-12-05.md #77)
Scoring, not the menu, is the gap (oracle far 13.5%). Length biased to 8 bars. No overlap audio in the frozen
export. Curves are still length-only averages — learning them per pair is open ground.
