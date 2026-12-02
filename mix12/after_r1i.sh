#!/usr/bin/env bash
# Overnight driver for Mix 12 r1i. Waits for jobs/mix12-r1i, then:
#   accepted -> verify Deeper exit/Sweet Lies vs sections, (official gate already ran inside repair12r1i.sh, gate only), render as render-mix12f
#               through runjob + render12.sh (SKIP_DRY_GATE=1 like r1e), wait, then stage the A/B from the new render.
#   not accepted -> stage the A/B with a dry-rendered clip of the best rebuilt candidate (plan_mix12_r1h_best5864.json, all_ok but 58.64 min, UNSHIPPABLE).
# Never remasters, never ships to iCloud, never messages anyone.
set -uo pipefail
cd /workspace/mixes
LOG=/workspace/mixes/jobs/after-r1i.log
exec >>"$LOG" 2>&1
echo "after_r1i start $(date -Is)"
while ! grep -qE '^(done|failed)' jobs/mix12-r1i.status 2>/dev/null; do sleep 60; done
echo "r1i status: $(cat jobs/mix12-r1i.status)"
. /workspace/mixes/mix12/env12.sh
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
if grep -q '^done' jobs/mix12-r1i.status && [ -f src2/plan_mix12_r1i.json ] && grep -q 'GATE_RESULT REAL= \[\]' jobs/mix12-r1i.log; then
  python3 - <<'PY' || { echo "STRUCTURE CHECK FAILED: no render"; touch jobs/after-r1i.structure_failed; exit 4; }
import json,sys
P=json.load(open('/workspace/mixes/src2/plan_mix12_r1i.json')); ids=[p['id'] for p in P]
A,B='F1NCnCxyhqc','OYzCe1T_Gpg'; i=ids.index(A); assert ids[i+1]==B
w=P[i]['out_win']; SA=json.load(open('/workspace/mixes/src2/st/%s.sections.json'%A)); SB=json.load(open('/workspace/mixes/src2/st/%s.sections.json'%B))
kind,e,p,ib,X=w
dump=(p+16) if kind in('la','ab','lx') else e
s_in=(ib+16) if kind in('lb','ab') else ib+X
mid=any(lo<dump<hi for lo,hi in SA['drops'])
print('Deeper window',w,'dump bar',dump,'outro_start',SA['outro_start'],'music_end',SA['music_end'],'in drop',mid,'| SL in',s_in,'drop1',SB['drop1'])
assert w!=['n',144,None,16,16]
assert not (kind in('n','lb') and mid), 'Deeper dumped mid-drop'
assert s_in>=SB['drop1']-8, 'Sweet Lies still deep in its intro at the dump'
for r in ('J3oTRY7AdE4','j9AuFRpLk7U','3f-XOhfDhxk'): assert r in ids
PY
  for st in jobs/render-mix12*.status; do grep -q running "$st" 2>/dev/null && { echo "a mix12 render is already running: $st"; exit 3; }; done
  avail=$(( $(awk '/MemAvailable:/ {print $2}' /proc/meminfo) / 1024 )); W=$(( (avail - 3000) / 2500 )); [ "$W" -lt 1 ] && W=1; [ "$W" -gt 2 ] && W=2
  export PFW=$W NPAR=$W SKIP_DRY_GATE=1
  echo "launch render-mix12f PFW=$W $(date -Is)"
  bash jobs/runjob.sh render-mix12f bash mix12/render12.sh plan_mix12_r1i.json </dev/null >jobs/render-mix12f.launch.log 2>&1
  echo "render-mix12f: $(cat jobs/render-mix12f.status)"
  if grep -q '^done' jobs/render-mix12f.status; then
    python3 mix12/ab_deeper.py src2/mix12_gain9.mp3 src2/mix12_meta.json && echo "AB staged from the new render"
  else
    echo "render failed; A/B from a dry clip of the accepted plan"
    ( cd src2 && python3 ../mix12/ab_clip_dry.py /workspace/mixes/src2/plan_mix12_r1i.json ) && NEW_DESC='dry clip of accepted r1i plan (render failed)' python3 mix12/ab_deeper.py src2/ab_deeper_clip.mp3 src2/ab_deeper_clip_meta.json
  fi
else
  echo "no accepted r1i plan; A/B with dry clip of the best rebuilt (unshippable, <60) candidate"
  ( cd src2 && python3 ../mix12/ab_clip_dry.py /workspace/mixes/src2/plan_mix12_r1h_best5864.json ) && NEW_DESC='dry clip of r1h-best rebuilt plan (lb,96,None,80,16 Deeper exit), all_ok but 58.64 min: UNSHIPPABLE, no render' python3 mix12/ab_deeper.py src2/ab_deeper_clip.mp3 src2/ab_deeper_clip_meta.json
fi
echo "after_r1i done $(date -Is)"
