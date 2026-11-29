"""Keep unit tests from inheriting rules.json env written at import of plan_search."""
import os
from pathlib import Path
import pytest

# Snapshot only rules keys (plus rollback switches). Do not touch pytest's own
# env (PYTEST_CURRENT_TEST etc.) or the rest of the process environment.
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'protrans'))
from rules_env import RULE_KEYS
import paths

_EXTRA = (
    'RIDEGATE_OFF', 'LINGER_SHIFT_OFF', 'BASS_WAIT_OFF',
    'JOINT_PICKER_OFF', 'JOINT_VERIFY_OFF', 'JOINT_LEN_QUOTA_OFF',
    'DATA_LIMITS_OFF', 'BAND_EQ_OFF', 'VOCPEN_LEARNED_OFF',
    'JOINT_FALLBACK', 'JOINT_PICKER', 'JOINT_PACK', 'JOINT_WIDE',
    'WINDOW_PLANNER', 'RANKER', 'REPLICA', 'REPLICA_X', 'DROPCAND',
    'HARD_FALLBACK', 'GRAPH_CUT', 'BASS_FILL', 'MID_HOLD',
)
_KEYS = set(RULE_KEYS) | set(_EXTRA)
_SNAP = {k: os.environ.get(k) for k in _KEYS}
_RULES = Path(paths.RULES)
_RULES_BYTES = _RULES.read_bytes()


def _restore():
    for k in _KEYS:
        v = _SNAP[k]
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    if _RULES.read_bytes() != _RULES_BYTES:
        _RULES.write_bytes(_RULES_BYTES)
    # ridegate_live imports picker_1126, which points picker_1119.W at
    # nightly_1126_work (the live snapshot). test_early_exit imports
    # picker_1125_early_exit, which rewrites W to the archived 1125 dir.
    w = str(Path(__file__).resolve().parent / 'protrans' / 'replica' / 'nightly_1126_work')
    for name in ('picker_1119', 'picker_1119b', 'picker_1125', 'picker_1126'):
        m = sys.modules.get(name)
        if m is not None and hasattr(m, 'W'):
            m.W = w


@pytest.fixture(autouse=True)
def _isolate_rules_env():
    _restore()
    try:
        yield
    finally:
        _restore()
