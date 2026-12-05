#!/usr/bin/env bash
# Render a twin-turntable mix visual on the home training Mac (ssh alias TRAIN_HOST
# in config.env) and pull finished segments back to the box. Resumes from CKPT_DIR.
# This is the default full-mix path. It does not rent a GPU and does not fall back
# to Runpod. Set TURNTABLE_RENDER=runpod on a wrapper if you intentionally want a pod.
#
# Same inputs as runpod_render.sh: META MIX OUT [TRACKLIST] [MASTER] GROOVE_DIVE CKPT_DIR
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
# shellcheck disable=SC1091
[ -z "${TRAIN_HOST:-}" ] && [ -f /workspace/mixes/config.env ] && . /workspace/mixes/config.env
H="${TRAIN_HOST:?set TRAIN_HOST in config.env}"
SSH=(ssh -o ControlMaster=no -o ControlPath=none -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o TCPKeepAlive=yes -o BatchMode=yes "$H")
SSH_RETRIES=${SSH_RETRIES:-6}
RSYNC=(rsync -a --partial --compress --human-readable)
MIX=${MIX:?set MIX}
OUT=${OUT:?set OUT}
META=${META:-}
TRACKLIST=${TRACKLIST:-}
MASTER=${MASTER:-}
GROOVE_DIVE=${GROOVE_DIVE:-1}
CKPT_DIR=${CKPT_DIR:-/workspace/tt_viz_ckpt/$(basename "${OUT%.mp4}")}
REMOTE_ROOT=${REMOTE_ROOT:-tt_viz}
KEEP_CKPT=${KEEP_CKPT:-1}
WORKERS=${WORKERS:-1}   # one Chrome; mem-guard caps watched processes at 6 GB and the host is shared
BACKEND=${BACKEND:-gpu}
SKIP_AUDIO_MUX=1
POLL_SEC=${POLL_SEC:-30}
STALL_SEC=${STALL_SEC:-900}
WAIT_HEADROOM_SEC=${WAIT_HEADROOM_SEC:-600}
PULL_DONE_RETRIES=${PULL_DONE_RETRIES:-12}   # after the remote render ends, keep retrying the remaining pull
PULL_BACKOFF_SEC=${PULL_BACKOFF_SEC:-10}     # first backoff; doubles each try, cap 120s
# Headroom is decided on the host (host_run.sh): memorystatus_level plus idle-CPU
# percent (about 1.5 cores free). 1-min load is not the gate; it is inflated here
# by thread-heavy apps even when several cores are idle.
HEADROOM_LEVEL=${HEADROOM_LEVEL:-15}
log() { printf '[train_host_render] %s\n' "$*"; }

# Short ssh calls only. Retries on a drop; the render itself is detached on the host.
ssh_retry() {
  local n=0 rc=0
  while true; do
    "${SSH[@]}" "$@"
    rc=$?
    [ "$rc" -eq 0 ] && return 0
    n=$((n + 1))
    if [ "$n" -ge "$SSH_RETRIES" ]; then
      return "$rc"
    fi
    log "ssh failed rc=$rc (try $n/$SSH_RETRIES); retry in 10s"
    sleep 10
  done
}

# Poll helper: one attempt, never kills the box job.
ssh_once() {
  "${SSH[@]}" "$@"
}

# shellcheck disable=SC1091
. "$HERE/ckpt_sync.sh"
# ckpt_sync also wants run_wait / SSH / TARGET for pod pull; we only use the local helpers.
run_wait() { "$@"; }

log "host alias is TRAIN_HOST; ckpt=$CKPT_DIR dive=$GROOVE_DIVE workers=$WORKERS backend=$BACKEND"
"${SSH[@]}" 'echo host_ok; uname -s; sysctl -n hw.ncpu hw.memsize kern.memorystatus_level' >/tmp/tt_host_probe.$$ || {
  log "FATAL: TRAIN_HOST is not reachable over ssh (BatchMode). Not falling back to a rented GPU."
  exit 2
}
read -r _ok _un ncpu memsize memlevel < <(tr '\n' ' ' </tmp/tt_host_probe.$$; echo)
rm -f /tmp/tt_host_probe.$$
log "host reachable cores=$ncpu mem_bytes=$memsize memorystatus_level=${memlevel:-?}"

