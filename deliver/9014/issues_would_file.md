## Mix 9014 shipped best-effort: 6 failing blends, release fails 8

# Mix 9014 - BEST-EFFORT (failures below)

plan a0v3 (search), 58.32 min, 23 tracks, phase at selection A
Drive: https://drive.google.com/open?id=1mF-Eozy043hSJIo7dv-YYloDmf6VERZV

## Blends that failed the clip gate

- 24:16  Hybrid Minds ft. Catching Cairo – Supernova -> Logistics – Signs (ft. Changing Faces): N1
- 34:56  Logistics – Lost In U (ft. McLean) -> Hybrid Minds ft. Dylan – Blame You: test_mixdown_beats_aligned_every_overlap_bar
- 38:15  Hybrid Minds ft. Dylan – Blame You -> Fred V & Ayah Marar – Daydreaming: N1, test_downbeats_aligned, test_mixdown_beats_aligned_every_overlap_bar
- 40:49  Fred V & Ayah Marar – Daydreaming -> Culture Shock – U & I: N1, test_downbeats_aligned
- 42:40  Culture Shock – U & I -> Grafix ft. Ruth Royall – Alone: N1, test_downbeats_aligned
- 50:23  Wilkinson – Infinity (ft. ILIRA, Tom Cane & iiola) -> Etherwood – Sinking Sand: test_mixdown_beats_aligned_every_overlap_bar

## Release test failures

- guardrail N1 @ 24:17: JUnsLBoOp_Q enters -11 ms off the grid
- guardrail N1 @ 38:16: MoYkYkoeb84 enters -35 ms off the grid
- guardrail N1 @ 40:51: N-j7tIeGm1E enters -23 ms off the grid
- guardrail N1 @ 42:42: OPuVVhbkicU enters -19 ms off the grid
- pytest test_downbeats_aligned
- pytest test_every_deck_on_its_planned_bar
- pytest test_guardrails_zero_failures
- pytest test_mixdown_beats_aligned_every_overlap_bar

## Ladder

candidates 2, jobs 17, rejected {}, widen running


Filed automatically by weekly/wk.py (deadline ladder). Plan: `src2/plan_m9014_a0v3.json`; gate details in `deliver/9014/jobs/a0v3.result.json`.

