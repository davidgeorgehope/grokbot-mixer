#!/bin/bash
. /workspace/mixes/config.env  # TRAIN_HOST
# Daily 2026-12-05 blind clip export + iCloud/Drive copy + log.jsonl row.
# PREF_W stays 0. Does not rerun ingest or daily-1204 scoring.
#
# pro_blend_start_s=0.0: extract_protrans.run_one on today's pro.wav (research_1205/daily/pro_dec_36.json, not written
# into protrans_decisions.json) gave in_entry_clip_bar=0 (incoming already present at clip t=0, ~46.4 bars into
# Everlasting; all-band incoming rel level bar 0 = -2.2 dB), outgoing gone at clip bar 32, bass swap clip bar 1.
# Clip starts at mix 3934s, 24s before the listed chapter at 3958s. Independently measured today.
set -euo pipefail
export PREF_W=0
export PYTHONUNBUFFERED=1
export PATH="$HOME/bin:$PATH"
cd /workspace/mixes

DATE=2026-12-05
PICK=technimatic_liquicity2025__36
PRO_T0=0.0
KEY=/workspace/private/daily_${DATE}_key.json

python3 protrans/daily_export.py "$PICK" "$DATE" "$PRO_T0"
test -f "$KEY"

# Folder name depends on clip count (2 vs 3). Do not print the key mapping.
eval "$(python3 - << PY
import json, shlex
k = json.load(open("$KEY"))
letters = ''.join(sorted(k['letters']))
folder = f"$DATE blend A-B-C" if len(letters) >= 3 else f"$DATE blend A-B"
print(f"LETTERS={shlex.quote(letters)}")
print(f"FOLDER={shlex.quote(folder)}")
PY
)"

D='Library/Mobile Documents/com~apple~CloudDocs/DJ Mixes/Listen'
SSH=(ssh -o BatchMode=yes -o ConnectTimeout=20 -o ControlMaster=no "$TRAIN_HOST")
SCP=(scp -o BatchMode=yes -o ConnectTimeout=20 -o ControlMaster=no)

"${SSH[@]}" "mkdir -p \"$D/$FOLDER\""
for L in $(echo "$LETTERS" | sed 's/./& /g'); do
  src="deliver/protrans/daily_${DATE}_${L}.mp3"
  test -f "$src"
  lsz=$(stat -c%s "$src")
  "${SCP[@]}" "$src" "$TRAIN_HOST:/tmp/.daily1205_${L}.part"
  "${SSH[@]}" "cd \"$D\" && mv -f /tmp/.daily1205_${L}.part \"$FOLDER/${L}.mp3\""
  rsz=$("${SSH[@]}" "cd \"$D\" && stat -f%z \"$FOLDER/${L}.mp3\"")
  if [ "$lsz" != "$rsz" ]; then
    echo "ICLOUD_SIZE_MISMATCH $L local=$lsz remote=$rsz" >&2
    exit 1
  fi
  echo "ICLOUD_OK $L bytes=$lsz path=$D/$FOLDER/${L}.mp3" >&2
done
ICLOUD_AT=$(TZ=America/New_York date +%H:%M)

DRIVE_ROOT="gdrive:DJ Listen/$FOLDER"
for L in $(echo "$LETTERS" | sed 's/./& /g'); do
  src="deliver/protrans/daily_${DATE}_${L}.mp3"
  rclone copyto "$src" "$DRIVE_ROOT/${L}.mp3" --retries 5
  echo "DRIVE_COPY_OK $L" >&2
done
# Folder link (same style as the Dec 3 Drive folder).
DRIVE_LINK=$(rclone link "$DRIVE_ROOT")
echo "DRIVE_LINK $DRIVE_LINK" >&2

# Append log.jsonl in the Dec 3 format. No ratings. Do not print pro_letter.
python3 - << PY
import json, os, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

