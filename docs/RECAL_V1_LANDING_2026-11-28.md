# DJ-17 / recal: V1 vocal clash and drop-landing/outro floors, calibrated to pros (2026-11-28)

Approved by the parent (the listener's standing rule: the only allowed calibration is to the pro p95). Global, both engines (the checks are shared: guardrails V1, `test_no_vocal_clash`, plan_search, the joint blend gate).

## V1 (two decks singing in the same bar)
- Was: fail on any both-singing bar (`bars>=1`). Now: fail above `checks.V1_MAX_BARS` = **13.75 bars**, the pro per-blend p95.
- Measurement (`protrans/v1_pro_check.py`, `protrans/results/v1_pro_check.json`): 50 real pro blends (every corpus_v2 blend whose two source tracks exist on the box as grid-stretched `src2/st/<id>.wav`; 70+ was not reachable, 50 is all there are), 7 DJs. Demucs vocal stem of each deck over the blend window, the harness's own rule (vocal-stem energy within 12 dB of the loud-vocal level and deck gain > 0.3, here the pros' fitted per-bar mid/high deck level).
  Any bar: 50% of pro blends fail. >=2 bars 44%, >=4 34%, >=8 16%. Per-blend clash bars: p50 0.5, p75 4.75, p90 10.1, **p95 13.75**, max 25. Bootstrap 90% interval of the p95: 8.7 to 24.6 (n=50 is small, so the interval is wide; the point estimate is used as the rule says).
- Caveat: the loud-vocal level is the p95 over the ~60-bar blend crop, not the whole track, with a -45 dB floor.
- Mechanism: `src/patches/apply_recal.py apply-v1 --approved-pro-p95` (backs up each touched file to `*.pre_v1`). Rollback: `apply_recal.py v1-rollback`, or with no file change `V1_MAX_BARS=0` in the environment.

## Drop landing and outro reach (`test_plan_respects_outro_and_intro`)
- Was: 1/3 of blends must land the incoming drop and 70% must reach the outgoing outro (hand-set). The per-mix pro p5 of both is 0.0 (some pro mixes land nothing), so using it would disable the check.
- Now: the per-blend pro rates (`data_limits_pro.json`: land_rate 0.161, outro_rate 0.382) set the floor at the 5th percentile of Binomial(n, rate): for 24 blends, >=1 landing and >=5 outro reaches. A mix with none still fails. `DROP_FRAC_LEGACY=1` restores 1/3 and 0.7. Test: `src/tests/test_pro_rate_floors.py`.
- Soft pricing at the pro rate: both engines already carry it as the DATA_LIMITS length/landing/outro costs (-ln pro share, no free weight, in the default engine and ported to the joint picker per joint_parity.json). The flag is still off by default; not enabled by this change.
