"""Training data is pro DJ blends only (the listener, 2026-12-05; replaces the 2026-11-27 'feed my verdicts' rule).

His blind-test ratings, A/B picks, notes and verdicts are EVALUATION ONLY. Every path that builds training rows,
fits weights, calibrates a threshold or ranks candidates calls one of these guards; a non-pro label raises
NonProLabel (loud, never skipped). There is no override flag.

    check_rows(rows, where)        rows must be pro rows: no listener set, no rating / preference keys
    check_sets(sets, where)        training group sets (joint picker) must all be pro sets
    forbid_source(path, where)     refuse to read a listener-feedback file for training
Logs stay where they are (protrans/log.jsonl, ratings.jsonl, protrans/replica/listener_prefs.jsonl, src2/pair_prefs.json)
and evaluation scripts may read them; training code may not.
"""
from __future__ import annotations
import os

PRO_TRAIN_SETS = frozenset({'dev'})                      # joint picker / ridegate: labelled pro transitions
PRO_EVAL_SETS = frozenset({'dev', 'fresh', 'protrans', 'holdout'})
LISTENER_SETS = frozenset({'pref', 'listener', 'human', 'david', 'rating', 'verdict'})
LISTENER_KEYS = frozenset({'rating', 'ratings', 'rating_pro', 'rating_ours', 'rating_joint', 'rating_default',
                           'preferred', 'prefer', 'prefer_among_ours', 'pref_kind', 'pref_strength', 'guess_pro',
                           'guessed_pro', 'truth_pro', 'joint_vs_default', 'joint_vs_pro', 'pick_is', 'human_label'})
LISTENER_FILES = frozenset({'ratings.jsonl', 'listener_prefs.jsonl', 'pair_prefs.json', 'blend_ratings.jsonl',
                            })  # quarantine_verdicts.json is pro-data curation (which pro mixes are clean), not a label
LISTENER_LOGS = ('protrans/log.jsonl', 'daily/log.jsonl')  # path suffixes (bare 'log.jsonl' is too generic)


class NonProLabel(RuntimeError):
    pass


def _fail(where, why):
    raise NonProLabel(f'[pro_only] {where}: {why}. Models learn from pro DJ blends only; '
                      f"the listener's ratings/verdicts are evaluation only (rule 2026-12-05).")


def check_rows(rows, where):
    rows = list(rows)
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            continue
        s = str(r.get('set') or '').lower()
        if s in LISTENER_SETS:
            _fail(where, f"row {i} ({r.get('id')}) has listener set {s!r}")
        bad = sorted(LISTENER_KEYS & set(r))
        if bad:
            _fail(where, f"row {i} ({r.get('id')}) carries listener keys {bad}")
    return rows


def check_sets(sets, where, allowed=PRO_TRAIN_SETS):
    bad = sorted({str(s) for s in sets} - set(allowed))
    if bad:
        _fail(where, f'training groups from non-pro sets {bad} (allowed {sorted(allowed)})')


def is_listener_source(path):
    p = os.path.abspath(str(path))
    return os.path.basename(p) in LISTENER_FILES or any(p.endswith('/' + s) for s in LISTENER_LOGS)


def forbid_source(path, where):
    if is_listener_source(path):
        _fail(where, f'refusing to train from listener-feedback file {path}')
