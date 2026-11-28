# Pro mixes quarantined whole (anomaly review list, 2026-11-28)

Rule (data-driven, `protrans/pro_anomaly.py`): level alerts E1/E2/E4 per clean hour (MC-dip time removed) or most alerts in any 5 minutes, above the Tukey far-outlier fence (max of the pro p95 and Q3+3*IQR) of all 167 scanned pro mixes. Density fence 52.14 /h (median 13.9, p95 35.1); burst fence 16.0 alerts / 5 min.
**Cause not guessed.** Each mix is out of calibration and training until the listener has looked at it.

E2 alerts count only when >= 10 dB under the E2 line (< -45.0 LUFS): 46% of all pro E2 events sit within 3 dB of -35 LUFS (quiet passages rippling around the line), so an E2-heavy but shallow mix is not an anomaly (the listener 11:13: Dq1euyltNBs, a quiet melodic breakdown, was exactly that and is reinstated).

| # | mix (YouTube id) | verdict | alerts | per hour | worst 5-min burst | E1 / E2(deep) / E4 | clip + PNG |
|---|---|---|---|---|---|---|---|
| 1 | `0yIOFIW4Eow` | EXCLUDED (the listener 11:13) Netsky livestream; digital-silence dropouts (E2 down to -163 LUFS) | 60 | 52.0 | 19 | 24 / 28 / 8 | `deliver/protrans/quarantine_review_2026-11-28/0yIOFIW4Eow.mp3` (25 s from 3896 s), `0yIOFIW4Eow.png` |
| 2 | `Lm2VlTogWvY` | EXCLUDED (the listener 11:13) excluded after listening | 45 | 40.4 | 14 | 20 / 19 / 6 | `deliver/protrans/quarantine_review_2026-11-28/Lm2VlTogWvY.mp3` (25 s from 3986 s), `Lm2VlTogWvY.png` |
| 3 | `imZjEt78YXs` | EXCLUDED (the listener 11:13) excluded after listening | 40 | 36.7 | 9 | 25 / 2 / 13 | `deliver/protrans/quarantine_review_2026-11-28/imZjEt78YXs.mp3` (25 s from 2039 s), `imZjEt78YXs.png` |
| 4 | `lDm7CmhTPzE` | EXCLUDED (the listener 11:13) excluded after listening | 19 | 18.6 | 10 | 10 / 4 / 5 | `deliver/protrans/quarantine_review_2026-11-28/lDm7CmhTPzE.mp3` (25 s from 0 s), `lDm7CmhTPzE.png` |

## Reinstated (back in calibration and training)

- `Dq1euyltNBs`: quiet melodic breakdown, not a fault; tripped the detector on E2 (quiet passage rippling around -35 LUFS) (by the listener 2026-11-28 11:13 ET. Detector flagged the mix: False; alerts/h 29.8 vs fence 52.14)
- `zYANUM_lubI`: emotional radio speech-only section (Hospital Records 25-year outro, London Elektricity), MC/talk not a broken mix; exclude only that stretch and keep the rest in calibration and training (by the listener 2026-11-28 11:23 ET. Exclude only: 8582.9-8652.6s (speech_only). Detector flagged the mix: False; alerts/h 29.2 vs fence 52.14)
  - Why the MC-dip detector missed it: speech with no / very low music bed at the end of the mix: the centered +-60s median collapses with the outro (centered depth 0.0 dB, lookbehind depth 14.9 dB); floor-silent pauses (-70 dBFS) would also split a duck run; this is not MC talk over a lowered-but-present bed
  - Clips: `deliver/protrans/quarantine_review_2026-11-28/zYANUM_lubI.mp3` (25 s from 8609 s, the burst the listener heard) and `zYANUM_lubI_speech_only.mp3` (the full 8582.9-8652.6 s outro).
