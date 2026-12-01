# Midnight Mixer Technique Research — 2026-11-30 (ET)

**Outcome: do not promote. Neutral / wash. `BAND_EQ_NEVER_RIDE=1` stays off by default.** Live `BAND_EQ` pack_v4 + incoming-bass timing stays the default in both engines. `protrans/rules.json` and engine defaults are unchanged. Rollback if this is ever turned on: unset `BAND_EQ_NEVER_RIDE`.

Official `v1`, official `v2`, and bass-stem similarity are **higher-is-better**. Fresh18 is reported as fade-shape error (lower is better); that set has no official `v1`/`v2` clips. This wrap-up was written from the finished `eval-never-ride-1130` outputs (`done rc=0` at 4:05 AM ET). The eval was **not** rerun.

## 1. What was tested

When the live incoming-bass detector classes a blend `never` (incoming source lows never reach the track's own body in the window, or 8 bars after), pack_v4 still cuts outgoing lows on the fader-cross + `swap_vs_fader` anchor. The hypothesis: on those blends, pros keep the outgoing lows up and let them leave with the outgoing channel fader.

Calibration (`protrans/research_1130/measure_never_pro.py`, `never_pro_1130.json`): 185 st-backed `corpus_v2` pro blends already in `band_eq_pro.json` (MC/quarantine excluded there), classed by the same `source_bass_entry` detector, mapped through the corpus `locate_b` anchor (alignment about ±1 bar at 174 BPM).

| class | n | median (out bass gone − out fader gone) | IQR | bootstrap 95% CI of the median |
|---|---:|---:|---:|---|
| `never` | 55 (50 with both gone bars) | **+1.0 bar** | −0.75 .. +1.75 | [0.0, 1.0] |
| `first` | 123 (108) | −1.0 bar | −5.0 .. 0.0 | [−1.5, 0.0] |
| `already` | 7 | +1.0 bar | −2.5 .. +6.0 | [−3.0, 11.0] |

The flag (`src2/band_eq.py`, `NEVER_RIDE_DELTA = 1.0`) only fires on `kind=never`. It retimes the outgoing lows so the cut finishes 1 bar after the outgoing fader reaches the gone line, and never moves the cut earlier than the learned pack_v4 cut. If that target is already at or before the learned cut, the row is logged `cut_anchor=never_ride_noop` and the audio is unchanged. A fader that never reaches the gone line inside the window is an error (no silent fallback). Hooked through `apply_engine`; joint still supplies `BAND_EQ_PICK` params, then `BAND_EQ_PICK` is cleared at render so each arm builds its own curves. Windows were picked once per engine on the live default and reused. Temp wav/mp3 deleted after scoring.

Job via `jobs/runjob.sh`: `eval-never-ride-1130` (`jobs/eval_never_ride_1130.sh` → `protrans/research_1130/eval_never_ride.py`, `done rc=0` at 4:05 AM ET). Started 12:02 AM ET. Flag stayed off by default; nothing was written to `rules.json`.

## 2. Cohort results (dev27 n=27 / fresh18 n=18, both engines, 0 errors)

Same windows per engine. "Hole" in the compare JSON is official `bass_hole` **or** the 90 Hz lows-hole research flag. Those are split out below. Official `v1`/`v2` / bass-stem are higher-is-better.

| set | engine | metric | default (pack_v4+in-bass) | `BAND_EQ_NEVER_RIDE=1` | flags (hard / clash / official hole / pump / lows-hole) |
|---|---|---|---:|---:|---|
| dev27 | default | `v1` / `v2` / bass-stem | **37.81 / 39.11 / 52.40** | 38.75 / 39.37 / 52.84 | **3 / 1 / 0 / 2 / 5** on both arms (0 fixed, 0 new) |
| dev27 | ML (`joint_pack_v24lb`) | `v1` / `v2` / bass-stem | **34.84 / 36.72 / 39.18** | 34.81 / 36.70 / 39.23 | **0 / 0 / 0 / 0 / 2** on both arms |
| fresh18 | default | fade error | **7.57** | 7.57 (0 better / 0 worse) | **0 / 0 / 0 / 0 / 0** on both arms |
| fresh18 | ML | fade error | **9.82** | 9.82 (0 better / 0 worse) | **0 / 0 / 0 / 0 / 0** on both arms |

Default-engine official hard fails (unchanged): `alpha_rhythm_TnnrrqVRZIM__14` clash, `alpha_rhythm_u3OiUhgnfkE__00` pump 8.3 dB, `__04` pump 4.5 dB. Lows-hole flags (unchanged): `liquiddnbftw_m6m836_Ic7M__10` / `__14`, `sirenity_ofcHup56lME__12` / `__14`, `u3OiUhgnfkE__04`. ML lows-hole flags (unchanged): `u3OiUhgnfkE__04` / `__07`. Length mix was unchanged (default 100% 16-bar; ML 16× 8-bar / 4× 16-bar / 7× 32-bar on dev27, 16× 8-bar / 2× 32-bar on fresh18).

### How often the flag actually moved the cut

| set | engine | classed `never` | applied (`never_ride`) | no-op (`never_ride_noop`) | pairs whose scores moved |
|---|---|---:|---:|---:|---:|
| dev27 | default | 10 | 4 | 6 | **3** |
| dev27 | ML | 10 | 2 | 8 | **2** |
| fresh18 | default | 9 | 5 | 4 | **0** |
| fresh18 | ML | 14 | 1 | 13 | **0** |

On fresh18 the cut did move on several `ukf_drum_bass_wVp_VlkWqxI` rows (default: `__07/12/16/19/22/27`; ML: only `__06`), but fade-shape error stayed identical on all 18 pairs in both engines.

### Official `v1` / `v2` movers (higher = better)

The default-engine mean lift is almost one pair, the same kind of one-pair artifact called out on 11-29, not a general win:

- `sirenity_ofcHup56lME__52` (default, `never` / applied): official `v1` 29.09 → 52.29 (**+23.20**), `v2` 34.18 → 39.17 (+4.99), bass-stem 33.87 → 44.34 (+10.47). That one pair is +0.86 of the +0.94 `v1` mean. Drop it and default `v1` is 38.14 → 38.22, `v2` 39.29 → 39.37, bass-stem 53.11 → 53.17 (n=26).
- `alpha_rhythm_u3OiUhgnfkE__11` (default, applied): `v1` 32.18 → 34.21 (**+2.03**), `v2` +1.96, bass-stem +1.15. Lows-hole 16.53 → 16.62, still unflagged.
- `alpha_rhythm_TnnrrqVRZIM__14` (default, applied): `v1` +0.09, `v2` +0.08. Official clash fail unchanged.
- `sirenity_ofcHup56lME__56` (ML, applied): official `v1` 34.47 → 33.70 (**−0.77**), same on `v2`; bass-stem 20.49 → 21.91 (+1.42). This is the only meaningful ML score move (the other, `u3OiUhgnfkE__14`, is +0.01).

Compare-JSON "better/worse" counts (0.25-point threshold): default `v1`/`v2` 2 better / 0 worse, bass-stem 3 / 0; ML `v1`/`v2` 0 / 1, bass-stem 1 / 0.

Several remaining default lows-holes were classed `never` but **no-oped** (`liquiddnbftw__10`, `sirenity__12`). Others were not `never` at all (`liquiddnbftw__14`, `sirenity__14`, `u3Oi__04`). Holding the outgoing cut later cannot invent incoming bass that never arrives in the window.

## 3. Recommendation

**Do not promote. Leave `BAND_EQ_NEVER_RIDE` off by default, do not write `rules.json`.**

- the listener's ship-it rule (meaningfully better on dev and fresh, fewer hard fails, no new audible faults, in both engines) is not met.
- Fresh18 is bit-for-bit flat on the reported metrics in both engines.
- The default-engine `v1` bump does not survive dropping `sirenity__52`. No official or research flags were fixed or added.
- On the ML engine, official `v1`/`v2` ticked down (one real loss on `sirenity__56`).
- The idea is pointed at a real pro pattern (median +1 bar on 50 `never` pro blends), but on this stack the learned pack_v4 cut is already at or past that target on most `never` rows, and the leftover holes/pumps are mostly a placement problem, not a one-bar cut delay.

## 4. What's next

1. **n1130 hill-climb (this morning):** length-routed `BAND_EQ` — use the kept 16-bar v3 template pack on 16-bar blends (12–23 bars), keep live pack_v4 + in-bass otherwise. Documented leftover: 16-bar v3 (`sx_b1`) still beat 16-bar v4+in-bass on hard fails (4 vs 6) and official `v2` (40.57 vs 39.94), and the default engine is 100% 16-bar on both cohorts. Eval is behind an eval-only `BAND_EQ_LEN_PACK=1` (off by default); live pack_v4 is not overwritten.
2. Dig into the `pack_v5_adaptive` (`BAND_EQ_ADAPTIVE=1`) pump/hole flags from `eval-beq-v5a-1129` (mainly `liquiddnbftw_m6m836_Ic7M` 03/04/16/23 and `ukf_drum_bass_wVp_VlkWqxI` 14/16/23) before any refit. That pack added hard fails and is not a promotion candidate as fitted.
3. Remaining default-engine lows-holes and pumps (`liquid__10/14`, `sirenity__12/14`, `u3Oi__00/04`) need a different cue/window or a later incoming-bass arrival, not another outgoing-cut delay. The ML picker already has fewer of these (2 lows-holes, 0 pumps).

**Data:**
- `protrans/research_1130/eval_never_ride/compare_never_ride_1130.json` and `measure_{dev27,fresh18}_{d,j}_{base,nride}.json`
- `protrans/research_1130/never_pro_1130.json`
- Job log: `jobs/eval-never-ride-1130.log`
