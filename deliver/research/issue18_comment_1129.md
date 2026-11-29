## BAND_EQ eval (band-eq-eval-1128): does not meet the ship rule. Default stays OFF.

**What was built and evaluated:** learned per-deck channel fader plus low/mid/high curves, in both engines, with `BAND_EQ_OFF=1` as the rollback.
- Pack: `band_eq_v3_2026-11-28`, fitted on the 597 pro blends whose handoff is clearly observed and whose deck separation passes the quality check.
- Parity: the joint picker chooses the record (`band_eq_by_win`), and render applies it exactly. A stale or unknown record raises an error.
- Interaction: `TAIL_EXIT` is explicitly superseded when BAND_EQ is on. No silent fallbacks.

### Results (BAND_EQ on vs off; v2 = blend score vs pro, higher is better)

**Default engine (`mix_simple`):**

| Set | v2 / fade error | Hard fails | Other |
|---|---|---|---|
| dev27 | v2 **+0.64** (95% CI −0.87 to +2.31); 14 W / 10 L / 3 T | **6 → 4** (fixed 2 pumping) | lows-hole flags 7 → 4, but 1 new (sirenity__14) |
| fresh18 | fade error **7.35 → 7.86** (worse on 14 of 18) | **1 → 1** (fixes `__16`, **new** pumping fail on `__23`, 5.9 dB) | swap error 9.74 → 8.32 (better), lows dip 21.4 → 16.9 (better) |

**Joint picker:**

| Set | v2 / fade error | Hard fails | Other |
|---|---|---|---|
| dev27 | v2 **+0.02**; 6 W / 13 L / 8 T | 0 → 0 | 1 new lows-hole flag (u3Oi__04) |
| fresh18 | fade error **9.92 → 11.45** (worse on 17 of 18) | 1 → 1 | swap error 6.43 → 5.73 (better) |

**Ship rule:** wins on dev27 and fresh18, fewer hard fails, no new faults, in both engines. It misses on every count except default-engine dev27 hard fails. The bass handoff gets closer to the pros, but the learned fader timing makes overall fade shape worse on the fresh mix, and it adds new faults.

### Hard fail `ukf_drum_bass_wVp_VlkWqxI__27` (exit 42, cue 4)
This is caused by the pair and the joint picker's window, not BAND_EQ.
- The joint window `['n',160,None,48,8]` fails the pumping check with BAND_EQ **off** too: 7.5 dB, and 8.6 dB with BAND_EQ on.
- The default engine's 16-bar window passes in both arms.

### 32-bar blends
- Evidence so far is thin: only 2 joint dev27 blends were 32 bars, and both lost (v2 −7.94, lows hole 8.7 → 10.8 dB). The default engine never picked 32.
- With 16-bar blends, the learned outgoing cut can only land about 6 bars after the cross; the pros land about 14.
- A targeted arm is queued: the same 27 dev placements stretched to 32 bars, EQ off vs on (`jobs/band_eq_x32_1129.sh`). Results will follow here.

### What to try next
1. Refit the fader timing and hold against UKF-style pros. Fresh fade error is the main loss, and per-pair fader params look off there.
2. Let blend length grow so the outgoing cut can reach the pros' ~14 bars. Ties into the DATA_LIMITS / blend-length issues.
3. Decide on the 32-bar arm result above. If BAND_EQ wins at 32 bars, ship it only for long blends.
4. The template scorer is no better than the prior (log-loss 1.716 vs 1.717). Pick per-pair params from pair features, or drop the templates.

### Listening test
`deliver/ab/band_eq_1128/` has 3 pairs, each from a different DJ mix.
- Placement is identical on A and B; only the EQ and fader moves differ.
- Every band differs by at least 2 dB for 4 or more bars across the blend.
- The PNGs show 4 lanes per deck.
- Survey: rate A, rate B, prefer (no pro clip).
- The first auto-picked pair set was replaced: it had near-identical mids or highs, and the mp3s were empty because of a clip-origin bug. The bug is fixed.
