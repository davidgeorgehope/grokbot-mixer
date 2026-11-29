"""DATA_LIMITS=1 (2026-11-28, off by default; rollback DATA_LIMITS_OFF=1 or unset). the listener 11-28 8:30 AM ET: replace hand-set planner
limits with pro-calibrated terms (docs/AUDIT_HAND_LIMITS_2026-11-28.md rows 2, 3, 4, 5, 6). Pro tables:
protrans/replica/datalimits/data_limits_pro.json (pro_limits_stats.py, corpus_v2, 1339 transitions). No styles are hand-coded and no hard
check threshold moves; every number below comes from that file.
  * blend length: engine tries LENS (16/24/32; 8 needs a bass-swap rework and fails guardrail O1, so it is not offered) and pays
    UNIT * -ln(p(X | incoming intro length) / max p) instead of SHORTPEN for X<32 (mix_simple) / X16PEN (plan_search).
    p = pro length mix measured like-for-like (real_blend overlap vs our crossfader's measured overlap per X).
  * exit position: UNIT * -ln(p(skipped-bars bin) / max p) replaces LW*0.4 per unplayed outgoing bar (pros leave at the tail 39%).
  * incoming cue: candidates also at the incoming's own drop minus X and every 16 bars up to it (old cap: bar 80).
  * plan tests: outro-reach and drop-landing floors = pro per-mix p5 (the 'pro p95' rule; RIDE_FRAC precedent), not 0.7 and 1/3.
Weighting each option by -ln(pro rate) is the overuse guard (listener: no option overused); compare_dl.py reports usage vs pro."""
import os, json, math
_P = None
def pro():
  global _P
  if _P is None:
    _P = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'protrans', 'replica', 'datalimits', 'data_limits_pro.json')))
  return _P
def _on(v): return str(v or '').strip().lower() not in ('', '0', 'false', 'none', 'no', 'off')
def flag_on(env=None):
  e = env or os.environ
  return _on(e.get('DATA_LIMITS')) and not _on(e.get('DATA_LIMITS_OFF'))
UNIT = float(os.environ.get('DATA_LIMITS_UNIT', 8))   # same unit as section_exit (the engine's 8-pen window step)
LENS = (16, 24, 32)   # 8 is out: engine swap_at needs >=12 bars and guardrail O1 (both audible >=8 bars) prices it out
def _ib(sb):
  d1 = int((sb or {}).get('drop1') or 0); return str(sum(d1 > t for t in pro()['intro_bkt']))
def len_dist(sb=None):
  P = pro(); return P['len_by_intro'].get(_ib(sb), P['len_all']) if sb is not None else P['len_all']
def len_cost(X, sb=None):
  d = len_dist(sb); p = d.get(str(int(X)))
  if p is None:  # non-grid length: nearest engine length
    p = d[min(d, key=lambda k: abs(int(k) - X))]
  return UNIT * -math.log(max(p, 1e-3) / max(d.values()))
def skip_cost(skipped):
  P = pro(); b = max([x for x in P['skip_bins'] if x <= max(0, skipped)]); d = P['skip_all']
  return UNIT * -math.log(max(d[str(b)], 1e-3) / max(d.values()))
def cue_list(nb, X, d1):
  """incoming cue bars: the old 0..80 step-16 grid, extended every 16 bars up to the drop, plus the drop-aligned cue (d1-X)"""
  hi = min(nb - 3 * X, max(81, (d1 or 0) - X + 1))
  s = set(range(0, max(0, hi), 16))
  if d1 is not None and 0 <= d1 - X < nb - 3 * X: s.add(int(d1 - X))
  return sorted(s)
def outro_frac(): return float(pro()['outro_frac_p5'])
def drop_frac(): return float(pro()['land_frac_p5'])
def binom_floor(n, p, q=0.05):
  """per-blend pro rate -> the count a mix of n blends must reach: the q-quantile of Binomial(n, p) (a mix drawn at the pro rate falls below it only q of the time).
  Used by the plan tests for drop landing and outro reach instead of a per-mix p5 (which is 0.0 because some pro mixes land nothing: that would disable the check)."""
  from scipy.stats import binom
  return int(binom.ppf(q, int(n), float(p)))
def land_floor(n): return binom_floor(n, pro()['land_rate'])
def outro_floor(n): return binom_floor(n, pro()['outro_rate'])

# ---- joint (ML) picker port, 2026-11-28 (standing rule: every default improvement also goes into JOINT_PICKER) -------------------------
# The joint picker scores (exit, cue, length) triples with an ensemble of LambdaMART rankers. Its score is a ranking score; one nat of pro
# log-prior is added per -ln(pro share) with NO free weight (lambda = 1): S_adj = S - nats. Same tables as the engine path.
def nats_len(X, sb=None): return len_cost(X, sb) / UNIT
def nats_skip(skipped): return skip_cost(skipped) / UNIT
def nats_sx(): r = rate_sx(); return math.log((1 - r) / r)
def rate_sx(): return float(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'protrans', 'replica', 'sectexit', 'pro_exit_rates.json')))['section_exit_rate'])
JOINT_XS = (8, 16, 24, 32)   # the joint picker's own 8 stays; 24 added with DATA_LIMITS
