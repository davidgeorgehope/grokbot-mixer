# Pro pick vs ours: hybrid_minds_ukf__00

SpectraSoul - Away With Me (Calibre Remix) -> EastColors - Keys. Bars are each track's own bars at mix tempo; in_next_drop_vs_blend_end < 0 means the incoming's drop lands inside the blend, 0 = right as it ends; out_time is the time in the outgoing track; mix_time is the pro's set.

| who | out_start | out_end | in_start | out_start_section | in_start_section | touches_out_slowdown | in_next_drop_vs_blend_end | out_last_drop_played | out_time | mix_time | why |
|---|---|---|---|---|---|---|---|---|---|---|---|
| pro | 86.1 | 117.1 | 13.1 | drop 1 | intro + slowdown/half-time | False | -20.1 | cut 122 bars early | 1:58 | 1:58 | what the DJ did |
| default | 128 | 144 | 32 | breakdown + slowdown/half-time | drop 1 | True | None | cut 80 bars early | 2:56 | None | blend starts inside the outgoing slowdown |
| joint | 128 | 136 | 16 | breakdown + slowdown/half-time | intro + slowdown/half-time | True | 0 | cut 80 bars early | 2:56 | None | blend starts inside the outgoing slowdown |
