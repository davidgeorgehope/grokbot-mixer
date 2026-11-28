#!/usr/bin/env bash
# Detached wait-then-render for train_host_render.sh. Survives an ssh drop:
# the box starts this with nohup and only polls/pulls over short ssh calls.
set -euo pipefail
ROOT=${TT_ROOT:-$HOME/tt_viz}
if [ -f "$ROOT/work/render.env" ]; then
  # shellcheck disable=SC1091
  set -a
  . "$ROOT/work/render.env"
  set +a
fi
export PATH="${ROOT}/venv/bin:/opt/homebrew/bin:/usr/local/bin:${PATH:-}"
export PYTHONPATH="${ROOT}${PYTHONPATH:+:$PYTHONPATH}"
export TT_ROOT="$ROOT"
log() { printf '[host_run] %s\n' "$*"; }

idle_pct() {
  # Second top sample is the real one (~1s). Idle is the free-capacity signal;
  # 1-min load on this host is inflated by thread-heavy apps (simulator, etc.)
  # even when several cores are free.
  top -l 2 -n 0 -s 1 2>/dev/null | awk '/CPU usage:/ {i=$7} END {gsub("%","",i); if (i=="") i=0; print i+0}'
}

ncpu=$(sysctl -n hw.ncpu 2>/dev/null || echo 10)
# Need about 1.5 cores free for one Chrome Metal worker: 1.5/ncpu of idle.
NEED_IDLE=${HEADROOM_IDLE_PCT:-$(awk -v n="$ncpu" 'BEGIN{printf "%.1f", (n>0)?(150.0/n):15}')}
WAIT=${WAIT_HEADROOM_SEC:-600}
LEVEL=${HEADROOM_LEVEL:-15}
t0=$(date +%s)
log "wait start ncpu=$ncpu need_idle=${NEED_IDLE}% mem_level>=$LEVEL wait_sec=$WAIT"
while true; do
  lvl=$(sysctl -n kern.memorystatus_level 2>/dev/null || echo 0)
  idle=$(idle_pct)
  mem_ok=0; cpu_ok=0
  awk -v l="$lvl" -v t="$LEVEL" 'BEGIN{exit !(l+0>=t+0)}' && mem_ok=1
  awk -v a="$idle" -v c="$NEED_IDLE" 'BEGIN{exit !(a+0>=c+0)}' && cpu_ok=1
  log "headroom level=$lvl idle=${idle}% need_idle=$NEED_IDLE mem_ok=$mem_ok cpu_ok=$cpu_ok"
  if [ "$mem_ok" -eq 1 ] && [ "$cpu_ok" -eq 1 ]; then
    log "headroom ok; starting render_full"
    break
  fi
  now=$(date +%s)
  if [ $((now - t0)) -ge "$WAIT" ]; then
    # Floor: at least ~0.8 cores free and RAM ok.
    floor=$(awk -v n="$ncpu" 'BEGIN{printf "%.1f", (n>0)?(80.0/n):8}')
    if [ "$mem_ok" -eq 1 ] && awk -v a="$idle" -v f="$floor" 'BEGIN{exit !(a+0>=f+0)}'; then
      log "WAIT_TIMEOUT starting anyway (memory ok, idle=${idle}% >= floor ${floor}%)"
      break
    fi
    log "WAIT_TIMEOUT memorystatus_level=$lvl idle=${idle}%; refusing to start Chrome"
    exit 4
  fi
  sleep 15
done

HERE="$ROOT/turntable_viz"
cd "$ROOT"
export MIX="${MIX:-$ROOT/payload/mix.audio}"
export OUT="${OUT:-$ROOT/out_leftover.mp4}"
export WORK="${WORK:-$ROOT/work}"
export MIXER_ROOT="${MIXER_ROOT:-$ROOT}"
export ST_DIR="${ST_DIR:-$ROOT/payload/st}"
export SRC_DIR="${SRC_DIR:-$ROOT/payload/src}"
exec bash "$HERE/render_full.sh"
