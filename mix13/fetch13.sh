#!/usr/bin/env bash
# Mix 13 fetch: restore cold sources (exact original files the grids were made on) from Drive "DJ Mixes Archive/box-offload-2026-11-29/src2/cold_sources",
# rebuild st/<id>.wav with restore_audio.py (bit-exact prep steps), half-beat check the cold tracks. Tracks that end HALF-OFF / error / no source
# are dropped from the crate (crate_ok.txt), never forced. Idempotent.
set -uo pipefail
cd /workspace/mixes/src2
. /workspace/mixes/mix13/env13.sh
R='gdrive:DJ Mixes Archive/box-offload-2026-11-29/src2/cold_sources'
for b in $(cat /workspace/mixes/mix13/cold.txt); do
  if [ -f "$b.m4a" ] || [ -f "$b.flac" ]; then echo "$b source present"; continue; fi
  if timeout 600 rclone copyto "$R/$b.m4a" "$b.m4a" 2>/dev/null; then echo "$b m4a from Drive"
  elif timeout 600 rclone copyto "$R/$b.flac" "$b.flac"; then echo "$b flac from Drive"
  else echo "$b NO SOURCE"; fi
done
python3 restore_audio.py $(cat /workspace/mixes/mix13/crate.txt) || echo "restore_audio rc=$?"
python3 - <<'PY'
import json,os,sys
sys.path.insert(0,'.')
import halfbeat
crate=open('/workspace/mixes/mix13/crate.txt').read().split(); cold=set(open('/workspace/mixes/mix13/cold.txt').read().split())
ok=[];out=[]
for b in crate:
    if not os.path.exists(f'st/{b}.wav'): out.append((b,'no st wav')); continue
    if b in cold:
        try:
            r=halfbeat.check(b)
            print(b,'halfbeat margin=%+.2f'%r['margin'],'HALF-OFF' if r['half_off'] else ('uncertain' if r['uncertain'] else 'ok'),flush=True)
            if r['half_off']: out.append((b,'HALF-OFF grid')); continue
        except Exception as e:
            out.append((b,f'halfbeat error {e}'[:200])); continue
    ok.append(b)
open('/workspace/mixes/mix13/crate_ok.txt','w').write('\n'.join(ok)+'\n')
print('crate_ok',len(ok),'dropped',out)
sys.exit(0 if len(ok)>=30 else 1)
PY
