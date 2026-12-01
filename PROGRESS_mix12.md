# Mix 12 progress

Goal: a brand-new full mix on the current live default engine, so the listener can hear the live stack (BAND_EQ v4 + incoming-bass timing, simple_crossfader, FADE=tail) on a fresh crate. He is loving Mix 11 BAND_EQ v4; this is not a Mix 11 ML re-render.

## Crate (2026-12-01)

- 39 official liquid tracks already prepped on the box, none from Mix 11's 25-track order.
- Excluded: Netsky – Memory Lane (`cb2sbJ-ii-I`, Mix 11 N1/breakdown) and Logistics – Hayling (`3cOEsXf-ic0`, excluded from the Mix 11 search).
- Loved anchors: Jome – Cinnamon (Hybrid Minds Remix) [1A], Logistics – Together [1A], goddard. – Lilies [1A], Hybrid Minds – Bad To Me [5A]. Also in the pool: Supernova, Solitude, Kismet, Golden Hour, Always Be, Deeper, Strings Of Life, City Life, Just Hold On (Pola & Bryson remix, 174 BPM — not the 124 BPM original).
- Hybrid Minds – Blame You, Grace Barton – Multicolour, and Hybrid Minds – Come Down are still in cold storage (sources offloaded 2026-11-29; Drive path `DJ Mixes Archive/src2/cold_sources` was not listable this morning). Not invented, not fetched yet.
- Cinnamon key measured 2026-12-01 on `st/9oBXWTlTPMw.wav`: edma/bgate/krumhansl all 1A (Ab minor, 0.88–0.92); temperley 12B (weaker). Curated key 1A added to `src/tests/keys_extra.json`. BPM 170.0, stretched to 174 (same class as other ~170 official DnB versions already in the library).
- Restored `st/*.wav` from existing sources for Logistics – Signs, Logistics – Toy Town, Fred V & Grafix – Ignite. Did not touch `src2_pin_n1121`.

## Plan / render slot

- Hill-climb `jobs/hill-climb-n1201` still owned the eval/render slot when planning started (status `running` since 07:30 ET).
- Planning is allowed: `mix12/search12.sh` builds `src2/pair_table_12.json` and `src2/plan_mix12.json` with live full-mix env (`FADE=tail`, `STRUCT=1`, `BASS_SWAP_BARS=3`). No research flags, no joint picker, no second render/eval.
- Render waits until the hill-climb status is `done` or `failed` and no other mix job is running, then `jobs/runjob.sh` + `mix12/render12.sh`.
- Delivery when QA is clean: 320k MP3 only to iCloud Drive `DJ Mixes` via `src/sync_icloud.sh`. No extra bitrate copy. Turntable/YouTube after he has heard the audio.

## Live flags (do not invent)

- Engine: `simple_crossfader` (`mix_simple.py`)
- `FADE=tail` (explicit; full mixes stay tail)
- `STRUCT=1` `LOOP32=0` `ECHO_MAX=2` `SWAP_PHRASE=1` `HIGH_SWAP=1` `BASS_SWAP_BARS=3` `HIGH_OFS=8` `LINGERW=0.15`
- BAND_EQ on by default: pack_v4 + incoming-bass-timed cut. Not set in env. Rollback would be `BAND_EQ_OFF=1`.
- `DECK_SEP=adaptive` is the code default. Not set in env.
- Off (unset): `BAND_EQ_LEN_PACK`, `BAND_EQ_NEVER_RIDE`, `BAND_EQ_LATE_HANDOFF`, `BAND_EQ_ADAPTIVE`, `DATA_LIMITS`, `SECTION_EXIT`, `JOINT_LEN_QUOTA`, `JOINT_PICKER`.

## 2026-12-01 09:03 ET — first search failed (do not loosen thresholds)

`search-mix12` finished `failed rc=1` at 09:03 ET: complete=0, infeasible, binding=length/coverage/lull pruned everything. no_way_in/out: Golden Hour (`KdtDm5cBsFo`), Better Now (`gbD9mt0T10g`) — every window vs their only crate neighbours failed the hard vocal / R / both filter. tracks_without_bob16_entry also Listen, Lilies, Bad To Me. keys_missing 11A, 8B, 9B, 11B. No official 11A track on the box has `st/*.wav` (Hopeless is still cold).

Crate fix (keep loved anchors; keep Golden Hour / Better Now / Listen because they *do* connect once bridges are in, verified on `pair_table_10r6`):
- Added Etherwood – Sinking Sand [9A] (Golden Hour / Listen: 35 and 19 legal windows)
- Added Fred V & Grafix – Forest Fires [11B] (Better Now: 21/29 legal)
- Added Etherwood – Weightless [8B]
- Added Meteorites (Danny Byrd Remix) [9B] (Better Now / Listen connector)
- Added Hybrid Minds – Pretend [10B] (Golden Hour connector)
These are official prepped tracks, not a Mix 11 order repeat. PREV_PLANS still penalises reuse.

Late-in_bass / opening-lows vetoes (Mix 11 Daydreaming→Haven, the listener 2026-12-01): `mix12/veto_windows.py` bans windows where the official in_bass detector is `first` in the last 2 bars of the fade, and windows whose outgoing lows are already ≥7 dB under body at the blend start while incoming bass is not already present. Confirmed it flags the known Haven window (`['n',128,None,32,16]`, first@14, src 46). BAND_EQ stays on. Merged with `seesaw_ban_10.json` into `mix12/window_ban.json` as SEESAW_BANFILE. No beat-threshold loosening.

Rerun: `jobs/runjob.sh search-mix12b bash mix12/search12.sh`. Render still waits on hill-climb-n1201.

## 2026-12-01 09:42 ET — search-mix12b seesaw was a false flag; plan written

Flagged blend (both dry-runs, and every one of the 10942 pool plans): Hybrid Minds – Solitude (`n1dOiesZS1g`) → Soul Central x Clipz – Strings Of Life Junglist Mix (`AC3eEHeLd8A`), window `['n', 224, None, 0, 16]`.

Audio verdict (short render + per-bar RMS of the wav, `mix12/seesaw_check/`): **false flag**. Faders are monotonic (incoming never decreases, outgoing never increases). The new track does not fade in, drop out, and come back. TRADE counted a 1-bar intro accent at rel 12 (harness 3.2 dB over outgoing; actual wav RMS 2.9 dB, under TRADE_DB) then the quiet bar and the real handoff at 14 as 3 flips. Only the dry-verify auto-append at 09:30 had added this window to `window_ban.json`; it was removed at 09:38 (back to 341 pairs / 3835 windows). Thresholds TRADE_N=2 and TRADE_DB=3.0 were not loosened. `seesaw.flips` now drops a 1-bar poke+immediate-revert pair. Remedy>Ignite still fails TRADE (holds of 4+ bars, flips at 12/16/21). Gold Lilies>Just Hold On still passes. Tests: `test_detector_regression` + `test_one_bar_accent_is_not_a_lead_trade`.

Why only 2 of 10942 were dry-ran: every pool plan uses that exact window; after the auto-ban the verify loop had an empty batch and broke. After the un-ban + harness fix, pool[0] was dry-verified again (NPAR=1, `--dry`, live defaults, BAND_EQ v4 on): **all_ok**. Wrote `src2/plan_mix12.json` (21 tracks, 60.11 min, Lilies + Together; Cinnamon and Bad To Me are in none of the 10942). Crate unchanged. No full render started (daily_round was still on the box; recheck RAM before `jobs/runjob.sh` render-mix12).
