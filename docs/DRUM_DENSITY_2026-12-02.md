# Drum density / outgoing highs (issue #61), 2026-12-02

the listener (12-02): the Mix 12 In Your Eyes -> Remedy blend (36:36-37:15) "drums seem to clash ... too much going on", not off-beat.

## Finding
- pack_v4 applies `highs.out.end_db` = +6 dB (16-bar median +5.3, clipped at the mixer boost) to every 16-bar blend (13/13 in Mix 12 and in Mix 11 v4). In the engine it lands while the outgoing fader is still at 0 dB, so the outgoing hats/crack ride +6 dB under the incoming full kit (Remedy: bars 1607-1613; the master limiter also ducks mids/bass ~1.7 dB there).
- That value is a measurement artifact: it is the knob over the last third of the audible outgoing bars, mostly after the pro pulled the fader, where deck separation leaks the incoming hats into the quiet deck. Measured only while both decks play (outgoing fader > -6, incoming > -12, from the cross), same knob frame: pro median 0.0 dB (12-20 bars, IQR 0..1.95, N=100; dd class 0.0, N=33) on the 553 adaptive curves; 0.32 on the stored corpus.
- Correction to the morning RCA: "pros overlap full kits ~3 bars" used `all`-band levels normalised to p90. That band tracks bass (median |all-bass| 1.8 dB vs |all-highs| 3.7 dB), so it measured the bass overlap. In the engine's own frame pros keep both faders within 6 dB for 10 bars (IQR 6-14) of 12-20-bar blends and both highs within 6 dB for 9 (5-13); ours (Mix 12 / Mix 11 16-bar) is 7-12. Overlap length is inside the pro range, so a pro-calibrated overlap cap would not bind; it was not built (no dead variant).

## Flag
`BAND_EQ_HIGHS_OVL=1` (off by default; rollback `BAND_EQ_HIGHS_OVL_OFF=1`). `band_eq.choose` (both engines; the joint picker's records carry `pack_version` = `<pack>+highs_ovl`, and a mismatched record raises) replaces only `highs.out.end_db` with the length-kernel pro value from `protrans/replica/band_eq/pack_v4/highs_ovl.json` (`fit_highs_ovl.py`; leave-DJ-out CV picked pooled h=2 over class-conditioned). Learned value: 0.0 dB at all lengths/classes. Forwarded by `rules_env`. Tests: `src/tests/test_band_eq_highs_ovl.py`.

## Eval (render-only on the 12-02 base windows; `protrans/research_1202/drum_density/eval_highs_ovl/`)
| arm | v1 | v2 | fade err | Scol | hard/pump/hole/clash new |
|---|---|---|---|---|---|
| dev27 default | 37.81 -> 38.59 (5 better / 3 worse, median 0) | 39.11 -> 39.46 (4/4) | - | 0.756 -> 0.752 (0/4) | 0 |
| dev27 joint | 34.84 -> 34.98 (2/3) | 36.72 -> 36.74 (2/2) | - | 0.802 -> 0.800 (0/3) | 0 |
| fresh18 default | - | - | 7.57 -> 7.57 | 0.753 -> 0.748 (2/5) | 0 |
| fresh18 joint | - | - | 9.82 -> 9.16 | 0.795 -> 0.790 (1/2) | 1 (see below) |

- Outgoing highs during the overlap on the rendered decks, 12-20-bar blends, median |distance from the pro 0 dB|: dev27 default 5.37 -> 0.67 (n=17/18), fresh18 default 5.23 -> 3.34 (n=15/14); joint n=4 only (3.09 -> 5.12).
- fresh18 joint `ukf_drum_bass_wVp_VlkWqxI__09`: not an audio fault of the flag. The joint top pick (128, 32-bar) fails pump/hole identically in both arms; base is rescued by its 8-bar alternate, which under the flag trips `beat_clash` (residual lag -155 ms). The two decks' onsets are identical in both renders (snare/hats lag -5 ms), so the clash detector flipped on a hats level change, then the verify chain kept the failing top pick. The fade-error gain comes from the same window change, so it is not credited.
- Mix 11 v4 (24 blends, clips through the real chain, `scratch/hovl_mix11/mix11_eval.json`): off-dry == shipped (24/24 params). Gate verdicts identical (8/8 same fails, mostly the tail test; 0 changes). 13 boosted 16-bar blends change audibly: hats -1.4..-5.3 dB (median -2.9), hats-vs-mids tilt up to 3.4-5.4 dB; Scol 0.689 -> 0.681 (11/13 boosted down), Scty 0.751 -> 0.757.

## Decision
Not promoted (confidence it is better and generalises ~50%, below the 70% rule): official scores flat, spectral collision slightly worse on the harness and Mix 11, and the change audibly alters the loved Mix 11 blends. Pending the listener's blind A/B on the Remedy blend (`deliver/mix12/rca_remedy/Drums A/B.mp3`, key in /workspace/private).