# --- box-side checkpoint dir (already-finished Runpod/host segments live here) ---
mkdir -p "$CKPT_DIR"
if [ ! -s "$CKPT_DIR/segs.json" ]; then
  [ -n "$META" ] || { log "FATAL: META is required to build segs when CKPT_DIR has no segs.json"; exit 2; }
  mkdir -p "$CKPT_DIR/segs"
  TL_ARG=(); [ -n "$TRACKLIST" ] && [ -f "$TRACKLIST" ] && TL_ARG=(--tracklist "$TRACKLIST")
  python3 "$HERE/build_segs.py" "$META" "$MIX" "$CKPT_DIR/segs" --fps "${FPS:-30}" "${TL_ARG[@]}"
  cp "$CKPT_DIR/segs/segs.json" "$CKPT_DIR/segs.json"
fi
# Rewrite timing paths in segs.json to the box ckpt copy (they may still point at a pod work dir).
python3 - "$CKPT_DIR" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
p = root / "segs.json"
d = json.loads(p.read_text())
changed = False
for s in d["segs"]:
    tag = s["tag"]
    local = root / "segs" / f"{tag}.timing.json"
    if local.is_file() and s.get("timing") != str(local):
        s["timing"] = str(local)
        changed = True
if changed:
    p.write_text(json.dumps(d, indent=1))
    print("rewrote timing paths")
else:
    print("timing paths ok")
PY
# Whole-mix dive plan (same gap rule as render_full.sh). Needed when we only render leftover segs.
if [ ! -s "$CKPT_DIR/dive_plan.json" ]; then
  GROOVE_DIVE=$GROOVE_DIVE python3 "$HERE/prep.py" --plan-dives "$CKPT_DIR/segs.json" \
    --out "$CKPT_DIR/dive_plan.json" --st "${ST_DIR:-/workspace/mixes/src2/st}" \
    --dive-gap-sec "${DIVE_GAP_SEC:-600}"
fi
python3 -c "import json;d=json.load(open('$CKPT_DIR/segs.json'));
print('\n'.join(s['tag']+'\t'+s['timing'] for s in d['segs']))" > "$CKPT_DIR/seg_list.txt"
NSEG=$(python3 -c "import json;print(len(json.load(open('$CKPT_DIR/segs.json'))['segs']))")
DONE=$(ckpt_count)
log "plan has $NSEG segments; box already has $DONE finished"

# --- remaining track ids (only copy what leftover segs need) ---
STAGE=$(mktemp -d /tmp/tt_host_stage.XXXXXX)
trap 'rm -rf "$STAGE"' EXIT
python3 - "$CKPT_DIR" "$STAGE" "${ST_DIR:-/workspace/mixes/src2/st}" "${SRC_DIR:-/workspace/mixes/src2}" "$MIX" "${META:-}" "${TRACKLIST:-}" <<'PY'
import json, os, shutil, sys
from pathlib import Path
ckpt, stage, st_dir, src_dir, mix, meta, tracklist = sys.argv[1:8]
ckpt, stage, st_dir, src_dir = Path(ckpt), Path(stage), Path(st_dir), Path(src_dir)
done = {p.name for p in ckpt.glob("seg[0-9]*") if (p / "done.marker").is_file() and (p / "video.mp4").is_file()}
plan = json.loads((ckpt / "segs.json").read_text())
remain = [s for s in plan["segs"] if s["tag"] not in done]
ids = []
for s in remain:
    t = json.loads(Path(s["timing"]).read_text())
    for d in t.get("decks") or []:
        i = d.get("id")
        if i and i not in ids:
            ids.append(i)
