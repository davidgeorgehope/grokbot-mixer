## Problem
Eval and training scripts read inputs from dated scratch folders (`nightly_<date>_work`, `fresh_work_<date>`, `joint_work`). The 2026-11-29 3 AM box disk offload archived those folders to Drive and deleted the local copies. Jobs that depend on them then crash.

**Seen today (2026-11-29, about 7:45 AM ET):** `jobs/band_eq_v4_1129.sh` failed at import with
`FileNotFoundError: protrans/replica/nightly_1125_work/profade_fit/dev27_pairs.json`.
The dev27 pair list is a fixed eval set, but it lives in a dated, offloadable scratch folder. `joint_work/measure_dev27_*.json` (picks reused by later arms) had to be restored by hand too.

## Where
- **dev27 pair list:** `nightly_1125_work/profade_fit/dev27_pairs.json`, read by
  - `measure_bass_wait_1128.py` (and so `measure_sx_1128.py` and `band_eq/x32_arm.py`)
  - `pro_fade_fit.py`
  - `compare_dl.py`
  - `joint_len_price_fit.py`
  - `joint_len_calib_probe.py`
- **About 40 scripts** under `protrans/replica` and `jobs/` hard-code `nightly_1[0-9]{3}_work`, `fresh_work_*` or `joint_work` paths. Find them with:
  `rg -l "nightly_1[0-9]{3}_work|fresh_work_[0-9st]+|joint_work" protrans src src2 jobs`
- **Live rendering is not affected:** `joint_picker` loads models from its pack dir. `joint_picker.py export/train/cv` do default to `joint_work`, though.

## Fix
1. Move fixed eval inputs (the dev27 pair list and picks, the fresh18 list, `pro_curves_33.json`, hardcheck calibration) to a stable folder that is never offloaded, e.g. `protrans/eval_sets/`. Point every reader at it through one constant, e.g. `paths.EVAL_SETS`.
2. Make the offload script skip that folder, or refuse to delete a folder that a tracked script still references.
3. Fail loudly with the restore command (from `ARCHIVED.txt`) when a script hits an archived folder, instead of a bare `FileNotFoundError`.

## Acceptance
- The dev27 and fresh18 evals run on a box right after an offload, with no manual restore.
- `rg` finds no fixed eval input read from a dated `*_work` folder.
