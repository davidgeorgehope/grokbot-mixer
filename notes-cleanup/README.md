# Mixer box disk cleanup logs

Reusable script: `/workspace/mixes/jobs/daily-mix-disk-cleanup.sh` (dry-run by default; pass `--apply` to delete).

There was no existing `daily-mix-disk-cleanup` in the repo, so this script was added on 2026-12-06. It encodes the safe patterns: no-touch for hillclimb, hillclimb_post, the active weekly deliver dir, open files, private keys, packs/corpus, and mscan; deletes rebuildable stretched wavs outside the crate keep-set, finished-mix intermediate wavs whose final MP3 is on Drive (or kept locally), old `plan_*.pool.json` except the active mix, `deliver/9013` and `deliver/9014`, and finished Mix 11 / Mix 13 turntable segment checkpoints.

Logs for the 2026-12-06 3:14 AM ET run are `cleanup-2026-12-06_031431.log` and `.tsv`.
