"""The hillclimb grader is frozen. CI recomputes SHA-256 and fails if the bytes move without a lock update.

runner.py hashes LOCK_FILES when a climb starts and refuses a keep if that hash moves
(loop_guard.GraderLock). The committed pin is hillclimb/grader.sha256.json. It lists every
LOCK_FILES path, including grader.py and the other scripts the climb treats as the grader
(worker, runner, overlay, frozen EQ, render checks, pro_only). Data fixtures in LOCK_FIX
stay out of this check: they are not all in git, and this test must not need them.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
HC = os.path.join(REPO, 'hillclimb')
LOCK_PATH = os.path.join(HC, 'grader.sha256.json')


def _lock_files(runner_py: str) -> list:
    """LOCK_FILES as written in runner.py. Importing runner.py starts the climb harness."""
    tree = ast.parse(open(runner_py).read())
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == 'LOCK_FILES':
                files = ast.literal_eval(node.value)
                if not isinstance(files, list) or not all(isinstance(x, str) for x in files):
                    raise AssertionError('runner.py LOCK_FILES must be a list of path strings')
                return files
    raise AssertionError('hillclimb/runner.py no longer assigns LOCK_FILES')


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def test_hillclimb_grader_sha256_matches_lock():
    lock = json.load(open(LOCK_PATH))
    assert lock.get('algorithm') == 'sha256', (
        f'{LOCK_PATH} must declare "algorithm": "sha256" (got {lock.get("algorithm")!r})'
    )
    locked = lock.get('files')
    assert isinstance(locked, dict) and locked, f'{LOCK_PATH} has no files to lock'

    declared = _lock_files(os.path.join(HC, 'runner.py'))
    problems = []
    only_lock = sorted(set(locked) - set(declared))
    only_runner = sorted(set(declared) - set(locked))
    if only_lock or only_runner:
        problems.append(
            'grader.sha256.json and runner.py LOCK_FILES name different files. '
            f'only in the lock: {only_lock or "[]"}. only in LOCK_FILES: {only_runner or "[]"}. '
            'Add or remove the path in the lock in the same commit as the LOCK_FILES edit.'
        )

    for rel in sorted(set(locked) | set(declared)):
        path = os.path.normpath(os.path.join(HC, rel))
        if not os.path.isfile(path):
            problems.append(f'{rel}: missing file at {path}')
            continue
        if rel not in locked:
            continue
        expected = locked[rel]
        if not isinstance(expected, str) or len(expected) != 64 or any(c not in '0123456789abcdef' for c in expected):
            problems.append(f'{rel}: lock value {expected!r} is not a lowercase SHA-256 hex digest')
            continue
        actual = _sha256(path)
        if actual != expected:
            problems.append(
                f'{rel}: SHA-256 is {actual}, lock has {expected}. '
                'The grader changed without an intentional lock update.'
            )

    assert not problems, (
        'Hillclimb grader hash lock failed.\n'
        'These files are the locked grader (hillclimb/runner.py LOCK_FILES). '
        'A climb refuses a keep when any of them changes. '
        'If this edit is intentional, recompute SHA-256 and update '
        'hillclimb/grader.sha256.json in the same commit.\n'
        + '\n'.join(problems)
    )
