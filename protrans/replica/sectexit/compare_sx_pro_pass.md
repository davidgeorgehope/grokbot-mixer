## Pro pass: fresh18
### Pro pass (pros are the gold standard)
| arm | n | exit err (bars) | cue err | overlap err | exit within 16 | cue within 16 |
|---|---|---|---|---|---|---|
| default | 18 | 45.0 | 28.5 | 10.4 | 44% | 56% |
| sx | 1 | 63.9 | 1.8 | 10.8 | 0% | 100% |
| random pro decision (null) | 1339 | 55.9 | 33.1 | 10.6 | | |

`default` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 1 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 1 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

`sx` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 0 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

Suspect checks (> 5% of pro blends fail): E1, E4, G1, N1_level_step, P1, hardcheck_bass_hole, hardcheck_incoming_vanish, hardcheck_pumping, hardcheck_v2_hole, test_global_grid_no_drift