(stage / "src").mkdir(parents=True)
(stage / "st").mkdir()
(stage / "work" / "segs").mkdir(parents=True)
# Prefer compact containers for the host copy (prep.py walks flac, wav, m4a, ...).
# If we only place m4a/mp3, prep will use that and we avoid shipping flac/wav.
for i in ids:
    for ext in (".m4a", ".mp3", ".opus", ".ogg", ".flac", ".wav"):
        src = src_dir / f"{i}{ext}"
        if src.is_file():
            shutil.copy2(src, stage / "src" / src.name)
            break
    else:
        raise SystemExit(f"missing source audio for {i}")
    stj = st_dir / f"{i}.json"
    if not stj.is_file():
        raise SystemExit(f"missing analysis {stj}")
    shutil.copy2(stj, stage / "st" / stj.name)
    sec = st_dir / f"{i}.sections.json"
    if sec.is_file():
        shutil.copy2(sec, stage / "st" / sec.name)
# mix + meta + dive plan + leftover timing / segs.json (paths rewritten to the remote work dir later)
shutil.copy2(mix, stage / "mix.audio")
if meta:
    shutil.copy2(meta, stage / "meta.json")
if tracklist and Path(tracklist).is_file():
    shutil.copy2(tracklist, stage / "tracklist.md")
shutil.copy2(ckpt / "dive_plan.json", stage / "work" / "dive_plan.json")
for s in remain:
    tag = s["tag"]
    src_t = Path(s["timing"])
    dest_t = stage / "work" / "segs" / f"{tag}.timing.json"
    shutil.copy2(src_t, dest_t)
    s["timing"] = f"WORKREL/segs/{tag}.timing.json"
left = dict(plan)
left["segs"] = remain
left["mix"] = "MIXREL"
(stage / "work" / "segs.json").write_text(json.dumps(left, indent=1))
(stage / "remain_tags.txt").write_text("\n".join(s["tag"] for s in remain) + ("\n" if remain else ""))
print(f"remaining={len(remain)} ids={len(ids)}")
if not remain:
    print("NOTHING_LEFT")
PY

if [ ! -s "$STAGE/remain_tags.txt" ]; then
  log "all $NSEG segments already on the box; assembling"
else
  # --- rsync code + payload ---
  log "syncing renderer + leftover-seg payload to TRAIN_HOST:$REMOTE_ROOT"
  "${SSH[@]}" "mkdir -p $REMOTE_ROOT/turntable_viz $REMOTE_ROOT/venv $REMOTE_ROOT/payload $REMOTE_ROOT/work"
  "${RSYNC[@]}" --delete --exclude node_modules --exclude '__pycache__' --exclude '.pull.*' \
    "$HERE/" "$H:$REMOTE_ROOT/turntable_viz/"
  # prep.py adds .. to sys.path and imports beatgrid_viz (sibling of turntable_viz/).
  "${RSYNC[@]}" "$HERE/../beatgrid_viz.py" "$H:$REMOTE_ROOT/beatgrid_viz.py"
  "${RSYNC[@]}" "$STAGE/" "$H:$REMOTE_ROOT/payload/"
  "${RSYNC[@]}" "$HERE/../beatgrid_viz.py" "$H:$REMOTE_ROOT/beatgrid_viz.py"
  # rewrite WORKREL/MIXREL now that we know the remote home path
  "${SSH[@]}" "python3 - <<'PY'
import json, os, pathlib
home = pathlib.Path.home()
root = home / '$REMOTE_ROOT'
work = root / 'payload' / 'work'
mix = root / 'payload' / 'mix.audio'
p = work / 'segs.json'
d = json.loads(p.read_text())
d['mix'] = str(mix)
for s in d['segs']:
    s['timing'] = s['timing'].replace('WORKREL', str(work))
p.write_text(json.dumps(d, indent=1))
(work/'seg_list.txt').write_text(''.join(s['tag']+'\t'+s['timing']+'\n' for s in d['segs']))
# also a copy under work/ that render_full will use
import shutil
dest = root / 'work'
dest.mkdir(exist_ok=True)
# do not clobber already-finished remote segs
for item in work.iterdir():
    target = dest / item.name
    if item.is_dir():
        target.mkdir(exist_ok=True)
        for f in item.iterdir():
            shutil.copy2(f, target / f.name)
    else:
        shutil.copy2(item, target)
