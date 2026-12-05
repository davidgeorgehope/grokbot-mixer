# Mid-vocal drops/exits audit (issue #64, 2026-12-03/04)

the listener (Mix 12): "drops in the middle of a vocal". Scripts:
- `audit.py`: bar-level events per Mix 12 blend (incoming drops, outgoing exit, swap) using st/<id>.json `bar.voc` (V1 rule).
- `pro_rate.py`: same bar-level events on 50 pro blends (cached stems in /workspace/scratch/v1pro).
- `phrase_map.py`: sub-bar (1/8 bar) Demucs htdemucs vocal-stem envelope per blend crop -> `maps/` (142 crops: 50 pro blends a/b + 21 Mix 12 blends a/b).
- `measure.py`: vocal lines (within 12 dB of crop p95, gaps <= 1/4 bar bridged) at incoming drops and outgoing exits; pros vs Mix 12 -> `measure.json`.

## Result (2026-12-04): no separation, no engine change
Pro drops n=32, exits n=32 (bootstrap 95% CI):
- outgoing lead line audible across the incoming drop (>= 1/2 bar each side): pros 19% (6-31%); Mix 12 2/8.
- incoming track's own line across its drop: pros 41% (25-56%).
- any audible line across the drop: pros 56% (41-72%); Mix 12 4/8.
- outgoing line across the exit: pros 22% (9-38%); Mix 12 8/21 (38%, 19-57%).
Confirmed moments: 10:40 = no line spans the drop on either deck (incoming line ends 1/2 bar before, next starts 1/8 bar after: the track's own phrasing);
23:32 = outgoing line, 0.75 bar in / 9.25 left; 36:46 = outgoing line, 4.0 in / 4.9 left; 52:35 = incoming's own line (3.25 in), no outgoing line.
Pro outgoing-line drops include depth 4.7 / 8.7 left, 2.9 / 4.0, 2.8 / 0.7, mostly at blend entry, so 23:32 and 36:46 are inside the pro range and 10:40 is not flagged by any feature.
Exit-line rate: Mix 12 is above pros (38% vs 22%) but the CIs overlap, and the exit features were not what the listener flagged.
