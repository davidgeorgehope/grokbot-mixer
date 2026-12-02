"""Shared rules.json defaults for official evals and full-mix renders.

Official evals call apply_rules(rules) and write the result over the process
env (a mutated rules dict is how cohort arms are expressed).

Full-mix entry points call apply_to_environ(), which fills in rules.json
defaults only for keys that are not already set. Explicit env wins, so
experiments and rollbacks still work. *_OFF rollback flags always win.

Both paths resolve identical defaults when the process env does not already
set a rules key (issue #46).
"""
from __future__ import annotations
import json, os
import paths

# Defaults from the nightly protrans hill-climb (kept 2026-11-09: 2-bar bass swap, held-out 25.19 -> 26.58).
DEFAULTS = {
    'BASS_SWAP_BARS': 3, 'HIGH_OFS': 8, 'LONG_SOLO': 16, 'LONG_SWAP': 'exit',
    'LONG_SOLO_STRUCT': 1, 'linger_pen_w': 0.15,
    'RIDEGATE': 1, 'RIDEGATE_LOCK': 1, 'RIDEGATE_PUMP': 1,
    'BAND_EQ': 1,  # 2026-11-29: pack_v4 + incoming-bass-timed cut; rollback BAND_EQ_OFF=1
    'JOINT_V24LB': 1,  # 2026-11-29: joint_pack_v24lb is the default ML pack; rollback JOINT_V24LB_OFF=1 or JOINT_PACK=.../joint_pack
}

# Keys forwarded from a rules dict into the process env. Dead flags removed 2026-11-29
# (see yt-dj-crate#29 feature-flag audit). Keep in-flight / revisit / shipped keys only.
RULE_KEYS = (
    'FADE', 'BASS_SWAP_BARS', 'SWAP_POS', 'HIGH_SWAP', 'HIGH_OFS', 'STRUCT', 'LOOP32',
    'LONG_RISE', 'LONG_XP', 'LONG_XP2', 'LONG_EXIT', 'LONG_SOLO', 'LONG_SWAP', 'LONG_SOLO_STRUCT',
    'TAIL_EXIT', 'TAIL_RATE', 'TAIL_SHALLOW', 'TAIL_SHALLOW_CAP',
    'SNAP_IN', 'SNAP_IN_DB', 'SNAP_IN_HOLD',
    'FINE_PHASE', 'FINE_PHASE_MIN_MS', 'FINE_PHASE_MIN_STRENGTH',
    'BLEND_LOCK', 'BLEND_LOCK_MIN_MS', 'BLEND_LOCK_MAX_MS',
    'HALFBEAT_LOCK', 'HALFBEAT_LOCK_MAX_MS',
    'STRUCTW', 'STRUCTB', 'STRUCT_COND', 'OUTRO_QC',
    'EXITPOS', 'EXITPOS_GATE', 'EXITPOS_DROP',
    'DRUMCLASH', 'DRUMCLASH_W', 'PLAN_LAND',
    'ESTAB', 'ESTAB_W', 'ESTAB_DB',
    'PICKER_STYLE_GATED', 'PICKER_STYLE_GATED_MAP', 'PICKER_INJECT_CS',
    'BREAK_EXIT',
    'EARLY_EXIT', 'EARLY_EXIT_HOLD_DB', 'EARLY_EXIT_RATE',
    'PRO_FADE', 'PRO_FADE_ENTRY_DB', 'PRO_FADE_SHELF_DB', 'PRO_FADE_EXIT_SLOPE',
    'PRO_FADE_HIGH_OFS', 'PRO_FADE_BASS_CUT_DB', 'PRO_FADE_BASS_REL',
    'PRO_FADE_BASS_SW', 'PRO_FADE_BASS_REL_MID', 'PRO_FADE_RESPECT_EXIT',
    'RIDEGATE', 'RIDEGATE_PACK', 'LINGER_GUARD', 'RIDEGATE_LOCK', 'RIDEGATE_PUMP',
    'RIDEGATE_EE', 'LINGER_SHIFT',
    'LEVEL_COMP', 'LEVEL_COMP_TRIG', 'LEVEL_COMP_CAP', 'LEVEL_COMP_RATE',
    'BASS_WAIT', 'BASS_WAIT_DB',
    'JOINT_PICKER', 'JOINT_FALLBACK', 'JOINT_PACK', 'JOINT_V24LB', 'JOINT_V24LB_OFF',
    'JOINT_LEN_QUOTA', 'JOINT_LEN_QUOTA_OFF',
    'JOINT_LEN_MAP', 'JOINT_VERIFY_OFF', 'JOINT_VERIFY_N',
    'SECTION_EXIT', 'DATA_LIMITS', 'DATA_LIMITS_OFF',
    'BAND_EQ', 'BAND_EQ_OFF', 'BAND_EQ_PACK', 'BAND_EQ_ADAPTIVE', 'BAND_EQ_NEVER_RIDE', 'BAND_EQ_LATE_HANDOFF',
    'BAND_EQ_HIGHS_OVL', 'BAND_EQ_HIGHS_OVL_OFF',
    'VOC_LEARNED', 'VOCPEN_LEARNED_OFF',
)