print('remote work ready', dest)
PY"

  # --- python venv + npm (once, reused) ---
  log "ensuring host venv + node modules"
  "${SSH[@]}" 'export PATH=/opt/homebrew/bin:/usr/local/bin:$PATH
set -euo pipefail
ROOT=$HOME/'"$REMOTE_ROOT"'
PYBIN=$(command -v python3.11 || command -v python3)
if [ ! -x "$ROOT/venv/bin/python" ]; then
  "$PYBIN" -m venv "$ROOT/venv"
fi
"$ROOT/venv/bin/python" -c "import numpy,scipy,librosa,soundfile,PIL" 2>/dev/null || \
  "$ROOT/venv/bin/pip" install -q "numpy" "scipy" "librosa" "soundfile" "pillow"
node --version >/dev/null
which ffmpeg >/dev/null
cd "$ROOT/turntable_viz"
if [ ! -d node_modules/puppeteer-core ]; then
  npm ci --omit=dev
fi
echo DEPS_OK
'

  # --- probe WebGL; fail closed on software if BACKEND=gpu ---
  log "probing host WebGL2"
  PROBE_OUT=$("${SSH[@]}" 'export PATH=/opt/homebrew/bin:/usr/local/bin:$PATH
set -euo pipefail
cd $HOME/'"$REMOTE_ROOT"'/turntable_viz
node probe_webgl.mjs
' | tee /tmp/tt_host_probe_gl.$$) || {
    log "FATAL: WebGL probe failed on TRAIN_HOST. Not falling back to CPU (would take many hours) or to a rented GPU."
    cat /tmp/tt_host_probe_gl.$$ >&2 || true
    exit 3
  }
  TT_GL=$(printf '%s\n' "$PROBE_OUT" | awk -F= '/PROBE_OK/{print $2}' | awk '{print $1}')
  # awk above is weak; parse backend= from PROBE_OK
  TT_GL=$(printf '%s\n' "$PROBE_OUT" | sed -n 's/.*PROBE_OK backend=\([^ ]*\).*/\1/p' | tail -1)
  [ -n "$TT_GL" ] || { log "FATAL: probe did not print PROBE_OK"; exit 3; }
  log "host WebGL winner TT_GL=$TT_GL"
  echo "$PROBE_OUT"

  # --- launch detached host_run.sh (waits for free RAM/idle CPU, then render_full) ---
  # The wait and the render both live on the host under nohup, so an ssh drop
  # cannot kill them. The box only does short ssh polls after this.
  log "starting detached host_run (RESUME=1 WORKERS=$WORKERS BACKEND=$BACKEND TT_GL=$TT_GL)"
  ENVF=$(mktemp /tmp/tt_render_env.XXXXXX)
  cat > "$ENVF" <<EOF
export MIX="\$HOME/$REMOTE_ROOT/payload/mix.audio"
export OUT="\$HOME/$REMOTE_ROOT/out_leftover.mp4"
export WORK="\$HOME/$REMOTE_ROOT/work"
export MIXER_ROOT="\$HOME/$REMOTE_ROOT"
export ST_DIR="\$HOME/$REMOTE_ROOT/payload/st"
export SRC_DIR="\$HOME/$REMOTE_ROOT/payload/src"
export TT_ROOT="\$HOME/$REMOTE_ROOT"
export BACKEND="$BACKEND"
export TT_BACKEND="$BACKEND"
export TT_GL="$TT_GL"
export WORKERS="$WORKERS"
export GROOVE_DIVE="$GROOVE_DIVE"
export FX_RECORD_SWAP="${FX_RECORD_SWAP:-1}"
export FX_LIGHTS="${FX_LIGHTS:-1}"
export SKIP_AUDIO_MUX=1
export RESUME=1
export KEEP_WORK=1
export WAIT_HEADROOM_SEC="$WAIT_HEADROOM_SEC"
export HEADROOM_LEVEL="$HEADROOM_LEVEL"
export CHROME_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
export PYTHONUNBUFFERED=1
EOF
  # Expand \$HOME on the host after copy.
  ssh_retry "mkdir -p \$HOME/$REMOTE_ROOT/work"
  scp -q -o ControlMaster=no -o ControlPath=none -o ConnectTimeout=15 -o BatchMode=yes "$ENVF" "$H:$REMOTE_ROOT/work/render.env.in"
  rm -f "$ENVF"
  ssh_retry 'set -euo pipefail
