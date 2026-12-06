#!/usr/bin/env python3
"""Safe /workspace disk cleanup for the mixer box.

Default is dry-run. Pass --apply to delete.

Hard no-touch: hillclimb/, hillclimb_post/, the active weekly deliver dir
(and any path a live process has open), /workspace/private/, git metadata,
trained packs / corpus / grader fixtures, today's daily A/B + log.jsonl,
and /workspace/mscan.

Safe targets (skipped if they fall under a no-touch path or are open):
  - turntable segment checkpoints for finished Mix 11 / Mix 13
  - intermediate raw/master WAVs (and superseded MP3s) of shipped mixes
    whose final MP3 is on Drive or kept locally
  - old plan_*.pool.json except the active mix (plan_m14*)
  - deliver/9013 and deliver/9014 sim/dry-run trees
  - stretched src2/st/*.wav whose id is not in any crate keep-set
    (analysis json/npy/npz are kept; wav/ raw decodes are kept)
  - leftover src2/blend_gate_clips scratch
  - exact-duplicate deliver/11/mix11_d_pre_bandeq.mp3
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import stat
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

MIXES = Path("/workspace/mixes")
WORKSPACE = Path("/workspace")
TT_CKPT = Path("/workspace/tt_viz_ckpt")
PRIVATE = Path("/workspace/private")
MSCAN = Path("/workspace/mscan")
LOG_DIR_DEFAULT = MIXES / "notes-cleanup"

NO_TOUCH_PREFIXES = [
    MIXES / "hillclimb",
    MIXES / "hillclimb_post",
    PRIVATE,
    MSCAN,
]

# Youtube-like tokens used as crate ids.
ID_RE = re.compile(r"[A-Za-z0-9_-]{8,15}")

# Active weekly mix number: never delete deliver/<n>/ or plan_m<n>* / pair_table_m<n>*
ACTIVE_MIX = 14


def now_et() -> str:
    # Box clock is already America/New_York.
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S ET")


def df_workspace() -> dict:
    out = subprocess.check_output(["df", "-B1", "--output=size,used,avail,pcent", str(WORKSPACE)], text=True)
    lines = [l for l in out.splitlines() if l.strip()]
    size, used, avail, pcent = lines[-1].split()
    return {"size": int(size), "used": int(used), "avail": int(avail), "pcent": pcent}


def du_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    out = subprocess.check_output(["du", "-sb", str(path)], text=True)
    return int(out.split()[0])


def gb(n: int) -> str:
    return f"{n / (1024 ** 3):.2f}G"


def collect_open_paths() -> set[Path]:
    opened: set[Path] = set()
    proc = Path("/proc")
    for pdir in proc.glob("[0-9]*"):
        fd = pdir / "fd"
        try:
            entries = list(fd.iterdir())
        except (PermissionError, FileNotFoundError):
            continue
        for ent in entries:
            try:
                target = Path(os.path.realpath(ent))
            except (OSError, ValueError):
                continue
            opened.add(target)
    return opened


def load_keep_ids() -> set[str]:
    keep: set[str] = set()
    for crate in MIXES.rglob("crate*.txt"):
        s = str(crate)
        if "hillclimb" in s or "/.git/" in s:
            continue
        try:
            text = crate.read_text(errors="replace")
        except OSError:
            continue
        for tok in re.split(r"\s+", text):
            if ID_RE.fullmatch(tok):
                keep.add(tok)
    # also crate_ok etc already covered by glob crate*.txt
    return keep


def is_no_touch(path: Path, open_paths: set[Path], active_deliver: Path) -> str | None:
    try:
        real = path.resolve()
    except OSError:
        real = path
    parts = real.parts
    if ".git" in parts:
        return "git metadata"
    prefixes = list(NO_TOUCH_PREFIXES) + [active_deliver]
    for pref in prefixes:
        try:
            pref_r = pref.resolve()
        except OSError:
            pref_r = pref
        if real == pref_r or pref_r in real.parents or real in open_paths:
            if real in open_paths or any(real == o or o in real.parents or real in o.parents for o in open_paths if str(o).startswith(str(real))):
                pass
            if real == pref_r or pref_r in real.parents:
                return f"no-touch {pref}"
    # any open file under this path, or the path itself open
    for o in open_paths:
        if o == real or real in o.parents or (path.is_dir() and (o == real or real in o.parents or o.is_relative_to(real) if hasattr(o, "is_relative_to") else str(o).startswith(str(real) + os.sep))):
            try:
                if o == real or real in o.parents:
                    return "open file"
                if real.is_dir() and str(o).startswith(str(real) + os.sep):
                    return f"open file under dir ({o})"
            except OSError:
                continue
    return None


def file_open(path: Path, open_paths: set[Path]) -> bool:
    try:
        real = path.resolve()
    except OSError:
        real = path
    if real in open_paths:
        return True
    if path.is_dir():
        prefix = str(real) + os.sep
        return any(str(o).startswith(prefix) or o == real for o in open_paths)
    return False


def iter_candidates(keep_ids: set[str], active_mix: int) -> list[tuple[str, Path]]:
    """Return (reason, path) candidates. Files or directory trees."""
    out: list[tuple[str, Path]] = []

    # Turntable checkpoints for finished mixes whose finals exist (Drive / YouTube).
    for mix in ("mix11", "mix13"):
        p = TT_CKPT / mix
        if p.exists():
            out.append((f"tt_viz_ckpt {mix} (final video delivered)", p))

    src2 = MIXES / "src2"
    # Intermediate wavs / superseded mp3s of finished mixes.
    finished = [
        (src2 / "mix11_d_raw.wav", "mix11_d remaster intermediate; final mp3 on Drive as mix11_bandeq_v4ib.mp3"),
        (src2 / "mix11_d_master.wav", "mix11_d remaster intermediate; final mp3 on Drive as mix11_bandeq_v4ib.mp3"),
        (src2 / "mix11_d.mp3", "duplicate of Drive mix11_bandeq_v4ib.mp3 (deliver/11/mix11_d.mp3 kept)"),
        (src2 / "mix12_raw.wav", "mix12 intermediate raw; local mix12.mp3 + mix12_master.wav kept (full mp3 not on DJ Listen)"),
        (src2 / "mix12_gain9.mp3", "superseded mix12 render"),
        (src2 / "mix12_pre_remaster12f.mp3", "superseded mix12 pre-remaster"),
        (src2 / "mix13_master.wav", "mix13 intermediate master; mix13.mp3 kept locally, 128k on Drive DJ Listen"),
    ]
    for p, reason in finished:
        if p.exists():
            out.append((reason, p))

    pre = MIXES / "deliver" / "11" / "mix11_d_pre_bandeq.mp3"
    if pre.exists():
        out.append(("exact duplicate of deliver/11/mix11_d.mp3", pre))

    # Old planner pools, not the active mix.
    for p in src2.glob("plan_*.pool.json"):
        if p.name.startswith(f"plan_m{active_mix}") or p.name.startswith(f"plan_mix{active_mix}"):
            continue
        if p.exists():
            out.append((f"old planner pool for a finished mix ({p.name})", p))

    # Explicitly allowed sim/dry-run dirs.
    for name in ("9013", "9014"):
        p = MIXES / "deliver" / name
        if p.exists():
            out.append((f"sim/dry-run deliver/{name}", p))

    # Stretched wav caches not in any crate keep-set. Keep sidecars.
    st = src2 / "st"
    if st.is_dir():
        for wav in sorted(st.glob("*.wav")):
            vid = wav.name[:-4]
            if vid in keep_ids:
                continue
            out.append((f"rebuildable stretched wav not in crate keep-set ({vid})", wav))

    clips = src2 / "blend_gate_clips"
    if clips.exists():
        out.append(("stale blend_gate_clips scratch", clips))

    return out


def path_size(path: Path) -> int:
    try:
        if path.is_dir() and not path.is_symlink():
            return du_bytes(path)
        return path.stat().st_size
    except OSError:
        return 0


def remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
        return
    if path.is_dir():
        shutil.rmtree(path)
        return
    path.unlink()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="actually delete (default is dry-run)")
    ap.add_argument("--log-dir", default=str(LOG_DIR_DEFAULT))
    ap.add_argument("--active-mix", type=int, default=ACTIVE_MIX)
    args = ap.parse_args()

    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    log_path = log_dir / f"cleanup-{stamp}.log"
    tsv_path = log_dir / f"cleanup-{stamp}.tsv"

    before = df_workspace()
    folder_before = {
        "/workspace": du_bytes(WORKSPACE),
        "/workspace/mixes": du_bytes(MIXES),
        "/workspace/mixes/src2": du_bytes(MIXES / "src2"),
        "/workspace/mixes/src2/st": du_bytes(MIXES / "src2" / "st"),
        "/workspace/mixes/deliver": du_bytes(MIXES / "deliver"),
        "/workspace/tt_viz_ckpt": du_bytes(TT_CKPT),
    }

    open_paths = collect_open_paths()
    keep_ids = load_keep_ids()
    active_deliver = MIXES / "deliver" / str(args.active_mix)

    candidates = iter_candidates(keep_ids, args.active_mix)
    planned: list[tuple[str, Path, int]] = []
    skipped: list[tuple[str, Path, str]] = []
    for reason, path in candidates:
        why = is_no_touch(path, open_paths, active_deliver)
        if why:
            skipped.append((reason, path, why))
            continue
        if file_open(path, open_paths):
            skipped.append((reason, path, "open file"))
            continue
        planned.append((reason, path, path_size(path)))

    lines: list[str] = []
    def log(msg: str) -> None:
        lines.append(msg)
        print(msg, flush=True)

    log(f"daily-mix-disk-cleanup  {now_et()}")
    log(f"mode: {'APPLY' if args.apply else 'DRY-RUN'}")
    log(f"before df /workspace: used={gb(before['used'])} avail={gb(before['avail'])} {before['pcent']}")
    for k, v in folder_before.items():
        log(f"  du {k}: {gb(v)}")
    log(f"crate keep-set ids: {len(keep_ids)}")
    log(f"open paths considered: {len(open_paths)}")
    log(f"planned deletions: {len(planned)}  {gb(sum(s for *_, s in planned))}")
    log(f"skipped: {len(skipped)}")
    for reason, path, why in skipped:
        log(f"  SKIP {path}  ({why})  {reason}")

    by_folder: dict[str, int] = defaultdict(int)
    deleted = []
    errors = []
    for reason, path, size in planned:
        # Re-check open right before each delete.
        if args.apply:
            open_paths = collect_open_paths()
            if file_open(path, open_paths) or is_no_touch(path, open_paths, active_deliver):
                skipped.append((reason, path, "became no-touch/open at apply time"))
                log(f"  SKIP-LATE {path}")
                continue
            try:
                remove_path(path)
            except OSError as e:
                errors.append((path, str(e)))
                log(f"  ERROR {path}: {e}")
                continue
        deleted.append((reason, path, size))
        # folder bucket
        bucket = str(path)
        if str(path).startswith(str(TT_CKPT)):
            bucket = "/workspace/tt_viz_ckpt"
        elif str(path).startswith(str(MIXES / "src2" / "st")):
            bucket = "/workspace/mixes/src2/st"
        elif str(path).startswith(str(MIXES / "src2")):
            bucket = "/workspace/mixes/src2 (root/other)"
        elif str(path).startswith(str(MIXES / "deliver")):
            bucket = "/workspace/mixes/deliver"
        by_folder[bucket] += size
        log(f"  {'DEL' if args.apply else 'WOULD'} {gb(size):>8}  {path}  # {reason}")

    with tsv_path.open("w") as f:
        f.write("action\tbytes\tpath\treason\n")
        for reason, path, size in deleted:
            f.write(f"{'deleted' if args.apply else 'would_delete'}\t{size}\t{path}\t{reason}\n")

    after = df_workspace() if args.apply else before
    log("")
    log("bytes by folder (planned or deleted):")
    for k, v in sorted(by_folder.items(), key=lambda kv: -kv[1]):
        log(f"  {gb(v):>8}  {k}")
    log(f"total: {gb(sum(by_folder.values()))}")
    if args.apply:
        log(f"after df /workspace: used={gb(after['used'])} avail={gb(after['avail'])} {after['pcent']}")
        log(f"df used delta: {gb(before['used'] - after['used'])}")
        for k in folder_before:
            v = du_bytes(Path(k))
            log(f"  du {k}: {gb(v)}  (was {gb(folder_before[k])}, freed {gb(folder_before[k]-v)})")
    log(f"log: {log_path}")
    log(f"tsv: {tsv_path}")
    if errors:
        log(f"errors: {len(errors)}")
        return 2
    log_path.write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
