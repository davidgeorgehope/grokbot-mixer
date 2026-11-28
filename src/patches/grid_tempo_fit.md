# Grid checks with a local tempo fit (prepared 2026-11-28, NOT switched on)

Why: G1 and test_global_grid_no_drift judge every mix against a rigid 174.000 BPM grid. Pro sets at 172-178 BPM or drifting fail by construction
(rigid grid: 46.3% of pro 2-bar windows jump > 8 ms, 42.4% of 8-bar windows > 10 ms off; the two pro sets that really sit at 174: 2.0% / 1.7%).

Done and measured (7 of the 8 pro sets re-decoded; Netsky source not on disk): `src/tempo_fit.py` fits tempo per 2-minute chunk (165-180 BPM, 0.02 BPM steps), lays 2-bar
windows out with the local tempo and judges each window against the median phase of its +-12 neighbours. Run with `he/g1_tempo.py <sid>`, pooled with `he/g1t_summary.py`.
Result on pro sets, pooled (9,611 windows): jump > 8 ms **2.7%**, off the local grid > 15 ms **0.4%**, > 10 ms **1.2%**; p95 jump 6.0 ms, p95 deviation 6.2 ms.
So the existing limits (8 / 15 / 10 ms, 3% of windows) already pass pros once the grid follows their tempo. No threshold change is proposed. Tempo found: Maduk 178.1, Shogun 175.0,
Liquicity 176.0, Hikari 169.6 drifting to 174, the rest 174.0.
A real slip is still caught: a 45 ms gap inserted in a pro set gives a 40 ms jump (clean copy: max 16 ms, which is the same noise floor as before).

To switch on AFTER render-mix11-d has passed its gate and render QA (do not grade Mix 11 mid-change):
1. `src/guardrails.py` G1 block (~line 166-176): when `os.environ.get('GRID_TEMPO_FIT')=='1'`, build `ph/dev/jump` with `tempo_fit.g1_series(on, FR, P.beat_phase)` instead of the 2-bar loop at fixed `S16`; keep `intentional(b)` excuses by mapping each window start time to its bar.
2. `src/tests/checks.py` `ref_phase()/phase_ms()` used by test_global_grid_no_drift: same flag, same series, bad = windows with local deviation > TOL_DRIFT_MS.
3. Default stays off for one nightly, then flip the default; then re-run `python3 protrans/pro_pass.py build-rates` (the `G1_tempo_fit` / `grid_tempo_fit` rows become the live G1 / grid rows).
