# Pro mixes quarantined whole (anomaly review list, 2026-11-28)

Rule (data-driven, `protrans/pro_anomaly.py`): level alerts E1/E2/E4 per clean hour (MC-dip time removed) or most alerts in any 5 minutes, above the Tukey far-outlier fence (max of the pro p95 and Q3+3*IQR) of all 167 scanned pro mixes. Density fence 60.47 /h (median 15.88, p95 45.8); burst fence 24.0 alerts / 5 min.
**Cause not guessed.** Each mix is out of calibration and training until the listener has looked at it.

| # | mix (YouTube id) | alerts | per hour | worst 5-min burst | E1 / E2 / E4 | clip + PNG |
|---|---|---|---|---|---|---|
| 1 | `Dq1euyltNBs` | 210 | 115.9 | 32 | 22 / 174 / 14 | `deliver/protrans/quarantine_review_2026-11-28/01_Dq1euyltNBs.mp3` (25 s from 4909 s), `01_Dq1euyltNBs.png` |
| 2 | `0yIOFIW4Eow` | 104 | 90.1 | 35 | 24 / 72 / 8 | `deliver/protrans/quarantine_review_2026-11-28/02_0yIOFIW4Eow.mp3` (25 s from 3896 s), `02_0yIOFIW4Eow.png` |
| 3 | `imZjEt78YXs` | 93 | 85.3 | 23 | 25 / 55 / 13 | `deliver/protrans/quarantine_review_2026-11-28/03_imZjEt78YXs.mp3` (25 s from 2039 s), `03_imZjEt78YXs.png` |
| 4 | `lDm7CmhTPzE` | 74 | 72.3 | 46 | 10 / 59 / 5 | `deliver/protrans/quarantine_review_2026-11-28/04_lDm7CmhTPzE.mp3` (25 s from 0 s), `04_lDm7CmhTPzE.png` |
| 5 | `Lm2VlTogWvY` | 68 | 61.1 | 18 | 20 / 42 / 6 | `deliver/protrans/quarantine_review_2026-11-28/05_Lm2VlTogWvY.mp3` (25 s from 3986 s), `05_Lm2VlTogWvY.png` |
