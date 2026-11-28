# Talk-detector review: high-score empty-STT fades (2026-11-28)

These three windows scored high on the combined talk model (probability >= 0.5) but **inaSpeechSegmenter speech is 0** and **xAI STT returned an empty transcript**. They fail the official gated rule (combined >= 0.5 AND ISS speech >= 0.15), so they are **not excluded**. They are here for a listen, with a 25 s clip and a level PNG each. Cause is not guessed.

| # | mix (YouTube id) | window | combined | ISS speech | STT | clip + PNG |
|---|---|---|---|---|---|---|
| 1 | `bfdNNDQ1xRI` | 928-953s (25s) | 0.99 | 0.0 | empty | `deliver/protrans/talk_fade_review_2026-11-28/bfdNNDQ1xRI_928-953.mp3` (25 s from 923 s), `bfdNNDQ1xRI_928-953.png` |
| 2 | `Lm2VlTogWvY` | 2584-2604s (20s) | 0.93 | 0.0 | empty | `deliver/protrans/talk_fade_review_2026-11-28/Lm2VlTogWvY_2584-2604.mp3` (25 s from 2579 s), `Lm2VlTogWvY_2584-2604.png` |
| 3 | `gUlRmoSkr_o` | 7170-7177s (7s) | 0.73 | 0.0 | empty | `deliver/protrans/talk_fade_review_2026-11-28/gUlRmoSkr_o_7170-7177.mp3` (25 s from 7161 s), `gUlRmoSkr_o_7170-7177.png` |

The 46 windows that pass the gated rule (including the Kush Sessions “thank you for listening” bumpers and `_fNcLmH-CYQ` DJ talk) are in the exclusion set as `speech_only` dips. The 30 sung-vocal false positives (ISS ~0, STT transcribes lyrics) are not excluded.

