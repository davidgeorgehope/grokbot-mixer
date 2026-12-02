## Update: drum / percussion density clash in the Remedy blend (36:36–37:15)

the listener's listen: the bass gap is fine (P2/P3 dropped). The problem is **drums seem to clash, not off-beat, too much going on**. Per-bar, per-deck analysis of the real engine render (bars 1584–1624), compared with pros and Mix 11 v4.

**What is in the audio**
- Alignment is not the issue: hits per bar are unchanged and Remedy's snare/hat positions are a subset of In Your Eyes' (IYE). It is level and spectral mass.
- Engine EQ on IYE (outgoing) for 1607–1613: hats **+6.0 dB**, crack (1–5 kHz) **+3.5 dB**, snare body (150–400 Hz) **−5.5 dB**, kick unchanged, fader at 0 dB until 1614 (then a dump). Remedy (incoming) is at full level by 1607.
- Both full kits overlap for **7 bars (1607–1613)**. The summed hats/crack/highs run **+6 to +6.9 dB above IYE alone** for those 7 bars, which is the "too much going on".
- The repeated IYE phrase (loop-after) does NOT lengthen the overlap: it is 16 bars either way.

**Pros (real numbers; median, IQR, N)** — protrans dev/official/fresh + corpus deck levels, `band_eq.measure_levels`
- Both decks within 6 dB of full on the fader, 12–20-bar blends: median **3** bars (2–5), p90 9, N=94. Drop→drop ≤24 bars: median **3** (2–4), p90 5.2, N=29. Ours here: **7** (above pro p90 for drop→drop).
- Outgoing channel first drops below −6 dB at median **0.35** of the blend (IQR 0–0.62; N=94), drop→drop **0.09** (0–0.32; N=29). Ours: **0.88**.
- Outgoing highs EQ vs fader during the overlap: median **−1.4 dB** (IQR −5.7…+1.0, p90 +2.4, N=93). Ours: **+6.0**, above p90.
- Pros mostly trim the outgoing deck early or hold its highs down, rather than boosting them. Entering the next drop they typically do not hold two full kits together for more than ~3 bars.

**Ours vs distribution**
- Every 16-bar blend in Mix 12 (13) and in Mix 11 v4 (13, the mix the listener loved) uses the identical recipe: outgoing highs +6 dB, outgoing fader held to 0.88 of the blend. So this is **systemic, not unique to this blend**. In both mixes, the both-full overlap is 7–12 bars (this blend is at the short end). The measured highs rise (+6.6 dB) is mid-pack: Mix 12 dense blends +5.3…+7.4, Mix 11 v4 +3.5…+9.2. Honest read: this blend is where the systemic recipe is audible to the listener; it is not an outlier on the numbers I can measure.
- This blend also has the deepest outgoing mid cut of the 13 Mix 12 16-bar blends (−6.7 dB; Mix 11 v4 min −5.3), so the outgoing deck reads as a hat/crack-only layer over Remedy's full kit.

**First place the pipeline went wrong**
BAND_EQ pack_v4 (length-conditioned, 16-bar bucket) learned outgoing highs `end_db` median **+5.3** (64% ≥ +3 dB, N=53) from NNLS deck-separation curves. With better-separated data (pack_v5_adaptive, N=125) that median is **0.0** (27% ≥ +3), and direct deck-level pro measures give −1.4 above. The engine applies the v4 median literally (clipped to +6) to every 16-bar blend, and the outgoing fader hold sits at ~0.88. Nothing in the planner or the joint picker scores drum density or full-kit overlap: `src2/drumclash.py` is alignment-only (DJ-1 drum-clash work; calibrated to pro p95 on kick/snare alignment), so no gate sees this.

**Candidate fixes tested (not shipped)**
- pack_v5 curves on this blend only (dry meta and real render chain): hats −1.8…−2.6 dB for 1607–1612, mids +2.2…+2.9. Effect is small (highs mean |diff| 0.75 dB; corr 0.40 vs shipped from other bars): not audibly different enough to justify an A/B.
- BAND_EQ_OFF (pre-v4 high swap): highs −4 to −10 dB in 1606–1608 but it also moves B's bass-out hole forward (4 bars, 1612–1615 vs 2 shipped) because the bass handoff changes. Confounded, so no A/B was made.
- **No A/B pair was built**: no principled engine candidate isolates the drum EQ cleanly without hand-tweaking.

**Proposed fix (general, goes into both default engine and joint picker)**
1. Replace the v4 16-bar outgoing-highs median (+5.3) with the pro deck-level/v5 value (≈0 dB, floor, never a boost) in the default engine pack and in the picker's EQ model.
2. Add a full-kit overlap term: count bars where both decks are within 6 dB on the fader AND both in drop/dense sections; cap at pro p90 for drop→drop (≈5 bars; pro median 3) by pulling the outgoing fader earlier (or shortening the overlap), applied in the engine and as a penalty in the picker score so it can choose lower-overlap pairs.
3. Validate: pro replica blends (protrans dev/official/fresh) must not regress; Mix 11 v4's 13 16-bar blends will change (they use the same recipe), so check that those move toward pro numbers, not away.
Confidence: ~45% that this removes what the listener hears. The EQ-only change is only ~2 dB on hats because Remedy's own hats dominate; the overlap cap is likely the bigger lever but untested in audio.

Artifacts: `deliver/mix12/rca_remedy/rca_remedy_drums.png`, scripts in the same dir (`drum_ana.py`, `lane_stats.py`, `pro_stats.py`, `plot_drums.py`).
