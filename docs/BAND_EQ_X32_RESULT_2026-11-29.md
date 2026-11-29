## 32-bar follow-up (band-eq-x32-1129): BAND_EQ still misses the ship rule. Not enabled, even for 32-bar blends only.

**Setup:** same 27 dev placements (same outgoing end bar and cue), each stretched to a 32-bar blend, rendered with BAND_EQ off vs on in the default renderer. Comparison is per blend (on minus off). Hard checks are unchanged.

| Measure | Off | On | Read |
|---|---|---|---|
| v2 vs pro (higher better) | 37.50 | 35.89 | mean −1.61 per blend (95% CI −4.01 to +0.41), median +0.08; **10 wins / 12 losses / 5 ties** |
| Fade-shape error vs pro (dB, n=25) | 6.05 | 5.56 | slightly better; 12 better / 10 worse |
| Bass handoff error vs pro (bars, n=25) | 10.43 | 7.01 | **clearly better; 22 better / 3 worse** |
| Lows-hole flags | 6 | **0** | better; mean lows hole 16.4 → 9.9 dB |
| Pumping flags | 6 | 5 | |
| Hard fails | 6 | 6 | **2 fixed, 2 new** |

**Hard fails in detail:**
- Off fails 6: u3Oi__04, u3Oi__07, u3Oi__11, liquid__03, liquid__10, sirenity__56.
- On fails 6: u3Oi__01, u3Oi__07, u3Oi__11, liquid__03, liquid__10, liquid__23.
- 4 fail in both arms: 3 pumping, plus liquid__10's deep lows dip (about 42 dB in both arms).
- BAND_EQ fixes u3Oi__04 and sirenity__56.
- BAND_EQ adds **new pumping fails** on u3Oi__01 (pump 3.7 → 5.0 dB, v2 −16) and liquid__23 (2.8 → 5.1 dB).
- Big v2 losses: sirenity__56 (−18, even though its hard fail is fixed), u3Oi__01 (−16), sirenity__57 (−12), u3Oi__11 (−7).

**Why it missed:** the ship rule needs "meaningfully better with no new audible faults". v2 is lower on average, and there are 2 new pumping hard fails. The bass handoff and lows-hole gains are real, but they don't carry the overall score.

**Likely cause (to test next):**
- Every losing and new-fail blend used template 0.
- In each, both basses play at full for 3.6–7.7 bars (`bass.pair.both_full_bars`), and the outgoing highs get a small lift (+0.5 to +1 dB).
- On a 32-bar blend, two full basses overlapping that long is the kind of thing that trips the pumping check.

**Next:**
1. Cap or re-learn `both_full_bars` from long-blend pros only (pros overlap full basses briefly).
2. Make template choice depend on blend length, or fit a separate pack for 32-bar blends.
3. Re-run this same arm.

**State:** `BAND_EQ` stays off by default in both engines. `joint_parity.json` is unchanged (BAND_EQ is "read", env-gated). `BAND_EQ_OFF=1` still forces it off.
- Data: `joint_work/measure_dev27_x32{off,on}.json`
- Per-blend fade and handoff errors: `band_eq/x32_paired_errs.json`
- No new A/B clips. the listener's blind verdict on the three 16-bar pairs is still pending.