DATE, PICK, KEY = "$DATE", "$PICK", "$KEY"
FOLDER, DRIVE_LINK = "$FOLDER", "$DRIVE_LINK"
LETTERS, ICLOUD_AT = "$LETTERS", "$ICLOUD_AT"
k = json.load(open(KEY))
res = json.load(open("protrans/results/daily_2026-12-05.json"))
r2p = "protrans/results/daily_2026-12-05_r2.json"
r2 = json.load(open(r2p)) if os.path.exists(r2p) else None
meta = json.load(open("protrans/clips/train/technimatic_liquicity2025__36/meta.json"))
tz = ZoneInfo("America/New_York")
now = datetime.now(tz)

def mmss(sec):
    sec = int(round(float(sec)))
    h, sec = divmod(sec, 3600)
    m, s = divmod(sec, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def oembed(yt):
    url = "https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=" + yt
    with urllib.request.urlopen(url, timeout=15) as r:
        d = json.load(r)
    return d.get("title"), d.get("author_name")

mix_title, mix_ch = oembed("sLYQdlUB3Lc")
a_title, a_ch = oembed(meta["a"]["yt"])
b_title, b_ch = oembed(meta["b"]["yt"])
verified = (
    f"{now.date().isoformat()} oEmbed live: \"{mix_title}\" by {mix_ch}; "
    f"sources oEmbed live ({meta['a']['yt']} {a_title}, {meta['b']['yt']} {b_title})"
)

clip_start = float(meta["pro_clip_start"])
pro_t0 = float(k["pro_blend_start_s"])
# 40 s listening clip starts 10 s before blend, clamped at the pro wav start.
listen0 = clip_start + max(0.0, pro_t0 - 10.0)
listen1 = listen0 + 40.0
note = (
    "pro clip starts at the blend (incoming already present at t=0; "
    "DJ entered more than 24s before the listed chapter; incoming already ~46 bars into Everlasting at clip t=0), so the pro "
    "listening clip has no 10s pre-roll"
) if pro_t0 == 0.0 else ""

def win_txt(win):
    if not win or len(win) < 5:
        return str(win)
    return f"exit bar {win[1]} / cue {win[3]} / {win[4]} bars"

ed = k.get("engine_diff") or {}
hop = ed.get("hop") or {}
dwin, jwin = k["default"]["win"], k["joint"]["win"]
if k.get("near_identical"):
    differ = (
        f"near-identical: same_window={ed.get('same_window')}; "
        f"0.1 s hop diff mean {hop.get('mean')} dB, {hop.get('over_3db')}/{hop.get('n')} hops > 3 dB "
        f"(max {hop.get('mx')}); 1 s span diff-to-signal median {ed.get('span_db_median')} dB "
        f"(min {ed.get('span_db_min')}, {ed.get('spans_below_m15')}/{ed.get('n_spans')} below -15 dB)"
    )
else:
    differ = (
        f"not near-identical: "
        + ("same windows" if ed.get("same_window") else f"different windows (default {win_txt(dwin)}; joint {win_txt(jwin)})")
        + f"; 0.1 s hop diff mean {hop.get('mean')} dB, {hop.get('over_3db')}/{hop.get('n')} hops > 3 dB "
        f"(max {hop.get('mx')}); 1 s span diff-to-signal median {ed.get('span_db_median')} dB "
        f"(min {ed.get('span_db_min')}, {ed.get('spans_below_m15')}/{ed.get('n_spans')} below -15 dB)"
    )

pro_letter = next(L for L, v in k["letters"].items() if str(v.get("source", "")).startswith("pro"))
n = len(k["letters"])
js, ds = k["joint"]["score"], k["default"]["score"]
src = k["joint"].get("src")
export_note = (
    f"40 s clips, 10 s before each own blend start, tick, -14 LUFS"
    + ("; pro pre-roll clamped (clip starts at the blend)" if pro_t0 == 0.0 else "")
    + f". {n} clips: pro, default (ridegate), "
    + ("joint agreed with default" if k.get("near_identical") else
       f"joint (JOINT_PICKER=1, pack protrans/replica/joint_pack, src={src}, score {js} vs default {ds})")
    + f". Export finished {now.strftime('%H:%M')} ET; iCloud copy {ICLOUD_AT} ET; "
    f"Drive {DRIVE_LINK}."
)

row = {
    "pick_id": PICK,
    "split": "train",
    "dj": "Technimatic",
    "pro_mix": "Technimatic @ Liquicity Festival 2025",
    "pro_mix_url": "https://www.youtube.com/watch?v=sLYQdlUB3Lc",
    "pro_mix_url_verified": verified,
    "pair": "Chase & Status - Take Me Away -> Technimatic - Everlasting",
    "mix_time": {
        "a_listed": mmss(meta["a"]["t"]),
        "b_listed": mmss(meta["b"]["t"]),
        "blend_start": mmss(clip_start + pro_t0),
        "clip": f"{mmss(listen0)}-{mmss(listen1)}",
        "note": note,
    },
    "score_before": res["pick_before"],
    "score_after": res["pick_before"] if res.get("kept") is None else res.get("pick_before"),
    "kept": res.get("kept"),
    "joint_score": k["joint"]["score"],
    "joint_win": k["joint"]["win"],
    "default_win": k["default"]["win"],
    "clips": {L: f"deliver/protrans/daily_{DATE}_{L}.mp3" for L in sorted(k["letters"])},
    "listen": f"iCloud DJ Mixes/Listen/{FOLDER}",
    "drive": DRIVE_LINK,
    "key": KEY,
    "diag": "deliver/protrans/diagnostics/daily_2026-12-05.png",
    "placement": "deliver/protrans/diagnostics/daily_2026-12-05_provsours.png",
    "placement_note": "keep for after the listener answers (pro / default / joint rows)",
    "pref_w": 0,
    "pro_letter": pro_letter,
    "date": DATE,
    "tz": "America/New_York",
    "logged_at": now.strftime("%Y-%m-%dT%H:%M"),
    "ab_differs_check": differ,
    "export_note": export_note,
    "rules_tried": res.get("tried"),
    "rules_full_cohort": ([dict(name=t["name"], delta=t["delta"], train_mean=t.get("train_mean"), test_mean=t.get("test_mean"), kept=t.get("kept"), why=t.get("why")) for t in res.get("tried") if "train_mean" in t]
                          + ([dict(name=t["name"], delta=t["delta"], train_mean=t["train_mean"], test_mean=t["test_mean"], kept=bool(r2.get("kept") and r2["kept"]["name"] == t["name"]), why=t["why"]) for t in r2["tried"]] if r2 else [])),
    "base_cohort": dict(variant=res["base_variant"], train_mean=res["base"]["train_mean"], test_mean=res["base"]["test_mean"], n_fail=res["base"]["n_fail"]),
}
if r2 and r2.get("kept"):
    row["kept"] = r2["kept"]["name"]; row["score_after"] = r2["kept"]["pick_score"]

# score_after = pick_before when nothing was kept
if res.get("kept") is None and not (r2 and r2.get("kept")):
    row["score_after"] = res["pick_before"]

logp = "protrans/log.jsonl"
# Avoid a duplicate row if this script is re-run after a partial later step.
existing = []
if os.path.exists(logp):
    with open(logp) as f:
        existing = [json.loads(line) for line in f if line.strip()]
dup = any(r.get("date") == DATE and r.get("pick_id") == PICK and "clips" in r and r.get("type") not in ("rating", "rating_note") for r in existing)
if dup:
    print("LOG_EXISTS skip append", flush=True)
else:
    with open(logp, "a") as f:
        f.write(json.dumps(row, default=str) + "\n")
    print("LOG_OK", logp, flush=True)

print("PACKAGING_OK", f"n={n}", f"folder={FOLDER}", f"drive={DRIVE_LINK}", f"near={k.get('near_identical')}", flush=True)
PY