_OFF = ('', '0', 'false', 'none', 'no')


def _on(v):
    return str(v or '').strip().lower() not in _OFF


def load_rules(path=None):
    return json.load(open(path or paths.RULES))


def _apply_off_flags(rules, environ):
    """Rollback *_OFF flags always win over both rules.json and a stale on-switch."""
    rules = dict(rules)
    if _on(environ.get('RIDEGATE_OFF')):
        rules['RIDEGATE'] = 0
        rules['RIDEGATE_LOCK'] = 0
        rules['RIDEGATE_PUMP'] = 0
    if _on(environ.get('LINGER_SHIFT_OFF')):
        rules['LINGER_SHIFT'] = 0
    if _on(environ.get('BASS_WAIT_OFF')):
        rules['BASS_WAIT'] = 0
    if _on(environ.get('BAND_EQ_OFF')):
        rules['BAND_EQ'] = 0
    if _on(environ.get('JOINT_V24LB_OFF')):
        rules['JOINT_V24LB'] = 0
    return rules


def apply_rules(rules=None, environ=None):
    """Official path: values from DEFAULTS + the given (or file) rules dict, with *_OFF applied.

    A mutated rules dict is how cohort arms turn a flag on; those values win over
    whatever happens to already be in the process env.
    """
    environ = environ if environ is not None else os.environ
    rules = {**DEFAULTS, **(load_rules() if rules is None else rules)}
    rules = _apply_off_flags(rules, environ)
    env = {}
    for k in RULE_KEYS:
        if k in rules and rules[k] is not None:
            env[k] = str(rules[k])
    return env


def apply_to_environ(rules=None, environ=None):
    """Full-mix path: fill rules.json defaults for keys not already set.

    Explicit env vars win (experiments / rollbacks). *_OFF flags still force those
    features off even if an on-switch is already in the env.
    """
    environ = environ if environ is not None else os.environ
    resolved = apply_rules(rules, environ)
    for k, v in resolved.items():
        if k not in environ:
            environ[k] = v
    # *_OFF last, so a rollback always sticks
    if _on(environ.get('RIDEGATE_OFF')):
        environ['RIDEGATE'] = '0'
        environ['RIDEGATE_LOCK'] = '0'
        environ['RIDEGATE_PUMP'] = '0'
    if _on(environ.get('LINGER_SHIFT_OFF')):
        environ['LINGER_SHIFT'] = '0'
    if _on(environ.get('BASS_WAIT_OFF')):
        environ['BASS_WAIT'] = '0'
    if _on(environ.get('BAND_EQ_OFF')):
        environ['BAND_EQ'] = '0'
    if _on(environ.get('JOINT_V24LB_OFF')):
        environ['JOINT_V24LB'] = '0'
    return {k: environ.get(k) for k in resolved}
