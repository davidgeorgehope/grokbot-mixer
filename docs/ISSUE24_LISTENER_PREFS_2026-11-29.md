# Issue #24: listener verdicts in the joint length picker (2026-11-29)

## Promotion (2026-11-29 evening ET)

the listener approved promoting `joint_pack_v24lb` as the default ML picker pack. Rollback is explicit: `JOINT_V24LB_OFF=1` or `JOINT_PACK` pointing at the previous r1 pack (`joint_pack`). Missing packs raise; there is no silent fallback.

Render + hard-check eval (`eval-v24lb-1129` + fresh18 rerun after #47):

- **dev27** v24lb: n=27, hard fails 0 (same as r1, default engine had 6), length mix 59 / 15 / 26 (8 / 16 / 32), two lows-hole flags. v1/v2 34.6 / 36.42 vs r1 36.93 / 37.69.
- **fresh18** v24lb: n=18, hard fails 0 (r1 had 1 pump/hard fail), fade_err 9.82 (r1 11.31, default engine 7.9), length mix 16 / 0 / 2.

The hard per-mix length quota stays off. 16-bar blends are still underused on fresh18 (0 of 18). Out-of-fold dev27 from this eval was only n=2 and is not a complete OOF number.

Folded the listener's Mix 11 engine A/B verdicts into the joint picker's training. The live pack was not promoted.

## Cause of the short-blend bias

The live joint pack (r1, 2026-11-27) was trained on 1,001 dev rows. KushSessions alone is 534 of those and is 8-bar heavy, so the model learns "almost always 8". Last night's official/fresh runs of this pack were 85-100% 8-bar blends.

Listener verdicts never actually moved the model:

- `pref_rows` and `pref_weight` only counted `preferred == "ours"`.
- Only 1 of 7 `listener_prefs.jsonl` rows had that label, so the weight stayed 0 (the ramp starts at 3).
- The four Mix 11 rows used `preferred: "default"` or `"joint"` and crate track ids, so they were skipped.

The hard per-mix length quota (n1129) improved the length mix but still trailed the default engine and added 2 pumping flags. It stays off. Blend length should be learned per pair, not forced.

## What changed

- `listener_prefs.py` turns engine A/B verdicts (joint vs default), including Mix 11 pairs built from crate sections, into training groups. Labels are the winner's exit, cue, and length. Strength: mild=0.5, tiny=0.25, else 1.
- `pref_weight` counts all usable verdicts (1 ours + 1 tiny engine A/B + 4 Mix 11 = 6), so the ramp turns on (base weight 5.0).
- A "preferred pro" row is not duplicated; that placement is already the official label.
- Tests: `protrans/tests/test_listener_prefs.py`.
- Two retrains at the r1 hyperparameters (32 seeds, leaves 7, 150 trees, length-term weight 4). Live pack unchanged. Packs are `joint_pack_v24` (prefs only) and `joint_pack_v24lb` (prefs plus length- and DJ-balancing). Rollback if one is later promoted: `JOINT_PACK=joint_pack`.

## Decision-level results

No renders. Locked holdout not opened. Placement error is bars from the pro exit+cue (lower is better). Length mix is reported as 8 / 16 / 32 shares. Dev27 is in-sample for every pack trained on all dev rows.

### fresh 100 (pro 40 / 40 / 20)

| pack | 8 / 16 / 32 | place | exit | cue | length hit |
|---|---|---|---|---|---|
| live r1 | 96 / 1 / 3 | 63.56 | 38.69 | 24.86 | 0.40 |
| v24 (prefs only) | 95 / 1 / 4 | 64.03 | 39.45 | 24.58 | 0.40 |
| v24lb (prefs + length/DJ balance) | 63 / 10 / 27 | 63.40 | 37.65 | 25.75 | 0.36 |
| lb0 (balance, no prefs) | 71 / 6 / 23 | 64.94 | 39.07 | 25.88 | 0.39 |
| lbpv (balance + length price) | 33 / 9 / 58 | 63.97 | 37.75 | 26.22 | 0.28 |

### official 33 (pro 12 / 24 / 64; this set is 32-bar heavy)

| pack | 8 / 16 / 32 | place | exit | cue | length hit |
|---|---|---|---|---|---|
| live r1 | 28 / 2 / 3 | 73.23 | 38.47 | 34.77 | 0.21 |
| v24 | 28 / 2 / 3 | 73.72 | 38.47 | 35.25 | 0.21 |
| v24lb | 18 / 2 / 13 | 60.47 | 30.16 | 30.31 | 0.36 |
| lb0 | 20 / 2 / 11 | 56.33 | 25.29 | 31.04 | 0.33 |
| lbpv | 7 / 2 / 24 | 55.36 | 25.29 | 30.07 | 0.58 |

### dev27 (pro 33 / 56 / 11; in-sample)

| pack | 8 / 16 / 32 | place | exit | cue | length hit |
|---|---|---|---|---|---|
| live r1 | 25 / 0 / 2 | 57.27 | 31.06 | 26.21 | 0.30 |
| v24 | 23 / 1 / 3 | 56.51 | 31.19 | 25.32 | 0.30 |
| v24lb | 17 / 3 / 7 | 68.49 | 40.16 | 28.33 | 0.26 |
| lb0 | 19 / 1 / 7 | 77.04 | 49.65 | 27.40 | 0.33 |
| lbpv | 8 / 3 / 16 | 76.48 | 48.15 | 28.33 | 0.19 |

### fresh 18 (pro 39 / 33 / 28)

| pack | 8 / 16 / 32 | place | exit | cue | length hit |
|---|---|---|---|---|---|
| live r1 | 18 / 0 / 0 | 66.75 | 39.21 | 27.54 | 0.39 |
| v24 | 18 / 0 / 0 | 69.86 | 42.32 | 27.54 | 0.39 |
| v24lb | 14 / 0 / 4 | 50.41 | 25.72 | 24.69 | 0.33 |
| lb0 | 16 / 1 / 1 | 53.42 | 25.88 | 27.54 | 0.33 |
| lbpv | 6 / 3 / 9 | 49.85 | 24.11 | 25.73 | 0.33 |

On the 6 training verdicts themselves, v24lb hits the preferred length on 5 of 6. The miss is the tiny 8-bar A/B on `joe_syntax_hospital__00`, where it kept the stronger 16-bar "ours" verdict on the same pair. Live, v24, and lb0 still pick 8 bars on all 6.

## Ship rule

Not promoted. Prefs alone do not move the 8-bar collapse. Prefs plus length/DJ balancing is the first pack that both learns the Mix 11 lengths and moves the out-of-sample length mix toward the pros without flipping to 32-bar overuse. Placement holds on fresh 100, and improves on official 33 and fresh 18, but gets worse on dev27, and there is no render / hard-check eval yet, so it does not clear the ship rule.

The hard quota stays off. 16-bar blends are still underused versus the pro share (especially on fresh 18). The default engine was not changed; these verdicts now train the joint picker only.

If this continues: out-of-fold dev27 numbers, then a sized render eval on dev27 and fresh (hard fails and audio), and only then a possible promotion with `JOINT_PACK=joint_pack` as the rollback.
