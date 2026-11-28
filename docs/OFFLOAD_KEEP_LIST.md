# Offload keep-list (never move to Drive or delete from the box)

Added 2026-11-28 after the box offload moved `deliver/ab/` to Drive and `test_pref_card::test_david_pairs_resolve` failed in the Mix 11 post-render QA (`pref_model.david_pairs()` reads `deliver/ab/ab.json` and the A/B clips it lists; restored from `gdrive:DJ Mixes Archive/box-offload-2026-11-28/deliver/ab`).

Anything the test suite or the learners read at run time stays on the box:

- `deliver/ab/` (ab.json, pending.json, ab*_A/B.mp3, bm_*, escalate/, ESCALATE_*.json): preference model and `test_pref_card`.
- `ratings.jsonl`, `deliver/daily/`, `deliver/drumstretch/answer_key.json` (answer keys live in /workspace/private; this one is read by tests).
- `src2/st/<id>.json` / `.sections.json` / `.npy` analysis sidecars, source `.m4a`/`.flac`, `src2/pair_table_*.json`, `src2/nudge*.json`.
- The current mix's `src2/<name>_meta.json`, `_master.wav`, `.mp3`, `guard_<name>/`, and its plan json.
- `protrans/corpus_v2/features`, `he/results`.

Before any future offload: grep `src/tests`, `src/build_qa` and `src2/*.py` for `deliver/` and `R}/` paths, add them here, and run the full suite after. Rebuildable audio (`src2/st/*.wav`, `src2/wav/*.wav`, demucs cache) is the only thing to delete outright.
