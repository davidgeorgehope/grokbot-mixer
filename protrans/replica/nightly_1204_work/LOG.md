# n1204 nightly protrans hill-climb — work log (times ET)

- 1:12 start. Pre-flight: no mixer/training job running on the box (ps). Midnight research jobs resid_sync_1204* finished by 00:10. No code change since n1203 (src2/, replica/*.py, joint_pack_v24lb all older than n1203 LOG) -> dev27 / fresh18 / fresh-new renders from 12-02/12-03 still describe both engines; not re-rendered.
- Fresh ledger: corpus_v2 last grew 2026-11-28 (queue 274 mixes, all done/no_goldilocks); every accepted mix after row 1306 is already spent. No eligible fresh mix exists tonight without new ingestion.

- 1:16 job render-n1204 (W=2): eval_gate dev27 default + joint, then hcinject incl. RESID_SYNC 3-state verdict (eval-only, #63), audio cleanup gn1204*.
- 1:17 lenhead_probe.py (box, seconds): pro length bucket predictability. struct-only ~ majority; within-mix earlier pro lengths (teacher-forced) predict; same-DJ other-mix style does NOT.
- 1:18-1:23 job jlenhead-cv-n1204 (3 workers x 1 thread): joint/ridegate + length head arms. j_style (joint + within-mix style head) better length on all sets, place tie/better.
- 1:3x pro within-mix length consistency: modal share 0.654 vs 0.557 iid null (117 mixes >=4 transitions); lag-1 same bucket 0.504 vs 0.374.
- 01:30 job render-ns1204 (W per RAM): arm 3 joint + style length head via existing JOINT_LEN_QUOTA/JOINT_LEN_MAP hook on dev27 (OOF head buckets), prefix gns1204 (no overlap with gn1204* cleanup).

- 2:02 routine cut off before wrap files. Jobs already finished (see jobs/*n1204*.status).
- 2:15 wrap written from those outputs, no relaunch: docs/NIGHTLY_2026-12-04.md and protrans/results/hill_climb_n1204.json. Nothing promoted.
