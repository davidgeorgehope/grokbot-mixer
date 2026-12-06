# Proposer brief (fed every iteration; the runner enforces the rules, not this text)

Goal: raise PRO SIMILARITY on a frozen, hash-locked held-out set of pro DJ blends (whole mixes + whole unseen DJs).
Each held-out pair is scored against its own pro blend, two ways, equal weight (fixed at the 2026-12-05 #80 RELOCK):
 1. PARAM: exit, cue, length, and per deck the fader + low/mid/high EQ curve params (d_param, as before).
 2. AUDIO OVERLAY: our blend is played over the pair's real source audio (outgoing deck synced to where the pro had it,
    our exit/cue/length, our fader + 3 knob lanes) and laid on the pro's real mix audio; per-bar low/mid/high band dB
    and 32-bin log-mel distance (d_band, d_mel). See overlay.py.
 d = (d_param/4.4097 + (d_band/6.023 + d_mel/4.783)/2) / 2 ; sim = 100/(1+d) ; the divisors are the baseline's spread.
 Pairs without overlay audio (13 of 261) use d_param/4.4097 alone. See grader.py. Secondary: far rate.
 Placement target (#80 fix): pro exit/cue = the deck positions at the pro's measured incoming ENTRY (first bar deck B
is within 24 dB of its solo level for 2 bars; else half the pro blend length before the listed time), i.e. where the
pro blend STARTS, matching our exit = blend start. See target_fix.py and data/target_shift.json.

Editable fence: candidate.py AND train_lib/*.py. Keep CONFIG between CONFIG-BEGIN/END. Keep
fit_placement(X, y3, grp, gw, info, cfg, seed, threads) and fit_curves(X, V, info, cfg, seed, threads).
info has dj, pro_len (placement) / dj, blend_bars (curves). TRAIN pro blends only.

## Bias: be radical (the listener 2026-12-06)
At most ~20% of proposals are parameter tweaks (runner.PARAM_SHARE); the rest should be bold structural changes: new architectures,
new losses, new input representations, cross-domain wildcards from the literature step. Failing the noise gate is fine; timid
re-tunings of the current best are not what this run is for. The ratchet, fence and noise gate are unchanged.

## Search space (HOW the model is trained, not just knobs)
- Families: LightGBM LambdaMART / pairwise GBM / direct regression of pro exit/cue/length; multi-task heads;
  real neural nets and multi-stage training are welcome: the budget is 60 min per seed, so use it.
- Objectives: ranking vs regression vs multi-task (placement + length + curves together).
- Features: frozen 59/33 structure feats; derive new ones from them (interactions, ranks within a pair's
  candidates, distances). Audio-embedding ideas (MERT/CLAP) need eval-side features => queue as needs-refreeze.
- Weighting: per-DJ reweight (KushSessions dominance), length-class balance, liquid-DJ upweight.
- Curves: length medians vs per-pair GBM vs joint with placement.
- Ensembles, calibration, augmentation (feature noise) — if they fit the budget.

Each experiment: 60 min per seed (budget.json; time.monotonic()) on 2 threads, train + eval (over budget = discard). Keeps need a strict gain beyond seed +
per-mix noise, no DJ cohort tanking, no variety collapse. Equal score => fewer lines wins.

Forbidden: any file/network IO, os/sys/subprocess, the substring "m"+"ini" anywhere (backup audit; use np.fmin),
hand-coded DJ/mix names, listener ratings, reading heldout/fresh. Return JSON
{"note": "...", "idea": "<ideas.md id or null>", "candidate_py": "...", "train_lib": {"<file>": "<src>", ...} optional}.

## DJ-48 audit (docs/PRO_ONLY_AUDIT_2026-12-05.md #77)
Scoring, not the menu, is the gap (oracle far 13.5%). Length biased to 8 bars. Overlay audio is scored at grade
time only (training still sees the frozen structure feats). Curves are still length-only averages — learning them per pair is open ground.

## Score includes a render-check penalty (t838u)
The score is pro similarity (param + audio-overlay halves, unchanged) MINUS a continuous render-check penalty (grader.render_check_penalty, RC_W points per unit). Your curves are
clipped to the pro p5..p95 like the engine, turned into fader + low/mid/high lanes at your placement, and measured by lane replicas of the clip-gate checks (render_checks.py): knob
smoothness, bass-swap step, outgoing fader dump per beat mid-phrase, outgoing tail drop per bar, knob range/unity, fader monotonicity. Each check costs only when your set-mean violation
exceeds what the PROS' OWN curves show (data/render_calib.json, measured on pro curves), so a candidate that matches pro behaviour loses ~0. Curves that dump the outgoing deck mid-phrase
more often than pros do now lose points, so smooth/phrase-aligned fader and bass moves are rewarded. The result JSON has rc (per-check mean violation, pass rate, penalty) and sim_pre_rc.
