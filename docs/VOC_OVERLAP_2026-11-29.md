# Vocal-overlap learning (issue #17), 2026-11-29

Off by default (`VOC_LEARNED=1` to try; `VOCPEN_LEARNED_OFF=1` rolls back). Not promoted: official eval still needs `bar.voc` on the dev27/fresh18 source tracks (a fill job writes it).

## What pros actually do (49 admitted blends with Demucs stems; 1 MC-dip excluded)

Raw V1 ("both decks singing in the same bar") is the wrong thing to ban. 51% of these pro blends have at least one such bar (p50 = 1, p95 ≈ 14). When they do overlap, they usually take turns: among overlap blends, the share of vocal bars that are only one deck is p50 = 0.80. Call-and-response is almost as common as no overlap at all (14 vs 18). In 6 more blends both sources are singing but the pro has one deck's mid/high gain down, so the mix does not clash.

The part that is actually rare — and what this term prices — is *simultaneous lead vocals*: both stems within 6 dB of that track's own loud-vocal level, both faders up. 27/49 blends have none; 11 have 1–2 bars (typical call-and-response leakage); 6 have 3–7; 5 have 8 or more. A flat per-bar `VOCPEN`/`VPEN` (or the default-engine `SOFT=0` ban on *any* both-singing bar) treats call-and-response the same as two leads sitting on top of each other. That is not what the pros do.

The V1 threshold itself (within 12 dB of p95) already drops quiet backing/ad-libs, so a "lead vs backing" split inside V1 bars was not useful here.

Sample limit: corpus_v2 has 1,339 aligned blends, but only 66 currently have both source wavs on the box; 50 already had Demucs blend-crop stems. The 1,339 measurement is still outstanding (needs a durable `bar.voc` cache).

## What shipped in code (flag off)

- `src2/voc_overlap.py` plus `protrans/replica/vocoverlap/voc_overlap_pro.json`. Price = `UNIT=8 * -ln(p(both_lead bin) / max p)`. No free weight, no hand threshold move.
- Default engine: `mix_simple` replaces `VPEN*V` when the flag is on; `plan_search` replaces `VOCPEN` and the zero-bar search ban (the hard veto is `checks.V1_MAX_BARS`, the pro p95). `blend_loop` and `repair` use the same veto helper. Missing voc data turns the term off (the existing VOCOFF case) — it does not fall back to the old hand weight.
- Joint picker: `prior_nats` adds the same nats. `joint_parity.json` `voc_overlap` is `read`. `recreate.apply_rules` forwards `VOC_LEARNED` / `VOCPEN_LEARNED_OFF`.

The hard V1 check is unchanged (13.75 bars).
