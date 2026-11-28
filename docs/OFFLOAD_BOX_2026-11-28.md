# Box offload 2026-11-28

Sonic reported `/workspace` at 90% (13 GB free) with disk-full warnings. Goal: at least 40 GB free, touching only `/workspace/mixes`. Drive copies used `~/bin/rclone gdrive:` and were verified with `rclone check --checksum --one-way` (0 differences, 1585 matching files) before any local delete. Rebuildable caches were deleted outright. Running and queued jobs were left in place.

## Disk before and after

Times are America/New_York (EST).

| when | `df -h` used / avail / use% | exact available bytes |
|---|---|---|
| 08:54 ET, before | 107G / 13G / 90% | 13,196,292,096 |
| 08:54 ET, after deleting cold stretched and decode wavs | 80G / 39G / 68% | 41,585,209,344 |
| 08:56 ET, after deleting `eval/sets/demucs_cache` | 79G / 41G / 66% | 43,449,556,992 |
| 09:05 ET, after verified Drive offload and local delete | 74G / 46G / 62% | 48,401,473,536 |

Freed on the box: **35.21 GB** (decimal), about 32.8 GiB. `/workspace` now has **46 GB** free (45.1 GiB, 62% used).

## Deleted outright (rebuildable, not archived)

1. **276 cold `src2/st/*.wav` plus 41 cold `src2/wav/*.wav`** — 317 files, **28.39 GB**.
   - `src2/st/<id>.wav` is the 174 BPM stretched file the engine plays. `src2/wav/<id>.wav` is the 16-bit decode of the source. Both are rebuilt from the source `.m4a` / `.flac` by `src2/restore_audio.py`.
   - Analysis sidecars (`st/<id>.json`, `.sections.json`, `.npy`, `.npz`) were kept.
   - Sources (`.m4a` / `.flac`) were kept, including cold ones.
   - Only ids **not** in the keep set were removed. File list: `docs/offload-2026-11-28-deleted-wavs.json`.
2. **`eval/sets/demucs_cache/`** — 378 files, **1.865 GB**. Intermediate Demucs vocal/instrument stems used by `src/eval/analyze_pro_set.py`. The set JSON files in `eval/sets/` were kept. The cache is recreated on the next analysis run.

## Moved to Drive, then deleted locally after check

Destination: `gdrive:DJ Mixes Archive/box-offload-2026-11-28/` (created under the existing `DJ Mixes Archive` folder, where earlier mix masters already live). Job: `jobs/offload-1128b` (done, rc=0, 08:57–09:05 ET). First attempt `offload-1128` failed only because the folder did not exist yet.

**1,585 files, 4.973 GB**, including:

- `src2/mix11_a_raw.wav`, `src2/mix11_a_master.wav`, `src2/mix11_a.mp3`, `src2/mix10_r6i.mp3`
- `mix05v2/dj-mix-05-v2.mp3` and `mix05v2/mix05v8.mp3`
- Old `deliver/` output (mix 05–10 masters, clips, tracklists, research artifacts). `deliver/daily` was excluded and is still on the box.

File list: `docs/offload-2026-11-28-drive-files.txt`. Drive `rclone size` after the check: 1,585 objects, 4,972,575,857 bytes, matching the local list.

## Keep set (158 YouTube ids)

Recorded in `docs/offload-2026-11-28-keep-yts.json`. Stretched wavs, decode wavs, and sources for these ids stayed on the box. Rechecked after the offload: none missing.

- Mix 11 plan d (26) — needed by `render-mix11-d`
- Mix 11 plan a (24) — recent render of the previous plan, overlap with d
- Official admitted recs (54) — 9 AM daily blind test and official scoring (`load_recs` / `st_pin.official_yts`)
- Dev-27 pairs (48 unique tracks) — `sx-eval-1128` and `DATA_LIMITS` evals
- Fresh 18-pair UKF set (27 unique tracks) — same evals, plus `restore_fresh_src.sh`

The 11 hashed pro-set wavs in `he/blind/` (including the Maduk and Netsky sets used by `he-blind-run`) were not touched. `protrans/corpus_v2/work/clips` and `work/mixes` were left in place. `deliver/daily` was left in place. `src2/plan_mix11_d.json` was left in place.

## Left running / queued

Checked `jobs/*.status` and `ps` first. Not disturbed:

- `render-mix11-d` (waiting for the daily slot; still has `src2/plan_mix11_d.json` and all 26 tracks' audio and stretched wavs)
- `he-blind-run` (was live on the pro-set wavs; finished later at 09:02 ET, rc=0)
- `dl-eval-1128` (waiting, then running; fresh/dev sources kept)
- `sx-eval-1128` status still said running when this started; its process was already gone, and its inputs were kept
- Nothing under `/workspace/private`

## How to fetch something back

Restore a deleted stretched wav (source must still be in `src2/`):

```bash
cd /workspace/mixes/src2
python3 restore_audio.py <youtube_id>
```

That also rebuilds `wav/<id>.wav` if it is missing. Grids in `st/<id>.json` are not rewritten.

Copy a finished mix or old deliverable back from Drive:

```bash
~/bin/rclone copyto \
  "gdrive:DJ Mixes Archive/box-offload-2026-11-28/<rel path under mixes>" \
  /workspace/mixes/<rel path under mixes>
```

Recreate the old pro-set Demucs cache by re-running `src/eval/analyze_pro_set.py` on the set JSON in `eval/sets/`.

## Still on the box, optional later offload

These were left because they are either still useful or sit next to live jobs. They are the next place to reclaim space if the disk gets tight again:

- `protrans/corpus_v2/work/mixes` (~6.6G) — full pro-set audio; clips already exist in `work/clips` (313M) and `he/blind/`
- Cold `src2` sources not in the keep set (~2.4G of `.m4a` / `.flac`). Ids are the filenames, so they can be fetched again or moved to the same Drive folder
- Older `protrans/replica/fresh_work_*` and `nightly_1119_work` / `nightly_1125_work` eval trees (~2–3G)
- `protrans/cache/stems` (1.2G)
- `he/blind/` (7.5G) — keep while the harness job (or a rerun) needs it
