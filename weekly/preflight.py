#!/usr/bin/env python3
"""Weekly preflight (run through weekly/run_env.sh). usage: preflight.py <deliver_dir> [--refetch]
Checks, each pass/warn/fail into <deliver_dir>/preflight.json, and writes the crates the ladder uses:
  env        the live env is loaded in this process AND a child python sees it (the env13 $( ) subshell bug)
  mac        ssh to the Mac (runs the box's private net-repair script first, if present, for a replaced box) and the Mac data-volume free MB
  tracks     every crate track has st/<id>.json + st/<id>.wav (else dropped from crate_ok, listed)
  keys       every crate track has a key (checks.keys()); missing -> dropped from crate_ok, listed
  fulllen    #69: SHORT tracks (>15% under the release length) listed; --refetch swaps in Original/Extended uploads found on YouTube
  n1grid     writes st/<id>.nudge.json for tracks whose beat phase sits off the mix grid for a stretch (n1_grid_align.ensure_all)
  bob16      needs the pair table: tracks with no 16-bar beat-on-beat window in or out are kept out of crate_repair (Mix 13 rule)
Hard fail only when the crate left is too small to make 55 minutes (<30 tracks) or the env check fails."""
import json,os,sys,subprocess,time
R='/workspace/mixes';SRC2=f'{R}/src2';WK=f'{R}/weekly'
sys.path.insert(0,SRC2);sys.path.insert(0,f'{R}/src/tests');os.chdir(SRC2)
D=sys.argv[1];REFETCH='--refetch' in sys.argv
run=json.load(open(f'{D}/run.json'));out={};t0=time.time()
def put(k,status,**kw):out[k]=dict(status=status,**kw);print(f'[preflight] {k}: {status}',json.dumps(kw)[:400],flush=True)

# env
need=dict(WK_ENV='live-v1',FADE='tail',GATE_ALIGN_GUARD_MS='0',MASTER_TP_TARGET='-1.2')
mine={k:os.environ.get(k) for k in need};child=json.loads(subprocess.run([sys.executable,'-c','import os,json;print(json.dumps({k:os.environ.get(k) for k in %r}))'%list(need)],capture_output=True,text=True).stdout)
bad=[k for k,v in need.items() if mine[k]!=v or child[k]!=v]+[k for k in('LATE_IN_BASS','BAND_EQ_LATE_IN_BASS','TAIL_SHY_LEGACY') if os.environ.get(k)]
if 'pack_v4' not in os.environ.get('BAND_EQ_PACK','') or not os.path.isdir(os.environ.get('BAND_EQ_PACK','')):bad.append('BAND_EQ_PACK')
put('env','fail' if bad else 'pass',bad=bad)

# mac
ts=subprocess.run(['bash',os.environ.get('BOX_NET_FIX','/workspace/box-tools/ensure_net.sh')],capture_output=True,text=True) if os.path.exists(os.environ.get('BOX_NET_FIX','/workspace/box-tools/ensure_net.sh')) else None
mf=subprocess.run(['bash',f'{WK}/mac_free.sh'],capture_output=True,text=True)
if mf.returncode:put('mac','warn',msg='Mac unreachable: iCloud/visuals stages will retry',net_fix=(ts.stdout[-200:]+ts.stderr[-200:]) if ts else 'no box net fix script')
else:
  free=int(mf.stdout.strip());put('mac','pass' if free>=15000 else 'warn',free_mb=free,msg='' if free>=15000 else 'under 15 GB: visuals would go to Runpod')

# tracks + keys
import checks as C
K=C.keys();crate=[x for x in open(f'{D}/crate.txt').read().split()]
nost=[b for b in crate if not(os.path.exists(f'st/{b}.json') and os.path.exists(f'st/{b}.wav'))]
nokey=[b for b in crate if b not in K and b not in nost]
put('tracks','pass' if not nost else 'warn',dropped=nost)
put('keys','pass' if not nokey else 'warn',dropped=nokey)
ok=[b for b in crate if b not in nost and b not in nokey]

# full length (#69)
fl=f'{D}/fulllen.json'
if not os.path.exists(fl) or os.path.getmtime(fl)<os.path.getmtime(f'{D}/crate.txt'):
  subprocess.run([sys.executable,f'{WK}/fulllen.py','audit',f'{D}/crate.txt',f'{D}/titles.json',fl])
A=json.load(open(fl));swaps={}
if REFETCH and A['short']:
  subprocess.run([sys.executable,f'{WK}/fulllen.py','refetch',fl,f'{D}/titles.json',f'{D}/refetch.json'])
  if os.path.exists(f'{D}/refetch.json'):
    swaps={k:v['new'] for k,v in json.load(open(f'{D}/refetch.json'))['swaps'].items() if os.path.exists(f"st/{v['new']}.wav") and v['new'] in C.keys()}
    T=json.load(open(f'{D}/titles.json'))
    for o,n in swaps.items():T[n]=T.get(o,n)
    json.dump(T,open(f'{D}/titles.json','w'),indent=1)
    ok=[swaps.get(b,b) for b in ok]
put('fulllen','pass' if not A['short'] else 'warn',short=A['short'],no_reference=A['no_reference'],swapped=swaps,
    still_short=[b for b in A['short'] if b not in swaps])

# n1grid: tracks whose own beat phase sits off the mix grid for a stretch (prep.grid fits one phase per track) get per-bar
# source nudges, measured on top of the NUDGE table, so an entry on that stretch passes guardrails N1 (yt-dj-crate N1 RCA, Mix 9014)
import n1_grid_align as NG
ng=NG.ensure_all(ok);put('n1grid','pass',nudged={t:f'{len(n)} bars, {sorted(set(n.values()))} ms' for t,n in ng.items()},tracks=len(ok))

open(f'{D}/crate_ok.txt','w').write('\n'.join(ok)+'\n')

# bob16 (needs the table the ladder builds; the Friday preflight builds it ahead of the start)
tab=run.get('table');rep=list(ok)
if tab and os.path.exists(tab):
  import plan_search as PS,voc_overlap as VO
  T=json.load(open(tab));tr=[b for b in ok if b in T['tracks']]
  okw=lambda w:not(VO.search_veto(w) or w['both']<8 or w['R']<0.2 or w['mel']>PS.MELMAX or w['boff']>PS.BOFFMAX)
  def has(a,b):
    r=T['pairs'].get(f'{a}>{b}');return bool(r) and any(okw(w) and w['bob']>=16 for w in r['wins'])
  nob=[b for b in tr if not any(has(a,b) for a in tr if a!=b) and not any(has(b,c) for c in tr if c!=b)]
  rep=[b for b in ok if b not in nob]
  put('bob16','pass' if len(nob)<=len(tr)//5 else 'warn',no_bob16_entry=nob,tracks_in_table=len(tr))
else:put('bob16','skip',msg='pair table not built yet (checked again after the table stage)')
open(f'{D}/crate_repair.txt','w').write('\n'.join(rep)+'\n')

if len(ok)<30:put('crate_size','fail',n=len(ok),msg='fewer than 30 usable tracks: cannot make 55 minutes')
else:put('crate_size','pass',n=len(ok))
fail=[k for k,v in out.items() if v['status']=='fail']
json.dump(dict(at=time.strftime('%Y-%m-%dT%H:%M:%S%z'),secs=round(time.time()-t0),checks=out,fail=fail),open(f'{D}/preflight.json','w'),indent=1)
print('PREFLIGHT','FAIL '+str(fail) if fail else 'PASS',flush=True);sys.exit(1 if fail else 0)
