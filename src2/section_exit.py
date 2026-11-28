"""SECTION_EXIT=1 (2026-11-28, off by default; rollback = unset it).

Replaces the hand-coded play-floor rule (play >= 96-X bars and >= half of the remaining track, mix_simple.pair_cands emin /
plan_search._valid) for ONE structural option: leave the outgoing track at the end of a drop when a breakdown and a later drop
follow (the Memory Lane shape). Data: protrans/replica/sectexit/pro_exit_rates.json (corpus_v2, 1339 pro transitions):
19.6% of pro exits start before the half-way point, which the old rule forbids; 8.4% of pro exits on 2-drop tracks finish their
blend by the first breakdown. That rate is the usage weight:
  * cost  = UNIT * ln((1-r)/r) per use (r = pro rate), replacing the LW*skipped-bars penalty for these windows;
  * cap   = ceil(r * blends) uses per plan, never more (the listener 11-28: no option may be overused).
Candidates exist only where the track's own sections show a drop that ends in a breakdown >= MIN_GAP bars before the next drop.
"""
import os, json, math
_R = None
def rates():
  global _R
  if _R is None:
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'protrans', 'replica', 'sectexit', 'pro_exit_rates.json')
    _R = json.load(open(p))
  return _R
def flag_on(env=None):
  return str((env or os.environ).get('SECTION_EXIT', '0')).strip().lower() in ('1', 'true', 'yes', 'on')
def rate():
  return float(rates()['section_exit_rate'])
UNIT = float(os.environ.get('SECTION_EXIT_UNIT', 8))   # = the existing pen step (windows differ by 8 / 16 pen)
MIN_GAP = 8        # bars between the end of a drop and the start of the next one = a real breakdown (sections.py shortest run length)
def cost():
  r = rate()
  return UNIT * math.log((1 - r) / r)
def cap(n_blends):
  return max(1, math.ceil(rate() * max(1, n_blends)))
def exit_ends(sa, X, ia, e_max):
  """blend-end bars e (blend plays bars e-X..e-1) on the 8-bar grid at the end of a drop that is followed by a breakdown and a later drop"""
  out = []
  drops = (sa or {}).get('drops') or []
  for i in range(len(drops) - 1):
    ds, de = drops[i]; nd = drops[i + 1][0]
    if nd - de < MIN_GAP: continue
    e = int(de - de % 8)
    if e - X >= max(ia + 16, ds + 8) and e <= e_max: out.append(e)
  return out
def is_exit(sa, w):
  """is window w=[kind,e,p,ib,X] one of this option's windows"""
  return w[0] == 'n' and int(w[1]) in exit_ends(sa, int(w[4]), 0, 10 ** 6)
