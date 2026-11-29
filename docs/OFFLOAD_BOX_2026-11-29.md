# Box offload 2026-11-29

Sonic reported `/workspace` at 85% (19 GB free; 101G of 125G used). Goal: get `/workspace` comfortably under 70%, ideally under 65%, by archiving cold finished mixes and unused media to Google Drive, verifying with `rclone check --checksum`, and only then deleting locally. No `rclone link` or public shares. `/workspace/private/` and git repos were not touched. No mix job was running.

## Disk before and after

Times are America/New_York (ET).

| when | `/workspace` used / avail / use% | `/` used / avail / use% |
|---|---|---|
| 03:06 ET, before | 101G / 19G / 85% | 38G / 90G / 30% |
| 03:10 ET, after deleting already-on-Drive finished mixes | 95G / 24G / 80% | (unchanged) |
| after deleting `/tmp/protrans_bench` (root only) | 95G / 24G / 80% | 12G / 116G / 10% |
| 03:12 ET, after verified Mix 11 / Mix 8 wav offload | 89G / 31G / 75% | 12G / 116G / 10% |
| 03:22 ET, after verified replica / stems / cold-source offload | 84G / 36G / 71% | 11G / 117G / 9% |

Exact after: `/workspace` used 89,674,194,944 bytes, available 37,582,462,976 bytes (35.00 GiB free).

Freed on `/workspace`: about **17 GB**. Freed on `/`: about **27 GB** (`/tmp/protrans_bench` scratch, not archived).

71% is just above the 70% target. The next optional offload is still `protrans/corpus_v2/work/mixes` (~6.6G of full pro-set audio), which would land around 65%. It was left in place because MC / harness / band-EQ scripts still point at it, matching the 2026-11-28 offload note.

## Already on Drive, verified, then deleted locally

`rclone check --checksum --one-way` (0 differences) or matching MD5, then deleted. Deliver copies of Mix 11 mp3s were kept.

| local file | bytes | Drive path |
|---|---|---|
| `visuals/dj-mix-11-visuals-1080p30.mp4` | 2,875,787,763 | `gdrive:DJ Mixes Archive/mix11/dj-mix-11-visuals-1080p30.mp4` |
| `src2/mix10_r6i_raw.wav` | 1,275,785,712 | `gdrive:DJ Mixes Archive/src2/mix10_r6i_raw.wav` |
| `src2/mix10_r6i_master.wav` | 1,275,785,716 | `gdrive:DJ Mixes Archive/src2/mix10_r6i_master.wav` |
| `src2/mix10_r6i.mp3` | 144,649,447 | `gdrive:DJ Mixes Archive/mix10/mix10_r6i.mp3` |
| `src2/mix08_r11c.mp3` | 149,670,181 | `gdrive:DJ Mixes Archive/src2/mix08_r11c.mp3` |
| `src2/mix11_d.mp3` | 146,580,418 | `gdrive:DJ Mixes Archive/mix11/mix11_d.mp3` (also kept in `deliver/11/`) |
| `src2/mix11_ml.mp3` | 153,642,884 | `gdrive:DJ Mixes Archive/mix11/dj-mix-11-ml-master.mp3` (MD5 `b5d274a3bc230e2cbb8bf18b7a87b476`; also kept in `deliver/11ml/`) |

## Uploaded, verified, then deleted locally

New finished-mix wavs (exact size match + `rclone check --checksum --one-way`, 0 differences):

| local file | bytes | Drive path | check |
|---|---|---|---|
| `src2/mix11_ml_raw.wav` | 1,355,104,888 | `gdrive:DJ Mixes Archive/mix11/` | 4 matching files with the row below |
| `src2/mix11_ml_master.wav` | 1,355,104,892 | `gdrive:DJ Mixes Archive/mix11/` | |
| `src2/mix11_d_raw.wav` | 1,292,817,432 | `gdrive:DJ Mixes Archive/mix11/` | |
| `src2/mix11_d_master.wav` | 1,292,817,436 | `gdrive:DJ Mixes Archive/mix11/` | |
| `src2/mix08_r11c_master.from_mp3.wav` | 1,320,068,196 | `gdrive:DJ Mixes Archive/src2/` | 1 matching file |

Dated offload folder `gdrive:DJ Mixes Archive/box-offload-2026-11-29/` (1,477 objects, 5.208 GiB after upload; then checked in pieces):

- `protrans/replica/{fresh_work_1123,fresh_work_1125,fresh_work_1120,fresh_work_t,fresh_work_s,nightly_1125_work,nightly_1119_work,joint_work,hc2_cache}` — 1,137 files, 3.359 GiB, 0 differences
- `protrans/cache/stems` — 160 files, 1.197 GiB, 0 differences (rebuildable Demucs stem cache; archived anyway)
- `protrans/research_1124` — 136 files, 175.7 MiB, 0 differences
- `src2/cold_sources` — 33 regular unused `.m4a`/`.flac` (491.8 MiB), 0 differences. List: `docs/offload-2026-11-29-cold-sources.txt`

Each deleted directory was replaced with an `ARCHIVED.txt` pointer.

## Deleted without Drive archive

- `/tmp/protrans_bench` — 27G of last-night eval scratch (`b1129_*`, `n29oq_*`, `n28sx_*` wav/mp3/json/png). No live process. On `/`, not `/workspace`. Not finished-mix or source audio.
- 101 leftover cold `src2` symlinks that only pointed into the archived replica trees (the real files went with those trees).

## Kept (active)

- All code, scripts, JSON metadata, models, docs, and git repos
- `/workspace/private/`
- `src2/st` (19G, 206 stretched wavs, all touched in the last 36h) and `src2/wav` (2.5G keep-set decodes)
- Keep-set and recently used source `.m4a`/`.flac`
- `protrans/corpus_v2` including `work/mixes` (~6.6G pro-set audio)
- `protrans/replica/band_eq` (2.6G, active EQ test sources), `nightly_1128_work`, `nightly_1129_work`, `fresh_src`
- `deliver/ab/band_eq_1128/`, `deliver/protrans/mix11_engines/`, `deliver/11ml/`, `deliver/11/`, other current clips and PNGs
- `mc/venv_iss` (6.9G ina-speech-segmenter venv; not media)

Before deleting replica trees, 65 active `src2` sources that were symlinks into those trees or `/tmp/ridegate_fresh_src` were replaced with real file copies (286.3M). List: `docs/offload-2026-11-29-materialized-sources.txt`.

## How to restore

```bash
# Mix 11 master wav
~/bin/rclone copy --checksum \
  "gdrive:DJ Mixes Archive/mix11/mix11_ml_master.wav" \
  /workspace/mixes/src2/

# Mix 11 visual
~/bin/rclone copy --checksum \
  "gdrive:DJ Mixes Archive/mix11/dj-mix-11-visuals-1080p30.mp4" \
  /workspace/mixes/visuals/

# A dated-offload folder
~/bin/rclone copy --checksum \
  "gdrive:DJ Mixes Archive/box-offload-2026-11-29/protrans/replica/fresh_work_1123" \
  /workspace/mixes/protrans/replica/fresh_work_1123
```
