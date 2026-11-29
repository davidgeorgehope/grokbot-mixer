## BAND_EQ v4: length-aware pro curves, no templates (2026-11-29 morning). Better than v3, still misses the ship rule. Default stays OFF.

### What changed
- **v4 drops** the 8-template classifier (the v3 code path stays until v4 is checked at 16 bars): its scorer did no better than the prior (log-loss 1.716 vs 1.717).
- **v4 pack** (`band_eq_v4_len_2026-11-29`, `protrans/replica/band_eq/pack_v4`, fit by `band_eq/fit_len.py`): each of the 32 parameters is a pro median, weighted by how close each pro blend's length is to the planned blend length.
  - The length bandwidth per parameter is chosen by leave-DJ-out cross-validation (5 folds, 597 quality-passing pro blends, all DJs).
  - A per-pair LightGBM refiner is used only where it beats that median in at least 4 of 5 folds (5 parameters).
- Selected with `BAND_EQ_PACK=.../pack_v4`; the v3 pack stays the default pack while BAND_EQ is off. Tests: 26 pass (3 new for v4).

### What long-blend pros do (and short-blend pros don't)
Length conditioning cut cross-validated error where it matters:

| Parameter | Error before | Error after |
|---|---|---|
| Outgoing bass end level | 12.0 dB | 9.3 dB |
| Outgoing fader timing | 9.5 bars | 7.9 bars |
| Outgoing fader hold | 2.4 dB | 2.0 dB |
| Outgoing highs end level | 3.3 dB | 2.6 dB |

**32-bar blends:**
- Bass swap at the fader cross.
- Outgoing bass cut to −13.5 dB about 1 bar after the cross, over 3 bars; outgoing mids eased down over 6 bars.
- No outgoing highs lift.
- Outgoing fader held near 0 dB until about 20 bars after the cross.

**16-bar blends:**
- Outgoing bass left up (+3 dB) and outgoing highs lifted +6 dB.
- Outgoing fader pulled about 7 bars after the cross.

**Both-full bass overlap:** about 5 bars for long-blend pros by the same measure. So last night's "too much bass overlap" hypothesis was wrong; see the pumping cause below.

### 32-bar dev27, paired per blend
Same 27 placements, one job, same code for all arms. The off and v3 arms reproduced the 1 AM numbers exactly.

| | Off | v3 (templates) | **v4 (length)** |
|---|---|---|---|
| v2 vs pro (mean) | 37.50 | 35.89 (−1.61) | **36.49 (−1.01; 95% CI −3.44 to +1.10; 13 W / 12 L / 2 T)** |
| Bass handoff error (bars) | 10.43 | 7.01 (22 better / 3 worse) | **6.97 (22 better / 3 worse)** |
| Fade-shape error (dB) | 6.05 | 5.56 | 6.15 (11 better / 14 worse) |
| Lows-hole flags / mean | 6 / 16.4 dB | 0 / 9.9 dB | **1 / 8.9 dB** |
| Pumping flags | 6 | 5 | **3** |
| Hard fails | 6 | 6 (2 fixed, 2 new) | **3 (4 fixed, 1 new: liquid__23, pump 2.8 → 4.6 dB)** |

### Ship rule
**Not met.** v4 does not win v2 (−1.0, CI includes 0), and it still adds 1 new pumping hard fail. Per the rule, fresh18 and the joint engine were not run (they're checked only after a dev27 win). `joint_parity.json`, `rules.json` and the default are unchanged. `BAND_EQ_OFF=1` still forces it off.

### Real cause of the new pumping fails (v3 and v4)
"Pumping" here means a V-shaped dip in the summed level, not two loud basses.
- In liquid__23 (and u3Oi__01 under v3), the dip is the incoming track's own quiet bar just before its drop (blend bar 14; the drop is at bar 15).
- The current engine has the outgoing already gone, so the dip stays at 2.8 dB.
- BAND_EQ keeps the outgoing up and cuts its bass at the planned cross + 1 bar (blend bar 12–13), landing on that pre-drop bar and deepening the V (4.6–5.1 dB).
- A section-marker check showed pros' swaps sit only loosely on the incoming's marked drop (about 25% within 2 bars). So a "swap on the drop" rule is not supported as-is.

### Next
1. Learn the handoff anchor from audio, not the planned crossfader: pros' bass swap relative to the incoming source's own low-band onset or level step (measured per bar on the source, so it works live). Then time the outgoing bass cut on that anchor.
2. Biggest remaining v2 losses (sirenity__56 −19, sirenity__57 −15, u3Oi__11 −8) are nearly identical under v3 and v4. Inspect those three before more fitting.
3. Run v4 at 16 bars on dev27. If it beats v3 there too, make v4 the only pack and delete the template code.

**Data:**
- `joint_work/measure_dev27_z32{off,v3,v4}.json`
- `band_eq/paired_z32off_z32v{3,4}.json`
- `docs/BAND_EQ_V4_LENGTH_2026-11-29.md`

Separate infra bug found on the way (dated `*_work` inputs broken by the 3 AM offload): #43.
