**Found while building Mix 13 (2026-12-04, about 9 PM ET).**

The planner veto `open_lows_hole` in `mix12/veto_windows.py` bans a window when the outgoing lows at the blend start are at least `HOLE_DB=7` dB under the track body and the incoming bass isn't already playing.

**Checked against pros** with the new tool `protrans/calib_open_lows_hole.py` (corpus_v2 features with the pro_exclusions applied; blend start = `outgoing_exit_bar`; bass from `sections.bass_by_section`):
- 1206 pro blends were measured. The 7 dB veto **fires on 25.5% of them**, well over the pro_pass SUSPECT rate of 5%. Pros routinely start a blend over an outro or breakdown whose bass is gone.
- Hole size on pro blends where the incoming bass isn't already playing: p50 3.8 dB, p90 36.0 dB, p95 45.9 dB.
- `late_in_bass` fires on only about 3% of pros, so it stays as is.

**Fix (general, per the pro_pass rule):** `HOLE_DB` is now read from `protrans/results/veto_open_lows_calib.json` (the pro p95, 45.91 dB). At that value the veto fires on 2.9% of pros. Rollback: `VETO_HOLE_DB_LEGACY=1`.

The repeated `open_lows_hole:11.8dB` value is not a bug. Those windows share the same outgoing start bar (e − X = 64 on In The Night).

**This veto did not cause the Mix 13 search failure.** No pair was fully banned (4369 of 14796 windows banned, about the same share as in Mix 12). A diagnostic search with an empty ban file still found 0 plans. The binding constraint was the crate: keys 11A/2B/4B/6B/11B were missing, and Here For You and sHow me heAVEn had 0 legal windows in either direction. The crate was fixed by dropping those two tracks and adding nine bridge tracks.

Note for later: the pro measurement works at section level (bass_by_section), not on the first 2 bars like the veto itself. A bar-level pro measurement would be stricter.
