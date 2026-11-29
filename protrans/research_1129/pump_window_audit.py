"""Read-only harness audit (2026-11-29): the official pump check measures our V-dip over the planned blend [start, end),
while its pro p95 was calibrated over each pro's [incoming entry, outgoing gone). When our outgoing is already inaudible
before the planned end, dips of the incoming track alone count as 'pumping'. Re-measure ours over [start, gone) over our own
[incoming entry, outgoing gone) using the same -12 dB fader 'on' rule the pro window uses, and compare. Nothing is changed."""
import json, sys, glob, os, numpy as np
os.chdir('/workspace/mixes/src2'); sys.path[:0] = ['/workspace/mixes/protrans', '/workspace/mixes/protrans/replica', '/workspace/mixes/src2']
import run_admitted_tune as T, hardcheck as HC, blend_diag as BD
from engine import BS
cal = json.load(open(HC.CAL)); var = sys.argv[1]; out = {}
for r in sorted(T.load_ckpt(var).values(), key=lambda r: r['id']):
    if r.get('error'): continue
    ms = [m for m in glob.glob(r['ours'].replace('.mp3', '') + '_*_meta.json') if 'dry' not in m]
    if not ms: continue
    M = json.load(open(ms[0])); t = M['trans'][0]
    s0, A, B = BD.crop_decks(M, 0); n = int(round(len(A) / BS)); s, e = int(float(t['start_bar']) - s0), int(float(t['end_bar']) - s0)
    al = BD.band_bar_db(A + B, n, BS); alA = BD.band_bar_db(A, n, BS)
    ref = float(np.median(alA[max(0, s - 4):s])) if s >= 1 else float(alA[s])
    # the pro p95 window: [incoming entry, outgoing gone) with the SAME -12 dB 'on' rule as extract_protrans / hardcheck.ours_decisions
    s_m, e_m = float(t['start_bar']), float(t['end_bar']); x = np.arange(int(s_m) - 8, int(e_m) + 16) + 0.5
    ga, gb = HC._gain_db(M['decks'][0], x), HC._gain_db(M['decks'][1], x)
    b_in = next((k for k in range(len(x) - 1) if gb[k] > -12 and gb[k + 1] > -12), None); act = np.flatnonzero(ga > -12)
    a_gone = int(act[-1]) + 1 if len(act) else None
    ps = int(x[b_in] - 0.5) - s0 if b_in is not None else s; gone = int(x[a_gone] - 0.5) - s0 if a_gone is not None and a_gone < len(x) else e
    p_off = HC.vdip(al[s:e]); p_gone = HC.vdip(al[ps:gone]) if gone - ps >= 5 else 0.0
    out[r['id']] = dict(split=r['split'], pump_official=round(p_off, 2), pump_to_gone=round(p_gone, 2), bars_after_gone=e - gone, pro_style_window=[ps + s0, gone + s0], planned=[s + s0, e + s0],
                        fail_official=p_off > cal['pump_p95'], fail_to_gone=p_gone > cal['pump_p95'])
    if out[r['id']]['fail_official'] or out[r['id']]['fail_to_gone']: print(r['id'], out[r['id']], flush=True)
print('pump_p95', cal['pump_p95'], 'official fails', sum(v['fail_official'] for v in out.values()), 'fails over [start, gone)', sum(v['fail_to_gone'] for v in out.values()),
      'median bars our blend runs past outgoing gone', float(np.median([v['bars_after_gone'] for v in out.values()])), 'n', len(out))
json.dump(out, open(f'/workspace/mixes/protrans/research_1129/pump_window_{var}.json', 'w'), indent=1)
