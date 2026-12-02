## Mix 12: "Mix into Remedy isn't great" (the listener, 12-02 after listening). RCA

Blend #12 `04459SswOpM` (Logistics – In Your Eyes) → `sObzaBqaBRQ` (Dimension ft. TS Graye – Remedy). Mix bars 1600–1616 = **36:47–37:09**. Plan window `['la',176,160,48,16]`, 16-bar crossfader blend, pack_v4, `in_bass: already@0`, bass_swap 1612.87–1614.88. QA/gate said PASS (blend 12 PASS in r1i; ears `dis_p90` 0.536 was the highest of the 21 blends, `beatoff_bars` 1). All numbers below are from the rendered `src2/mix12_master.wav` / `mix12.mp3` and the source wavs, not the tests. Artifacts: `deliver/mix12/rca_remedy/` (RCA.md, rca_remedy_overview.png, blend12_engine_diag.png); listen clips in iCloud `DJ Mixes/Listen/Mix 12 Remedy/`.

### Fault 1: the outgoing phrase is heard twice in a row (36:24–37:09), a length-pad artifact
- Deck map for In Your Eyes: src bars 16..175, then **src 160..175 again** under the blend. Mix bars 1584–1599 and 1600–1615 are the same 16 bars. Waveform xcorr (300–6k band) of bar pair (k+2 bars) vs +16: 0.94, 0.94, 0.87, 0.90, 0.93, 0.89 for 1584..1589, lag 0.2 ms (sample-identical). It only decays as Remedy gets louder. The In Your Eyes vocal hooks (src 160, 166, 174) therefore repeat verbatim.
- The original plan (`plan_mix12.json`, r1c, r1e, r1h partial) had `['n',176,None,48,16]`: **identical blend content, no repeat**. It became `['la',176,160,48,16]` in the r1h "rewindow+pad" chain (`jobs/mix12-r1h.log:259/283`: "rewindow+pad 04459SswOpM cost 76.3 … len=58.64"; rebuilt in `mix12-r1i.log:8`). It was added purely to reach the 60-min floor.
- Final master is 61.97 min; minus this 16-bar loop (22.07 s) it would be 61.60 min, so by arithmetic this loop was not needed once the later changes landed. Pads are added greedily and never pruned.
- Same family as the "echo" the listener hears (`plan_search.py:284` comment "outgoing phrase heard 3x") and "outgoing track ends in a weird place" (Deeper→Sweet Lies).

### Fault 2: a 2-bar bass hole at the end of the blend (37:06.2–37:09.0, mix bars 1614–1616)
- Sub/bass (25–120 Hz) at quarter-bar resolution: ≈ −14 dB around it; **−31…−34 dB for 2 bars**; back to −13 dB at bar 1616 (i.e. 17–20 dB hole, then full bass slams back). Per-bar 150 Hz low band: 1613 −16.4, **1614 −27.7, 1615 −23.8**, 1616 −13.5.
- Cause: the engine cuts In Your Eyes' bass in `bass_swap` [1612.87, 1614.88], but Remedy's **own bass is out for src bars 60–63** (= mix 1612–1615; source low band −30.7/−35.4/−36.5/−28.4 vs −18.1 normal; Remedy repeats this 4-bar bass-out every 16 bars: 60–63, 76–79, …). In Your Eyes src bar 175 (phrase end) is a bass gap too. `in_bass` reports `already@0` because it only checks where Remedy's bass first enters (bar 48), not that it drops out again inside the blend.
- Why every check passed: `bassgap.check` measures per bar (1 bar integrated) vs median of ±4 neighbours with GAP_DB 9.84 (pro p95). Bar 1614 is 13 dB under; bar 1615 is only ~8.8 dB under (its second half has a short bass note), so the run is 1 bar and `L<=1` is ignored. A bar-integrated metric under-reads a 2-bar hole that is 17–20 dB deep at sub-bar resolution. `sum_lows_dip_db` in the diagnostics JSON = 14.7 dB (unused as a gate). The source-breakdown exemption (both decks dip) would also apply here, but I did not confirm which path let it through.
- Pro data (`protrans/replica/protrans_decisions.json`, 33 pro blends): longest run where both decks' bass is < −15 dB: 0 in 27/33, 1–2 samples in 5, 5 in one. A 2-bar hole is within pro range but rare (~9%). (I did not check vocal activity in the pro holes.)

### Fault 3 (smaller): last 2 bars are messy
At 1614 In Your Eyes' vocal hook (src 174, −29 dB) and Remedy's vocal (−25 dB, in since src 55 = 1607) overlap while In Your Eyes' fader is dumped (pack_v4 phrase-exit dump: −12/−30 dB, silent by ~1615) into the bass hole. `vocal_clash_bars` = 0 (the planner's overlap measure doesn't see this one bar).

### Measured NOT to be the problem (keep in proportion)
- Beat grid: kick/snare phase on both decks within ~22 ms of the bar grid (A-solo bars 1588–1599 vs B-solo 1617–1627); diag per-bar offsets −170 ms at 1612–13 are fill/off-beat artifacts; halfbeat check OK; loop seam 0.2 ms.
- Key: bass-note progressions are the same family in both (In Your Eyes G / A# / D# / G#; Remedy G / F / C-D# / D#), Camelot 5B→6B ok.
- Level: +2 dB step at 1616 (−12.7 → −10.8 dBFS per-bar RMS), not a jump.
- Drop-on-drop: 8 of the 21 Mix 12 blends enter with both tracks in a drop, so this alone does not separate this blend. (Pros: median incoming entry is 12 bars before its first drop; both-in-drop at entry in 4/33.) Remedy is entered exactly at its drop1 (src 48, rel 0).

### Where the pipeline went wrong (first point)
1. Repair `pad` step (r1h): loop-pad chosen by cost only; no check that the loop duplicates audible content directly before the blend, and no pruning once the length floor is passed. → Fault 1.
2. Engine bass handoff + planner: the handoff and the planner's `in_bass` ignore the incoming deck's own bass-out inside the blend. → Fault 2.
3. QA: BASSGAP is bar-integrated and 1-bar-run-exempt. → Fault 2 passed.

### Proposed fixes (general, both engine and joint picker, no per-track rules; nothing changed yet)
- **P1 (pad):** after the repair loop passes MIN_LEN, run a prune pass: remove loop-pads (highest cost first) while length stays ≥ 60 + margin; and in the picker make `la`/`ab` cost include "the looped phrase is the one just played adjacent" (always true for `la`, so it is the existing LOOPPEN; apply it to pad moves too). Confidence this removes Fault 1 here: 90%; that it is what the listener heard: ~55%.
- **P2 (bass):** in the bass handoff, delay/extend the outgoing bass cut so the outgoing bass stays until the incoming source bass is present (use the source per-bar low band `bar['low']`: incoming bass-out bars = low < body − 9 dB); and add to the picker's window score the predicted summed-lows dip from the two sources at the planned swap (`sum_lows_dip`). Needs to be proven on Mix 11 + pro blends (no regressions) before it is default. Confidence it removes Fault 2: 70%.
- **P3 (QA, later):** make BASSGAP sub-bar (½-bar) with GAP_DB re-calibrated against pro at that resolution. Calibrate on pros/Mix 11 first, do not loosen anything.

Overall confidence that P1+P2 fix what the listener heard as "not great": ~65%. Clips for his ears: `Remedy blend.mp3` (bars 1592–1620, 36:36–37:15) and `Remedy blend - bass gap.mp3` (bars 1608–1620).
