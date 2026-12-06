# DJ-49: how to pick the per-attempt training budget (study, Dec 6 2026)
Read-only study. Nothing in hillclimb/ was edited; the locked grader (sha1 6dffb483...) was imported as a library. All jobs ran niced, 2 threads, on the box.
Code: common.py, p1_baseline_curves.py, p2_tt_curves.py, p3_grader_curve.py, early_stop.py, analyze.py. Data: out/*.json, figure: loss_curves.png.

## Answer in short
- Budget should be a ceiling set by the heaviest sensible attempt, not a number copied from nanoGPT. Measured: the baseline needs ~5 min on a quiet 2-thread slot (k=32 x 150 trees, ~10 CPU-min), and 22% of run2's seed-runs (32/144, incl. trivial ones like place.lr 0.05->0.035) hit the 10-min cap. Two-tower NN needs ~1.5 min once BLAS is pinned.
- A pure validation-loss early stop is NOT safe here: it stops far too early (details below). Use val loss only as an overfit/divergence abort and as a diagnostic.
- 60 min per seed is a fine ceiling (not too short; baseline at 1200 trees x 32 members would need ~40 min). Use ASHA-style screening on *seeds* (1 seed first, then 2 more only if promising) rather than on time, so no truncation bias against heavy models.

## Measured numbers
### Cost
- LightGBM LambdaMART member, 150 trees: ~18 CPU-s (7.5 s wall, 2 threads, quiet). Baseline k=32: ~10 CPU-min. k=32 x 400 trees measured 1547 CPU-s (seed 1). k=8 x 1200 trees: 1164 CPU-s.
- Two-tower NN epoch (full-batch, 285k rows): 0.4 CPU-s with OMP/OPENBLAS threads pinned to 2; ~2.2 CPU-s unpinned on the busy box. No thread pin exists in runner.py / worker.py / grader.py (rg found none), so each seed process spawns all-core BLAS: that, plus 3 seeds in parallel and a box clock jump, is the likely reason n47 overran. 80 epochs x 3 members ~ 100 CPU-s pinned.
- run2 archive: 144 seed-runs, 112 finished, 32 timed out (22%); 17 of 48 attempts had >=1 timeout, 2 attempts lost all 3 seeds.
- Correction: n47 (I025) finished only ONE seed (s3 = 45.254; s1,s2 ERR). The "3-seed mean 45.26" in chat was wrong. My own 2-seed re-run (cached LGB, pinned threads, all epochs finishing): see below, mean 45.24 at 80 epochs vs 45.00 without NN.

### Grader score vs training budget (locked grader, heldout split, read-only)
Baseline 7f7db302c5, LightGBM prefixes are exact so one training gives every tree count. k=8 ensembles, seeds 1-2 (k=32 seed 1 agrees within 0.1 up to 400):
trees: 5 / 10 / 20 / 40 / 75 / 150 / 250 / 400 / 600 / 800 / 1000 / 1200
sim:   43.81 / 43.67 / 43.73 / 44.02 / 44.37 / 44.67 / 45.03 / 44.99 / 44.98 / 45.07 / 45.16 / 45.42
place: 5.26 / 5.26 / 5.19 / 5.07 / 4.94 / 4.66 / 4.47 / 4.35 / 4.33 / 4.32 / 4.31 / 4.26
Seed-to-seed |diff| averages 0.16 (sd ~0.1-0.15). So the baseline's own n_estimators=150 is NOT converged: +0.36 at 250, +0.76 at 1200 (> 5x noise). Steep to ~250, a shelf 250-800, then another rise at 1200 (both seeds agree: 45.43/45.42). Caveat: heldout is only 261 pairs and the climb ratchets on it, so part of the late gain may be set-specific; the end-of-run fresh-set check is the honesty test.
Two-tower I025 (snapshot 49fe992a0b; LGB k=24 cached, NN retrained per epoch count; seeds 1,2):
NN epochs: 0 (control) / 20 / 40 / 80 / 160 / 320
sim mean:  45.00 / 44.76 / 45.04 / 45.24 / 45.15 / 45.25   (seed1 45.03/44.63/44.92/45.25/45.25/45.29; seed2 44.97/44.89/45.15/45.22/45.04/45.21)
=> NN adds ~+0.24 over the no-NN control and plateaus by ~80 epochs (~100 CPU-s). 320 epochs buys nothing measurable.

### Train/val loss (train-split-only folds: 5 mix-held-out folds + 3 DJ-held-out folds; never the grader's eval pairs)
Baseline LambdaMART: train 1-NDCG@5 falls 0.62 -> 0.34 over 500 trees, val 1-NDCG@5 flattens ~0.56 by ~150-250 trees (mix folds; val NDCG@5 0.436@150, 0.440@250-500) and by ~20-50 trees for held-out-DJ folds (0.430). Train d_place falls 4.5 -> 3.5; val d_place ~4.45 -> 4.37-4.40. Big, growing train/val gap.
Two-tower: train CE falls monotonically (6.05 -> 5.80 over 400 epochs, const LR); val CE bottoms at epoch 10-30 (6.04-6.07) then rises (6.52 at 400). Val d_place (task metric) is best around epochs 70-120 and noisy afterwards.
### Does the val-loss plateau predict the score plateau?
- Two-tower: val CE lowest point at 10-30 epochs, grader score plateau at ~80 epochs => CE underestimates by 3-8x. Val d_place best at 70-120 does match (but is noisy).
- Trees: val NDCG@5 plateau ~150-250 (mix folds) matches the first shelf of the grader curve (250), misses the later gains to 1200; DJ-held-out folds plateau at 20-50, far too early. Rank correlation across n in 5..400 between val NDCG@5 and grader sim: 0.96 (mix folds) / 0.46 (DJ folds); but that is mostly the shared early rise, not plateau timing.
- Patience stops (early_stop.py): on mix folds 1-NDCG@5 patience 2 -> median stop 150 trees (best-iter median 110); 1-NDCG@1 and d_place stop at 3-20 trees (noise). On DJ folds stops at 12-40. Spread of stop point 3..500. NN val-CE patience 3 stops at 40-60 epochs => grader 44.9-45.0 vs 45.24 at 80 (-0.2 to -0.3, >noise).
Conclusion: val loss on ~96 mixes / 785 groups is noisy and measures average ranking quality, while the grader measures top-1 pick distance + overlay; loss-based stopping systematically picks the under-trained end.

## Recommendation
1. Keep 60 min per seed as a CEILING (nothing else changes for completed scores: scores don't depend on the cap, only voided attempts do, so raising the cap mid-run only means re-queueing timed-out candidates, not invalidating finished ones, provided the grader/baseline stay identical).
2. Pin threads in the launch environment (OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2; env vars only, no locked-file edit) and measure the cap in CPU-seconds or on a quiet slot, so contention can't void runs.
3. ASHA with seeds as the fidelity (eta=3): rung 0 = seed 1 only, full training (no time truncation, so heavy models aren't penalised); promote to rung 1 (seeds 2,3) only if seed-1 sim >= current best's seed-1 sim - 0.15 (~1 seed-noise sd). The ratchet/noise gate/grader lock apply unchanged on the final 3-seed rung; screening only decides who gets the extra seeds, and best is always scored on the same grader/seeds. Three slots then screen 3 candidates/hour instead of 1 full attempt/hour.
4. Val loss: log train+val loss for every attempt (diagnostic), abort on divergence or when val loss rises > Prechelt-style GL threshold for the NN only and keep the best-val checkpoint; do not use it to choose the training length.
5. Free win to try: place.nest 150 -> 400-1200 (+0.3 to +0.76); needs the longer cap (k=32 x 1200 trees ~ 40 min wall quiet).
6. Mid-run change cost: ~zero for comparability if the baseline is rescored once; the real cost is only re-running voided attempts.

## Sources
- Karpathy autoresearch README + program.md + prepare.py (TIME_BUDGET=300, "fixed 5-minute budget ... ~12 experiments/hour, ~100 overnight ... directly comparable", kill >10 min): https://github.com/karpathy/autoresearch , https://raw.githubusercontent.com/karpathy/autoresearch/master/README.md , https://raw.githubusercontent.com/karpathy/autoresearch/master/program.md , https://raw.githubusercontent.com/karpathy/autoresearch/master/prepare.py
- nanoGPT speedrun (fixed target val loss <=3.28, reduce time): https://github.com/KellerJordan/modded-nanogpt/blob/master/README.md
- Hyperband (Li et al., JMLR 2018; n vs B/n tradeoff): https://www.jmlr.org/papers/volume18/16-558/16-558.pdf , https://arxiv.org/abs/1603.06560
- ASHA (Li et al., MLSys 2020; promote top 1/eta asynchronously, answer in <=2x time(R)): https://arxiv.org/abs/1810.05934
- BOHB (Falkner, Klein, Hutter 2018): https://arxiv.org/abs/1807.01774
- Domhan, Springenberg, Hutter 2015 (learning-curve extrapolation, predictive termination): https://ijcai.org/proceedings/2015/487
- Freeze-Thaw BO (Swersky, Snoek, Adams 2014): https://arxiv.org/abs/1406.3896
- Prechelt, Early Stopping - but when? (GL / UP criteria; keep best-val weights): https://page.mi.fu-berlin.de/prechelt/Biblio/stop_tricks1997.pdf
- Compute-matched comparison (Chinchilla, Hoffmann et al. 2022): https://arxiv.org/abs/2203.15556
- Bouthillier et al., Accounting for variance in ML benchmarks (seed noise): https://arxiv.org/abs/2103.03098
