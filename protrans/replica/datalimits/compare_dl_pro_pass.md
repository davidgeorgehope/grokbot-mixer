## Pro pass: dev27
### Pro pass (pros are the gold standard)
| arm | n | exit err (bars) | cue err | overlap err | exit within 16 | cue within 16 |
|---|---|---|---|---|---|---|
| default | 27 | 32.4 | 29.2 | 6.2 | 41% | 41% |
| sxdl | 27 | 32.4 | 29.2 | 6.2 | 41% | 41% |
| joint | 27 | 31.5 | 25.8 | 9.3 | 37% | 44% |
| joint_legacyfb | 27 | 30.3 | 29.8 | 6.8 | 41% | 41% |
| joint_sx | 27 | 31.5 | 25.8 | 9.3 | 37% | 44% |
| joint_sx_dl | 27 | 44.9 | 26.7 | 9.5 | 26% | 48% |
| random pro decision (null) | 1339 | 55.9 | 33.1 | 10.6 | | |

`default` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 1 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 1 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 4 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

`sxdl` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 1 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 1 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 4 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

`joint` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 0 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 1 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

`joint_legacyfb` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 0 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 1 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 4 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

`joint_sx` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 0 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 1 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

`joint_sx_dl` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 1 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 4 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |
## Pro pass: fresh18
### Pro pass (pros are the gold standard)
| arm | n | exit err (bars) | cue err | overlap err | exit within 16 | cue within 16 |
|---|---|---|---|---|---|---|
| default | 18 | 45.0 | 28.5 | 10.4 | 44% | 56% |
| sxdl | 18 | 45.0 | 28.5 | 10.4 | 44% | 56% |
| joint | 18 | 39.2 | 27.5 | 13.9 | 50% | 56% |
| joint_sx | 18 | 39.2 | 27.5 | 13.9 | 50% | 56% |
| joint_sx_dl | 18 | 73.0 | 25.7 | 14.7 | 11% | 56% |
| random pro decision (null) | 1339 | 55.9 | 33.1 | 10.6 | | |

`default` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 1 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 1 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

`sxdl` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 1 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 1 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

`joint` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 0 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 1 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 2 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

`joint_sx` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 0 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 1 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 2 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 0 |  | no pro data (needs decks/plan) |

`joint_sx_dl` named hard checks vs pro:

| check | fails this run | pro fail rate | read as |
|---|---|---|---|
| beat_clash | 1 | 3.0% | trustworthy (pros pass it) |
| bass_hole | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| pumping | 2 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| incoming_vanish | 0 | 6.1% | SUSPECT: pros fail it too, weak evidence |
| halfbeat_fail | 1 |  | no pro data (needs decks/plan) |

Suspect checks (> 5% of pro blends fail): E1, E4, G1, N1_level_step, P1, hardcheck_bass_hole, hardcheck_incoming_vanish, hardcheck_pumping, hardcheck_v2_hole, test_global_grid_no_drift