ROOT=$HOME/'"$REMOTE_ROOT"'
mkdir -p "$ROOT/work"
if [ -f "$ROOT/work/render.pid" ] && kill -0 "$(cat "$ROOT/work/render.pid")" 2>/dev/null; then
  echo already_running pid=$(cat "$ROOT/work/render.pid")
  exit 0
fi
python3 -c "from pathlib import Path; p=Path.home()/\"'"$REMOTE_ROOT"'\"/\"work\"/\"render.env.in\"; t=p.read_text().replace(\"\\$HOME\", str(Path.home())); (p.parent/\"render.env\").write_text(t)"
export PATH="$ROOT/venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
nohup env PATH="$PATH" nice -n 10 bash "$ROOT/turntable_viz/host_run.sh" >> "$ROOT/work/render.log" 2>&1 &
echo $! > "$ROOT/work/render.pid"
echo LAUNCHED pid=$(cat "$ROOT/work/render.pid")
'

  # Pull finished segments. ssh+tar retries with exponential backoff so a network
  # blip (Mix 13: remote finished, box had 19/20, one pull timed out and the stage
  # exited) resumes automatically instead of failing the stage.
  pull_new_segs() {
    local list want=() t tmp files n=0 ok bo
    list=$(ssh_retry "cd \$HOME/$REMOTE_ROOT/work 2>/dev/null && for d in seg[0-9]*/; do d=\${d%/}; [ -s \$d/done.marker ] && [ -s \$d/video.mp4 ] && echo \$d; done; true") || list=""
    for t in $list; do
      [ -s "$CKPT_DIR/$t/done.marker" ] || want+=("$t")
    done
    [ ${#want[@]} -gt 0 ] || return 0
    bo=$PULL_BACKOFF_SEC
    while [ "$n" -lt "$SSH_RETRIES" ]; do
      tmp="$CKPT_DIR/.pull.$$"; rm -rf "$tmp"; mkdir -p "$tmp"
      files=""
      for t in "${want[@]}"; do files="$files $t/data.json $t/video.mp4 $t/done.marker"; done
      if "${SSH[@]}" "cd \$HOME/$REMOTE_ROOT/work && tar -cf - $files" | tar -C "$tmp" -xf -; then
        ok=1
        for t in "${want[@]}"; do
          if _ck_seg_ok "$tmp/$t"; then
            rm -rf "$CKPT_DIR/$t"; mkdir -p "$CKPT_DIR/$t"
            mv "$tmp/$t/data.json" "$tmp/$t/video.mp4" "$CKPT_DIR/$t/"
            mv "$tmp/$t/done.marker" "$CKPT_DIR/$t/"
            log "pulled $t ok; box has $(ckpt_count)/$NSEG"
            last_change=$(date +%s)
          else
            log "pulled $t failed validation; will retry"
            ok=0
          fi
        done
        rm -rf "$tmp"
        [ "$ok" = 1 ] && return 0
      else
        log "pull tar failed (try $((n + 1))/$SSH_RETRIES); retry in ${bo}s"
        rm -rf "$tmp"
      fi
      n=$((n + 1))
      [ "$n" -ge "$SSH_RETRIES" ] && return 1
      sleep "$bo"
      bo=$((bo * 2)); [ "$bo" -gt 120 ] && bo=120
      list=$(ssh_retry "cd \$HOME/$REMOTE_ROOT/work 2>/dev/null && for d in seg[0-9]*/; do d=\${d%/}; [ -s \$d/done.marker ] && [ -s \$d/video.mp4 ] && echo \$d; done; true") || list=""
      want=()
      for t in $list; do
        [ -s "$CKPT_DIR/$t/done.marker" ] || want+=("$t")
      done
      [ ${#want[@]} -gt 0 ] || return 0
    done
    return 1
  }

  # --- poll and pull finished leftover segments ---
  last_change=$(date +%s)
  pull_tries=0
  while true; do
    sleep "$POLL_SEC"
    pull_new_segs || true
    # remote still running?
    remote_state=$(ssh_once "ROOT=\$HOME/$REMOTE_ROOT
if [ -f \$ROOT/work/render.pid ] && kill -0 \$(cat \$ROOT/work/render.pid) 2>/dev/null; then echo running
elif grep -q TURNTABLE_FULL_DONE \$ROOT/work/render.log 2>/dev/null; then echo done
elif [ -f \$ROOT/work/render.pid ]; then echo exited
else echo missing
fi
tail -3 \$ROOT/work/render.log 2>/dev/null | tr '\n' '|'
" || echo sshfail)
    log "progress: $(ckpt_count)/$NSEG $remote_state"
    done_n=$(ckpt_count)
    if [ "$done_n" -ge "$NSEG" ]; then
      log "all segments on the box"
      # stop remote concat if it is still going, not required
      break
    fi
    case "$remote_state" in
      sshfail*)
        log "ssh drop while polling; will reattach (render is detached on the host)"
        ;;
      done*|exited*)
        pull_tries=$((pull_tries + 1))
        if [ "$pull_tries" -ge "$PULL_DONE_RETRIES" ]; then
          log "FATAL: remote render ended but box only has $done_n/$NSEG segments after $pull_tries pull retries. Last remote lines: $remote_state"
          exit 5
        fi
        bo=$((PULL_BACKOFF_SEC * (1 << (pull_tries - 1))))
        [ "$bo" -gt 120 ] && bo=120
        log "remote render ended but box has $done_n/$NSEG; retry pull $pull_tries/$PULL_DONE_RETRIES in ${bo}s"
        sleep "$bo"
        continue
        ;;
    esac
    now=$(date +%s)
    # A polling ssh drop does not count as a stall (the host job may still be working).
    if [ "$remote_state" != sshfail ] && [ "${remote_state#sshfail}" = "$remote_state" ]; then
      if [ $((now - last_change)) -ge "$STALL_SEC" ]; then
        log "FATAL: no new finished segment for ${STALL_SEC}s. Not falling back to a rented GPU."
        exit 6
      fi
    fi
  done
fi

# --- assemble + mux master on the box ---
PULL_TMP=${OUT}.video-only.mp4
ckpt_assemble "$PULL_TMP" || { log "FATAL: assemble failed (a segment is missing or invalid)"; exit 1; }
ffprobe -v error -show_entries format=duration:stream=codec_name,width,height -of compact "$PULL_TMP"
mkdir -p "$(dirname "$OUT")"
if [ -n "${MASTER:-}" ] && [ -f "$MASTER" ]; then
  case "${MASTER,,}" in
    *.m4a|*.aac|*.mp4) ACODEC=(-c:a copy); amsg="stream copy" ;;
    *) ACODEC=(-c:a aac -b:a 320k -ar 44100 -ac 2); amsg="320k AAC" ;;
  esac
  log "muxing master audio ($amsg) into $OUT"
  ffmpeg -nostdin -y -loglevel error -i "$PULL_TMP" -i "$MASTER" \
    -map 0:v -map 1:a:0 -c:v copy "${ACODEC[@]}" -shortest -movflags +faststart \
    "$OUT" </dev/null
  rm -f "$PULL_TMP"
else
  mv "$PULL_TMP" "$OUT"
fi
ffprobe -v error -show_entries format=duration:stream=codec_name,width,height -of compact "$OUT"
log "wrote $OUT"
if [ "${KEEP_CKPT:-1}" != 1 ]; then rm -rf "$CKPT_DIR"; log "ckpt: removed $CKPT_DIR"; fi
