## BAND_EQ: incoming-bass-timed outgoing cut (2026-11-29)

v4 curves stay (length-aware pro medians, pack_v4). The outgoing bass *cut* is no longer timed only off the crossfader midpoint.

### Why
On liquid__23 (32-bar v4) the planned cross sits 8 bars into the blend. v4 cut the outgoing bass ~1 bar after that, which landed on the incoming track's own quiet pre-drop bar (source 44–46, mix 174) and deepened a V-dip 2.8 → 4.6 dB. The incoming drop body arrives at source bar 48 (blend bar 16). Long-blend pros overlap full bass by the already-learned `both_full_bars` and time the outgoing cut off where the incoming *source* bass actually enters.

### Detector (same live and on corpus)
`source_bass_entry` / `incoming_bass_in_blend`: first `hold=2` bars that sit at the track's own loud lows (80th percentile of its per-bar <150 Hz energy — the same body idea `sections.py` uses for drops). Not a hand-coded dB gap. Walks the incoming deck's `full_map` so loops stay correct. Missing lows raise `BandEqError` (no silent fallback to the fader).

- **first** (enters mid-window): swap/cut anchor = entry + 0 bars. The 0 is the pro median of `max(0, bass_swap − entry)` on 59 mid-window st-backed quality pro blends (we floor at 0 so early mix-NNLS "swaps" cannot pull the cut back onto a quiet pre-drop). The overlap after that is the already-learned `both_full_bars`.
- **already** (opening bars already at body) or **never** (body never reached in the window or 8 bars after): keep the v4 fader-cross + `swap_vs_fader` anchor, logged as `cut_anchor=fader_cross`.

Default and joint both go through `apply_engine` (joint still supplies `BAND_EQ_PICK` params; the entry is measured at apply time from the same source lows). Rollback: `BAND_EQ_OFF=1` or `BAND_EQ=0` turns the whole module off.

### liquid__23 plan check (same v4 params, new anchor)
Incoming YaDwXxH-b4A cued at source 32; entry detected at source 48 / blend bar 16, `cut_anchor=in_bass`. Outgoing lows stay full through the quiet pre-drop (mix 172–176) and only fall after the drop + learned overlap.

### Promotion (2026-11-29, ~70% confidence on audible faults)

Promoted as the default in both engines (`rules.json` / `rules_env.DEFAULTS` `BAND_EQ=1`, default pack `pack_v4`). Rollback remains `BAND_EQ_OFF=1` or `BAND_EQ=0`. The v3 8-template pack is kept at `band_eq/pack/` (`BAND_EQ_PACK`) because 16-bar v3 (`sx_b1`) still beats 16-bar v4+in-bass on hard fails (4 vs 6) and composite v2 (40.57 vs 39.94).

the listener's 2:22 PM ET rule: promote once confidence is ~70%, weighing hard fails / lows-hole / pump / bass handoff over a flat composite v2, then re-render an old mix for his ears. Git + rollback flags are the safety net.

| set | engine | len | off v2 | v4ib v2 | off hf/pump/hole | v4ib hf/pump/hole |
|---|---|---|---|---|---|---|
| dev27 | default | 16 | 39.92 | 39.94 | 6 / 4 / 7 | 6 / 3 / 3 |
| dev27 | joint | 16 | 37.61 | 37.69 | 0 / 0 / 2 | 0 / 0 / 0 |
| dev27 | default | 32 | 37.50 | 35.52 | 6 / 6 / 6 | 2 / 2 / 0 |
| dev27 | joint | 32 | 34.34 | 34.18 | 5 / 4 / 3 | 2 / 1 / 0 |
| fresh18 | default | 16 | fade 8.83 | fade 7.90 | 3 / 3 / 1 | 0 / 0 / 0 |
| fresh18 | joint | 16 | fade 11.92 | fade 11.31 | 2 / 2 / 1 | 1 / 1 / 0 |

Fresh "32-bar" arms wrote the same 16-bar (joint: 8-bar) windows — the stretch did not stick — so those numbers are not a true 32-bar fresh eval. Dev 32-bar is a real stretch.

No new hard fails on fresh18. The remaining fresh joint fail is pre-existing `ukf__27`. Target liquid__23 32-bar default: pump 2.8 / hole 29.37 (flagged) → pump 0.9 / hole 1.97, cut_anchor=in_bass; audio confirmed (lows stay ~-13 dB through the pre-drop; old v4 dipped to ~-24).

16-bar default is the mixed cell (same hf count): liquid__23's new hard is beat_clash with much better v2 (42.61→51.76), pump (2.6→0.8) and unflagged hole; liquid__10 is a real new pump (2.4→4.6) on the `never` / fader-cross path, not the new entry timing. Two ugly pumps were fixed (Tnnrrq__13, u3Oi__11). Holes 7→3. Not a major regression.

32-bar default vs off: 5 hard fails fixed, 1 new pump (liquid__14). vs old v4 also a new liquid__10 pump; liquid__23 and others fixed. Joint 32: 5→2, no new fails.
