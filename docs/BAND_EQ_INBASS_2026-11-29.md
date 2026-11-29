## BAND_EQ: incoming-bass-timed outgoing cut (2026-11-29)

v4 curves stay (length-aware pro medians, pack_v4). The outgoing bass *cut* is no longer timed only off the crossfader midpoint.

### Why
On liquid__23 (32-bar v4) the planned cross sits 8 bars into the blend. v4 cut the outgoing bass ~1 bar after that, which landed on the incoming track's own quiet pre-drop bar (source 44–46, mix 174) and deepened a V-dip 2.8 → 4.6 dB. The incoming drop body arrives at source bar 48 (blend bar 16). Long-blend pros overlap full bass by the already-learned `both_full_bars` and time the outgoing cut off where the incoming *source* bass actually enters.

### Detector (same live and on corpus)
`source_bass_entry` / `incoming_bass_in_blend`: first `hold=2` bars that sit at the track's own loud lows (80th percentile of its per-bar <150 Hz energy — the same body idea `sections.py` uses for drops). Not a hand-coded dB gap. Walks the incoming deck's `full_map` so loops stay correct. Missing lows raise `BandEqError` (no silent fallback to the fader).

- **first** (enters mid-window): swap/cut anchor = entry + 0 bars. The 0 is the pro median of `max(0, bass_swap − entry)` on 59 mid-window st-backed quality pro blends (we floor at 0 so early mix-NNLS "swaps" cannot pull the cut back onto a quiet pre-drop). The overlap after that is the already-learned `both_full_bars`.
- **already** (opening bars already at body) or **never** (body never reached in the window or 8 bars after): keep the v4 fader-cross + `swap_vs_fader` anchor, logged as `cut_anchor=fader_cross`.

Default and joint both go through `apply_engine` (joint still supplies `BAND_EQ_PICK` params; the entry is measured at apply time from the same source lows). Rollback: `BAND_EQ_OFF=1` still turns the whole module off. Flag stays off until the ship rule passes.

### liquid__23 plan check (same v4 params, new anchor)
Incoming YaDwXxH-b4A cued at source 32; entry detected at source 48 / blend bar 16, `cut_anchor=in_bass`. Outgoing lows stay full through the quiet pre-drop (mix 172–176) and only fall after the drop + learned overlap.
