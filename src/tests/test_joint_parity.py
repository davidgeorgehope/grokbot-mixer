"""Both engines must receive every change (the listener 2026-11-28, standing rule).
Any feature flag that gates default planning (src2/mix_simple.py, src2/plan_search.py) must be classified in
protrans/replica/joint_parity.json as read by the joint (ML) picker or exempt with a reason. A new flag without an entry fails."""
import json, re, os
ROOT = '/workspace/mixes'
M = json.load(open(f'{ROOT}/protrans/replica/joint_parity.json'))
def _flags():
    found = set()
    for f in ('src2/mix_simple.py', 'src2/plan_search.py'):
        s = open(f'{ROOT}/{f}').read()
        found |= set(re.findall(r"__import__\('(\w+)'\)\.(?:flag_on|on)\(", s))
        found |= {m for m in re.findall(r"import (\w+) as \w+", s) if re.search(rf"\b{m}\b.*\.flag_on\(|\bflag_on\b.*\b{m}\b", s) and os.path.exists(f'{ROOT}/src2/{m}.py') and 'def flag_on' in open(f'{ROOT}/src2/{m}.py').read()}
    return found

def test_every_planning_flag_is_classified():
    missing = sorted(f for f in _flags() if f not in M)
    assert not missing, f'planning flags with no joint-picker decision in joint_parity.json: {missing}'

def test_flags_marked_read_are_read_by_the_joint_path():
    jp = open(f'{ROOT}/protrans/replica/joint_picker.py').read(); rc = open(f'{ROOT}/protrans/recreate.py').read()
    bad = []
    for k, v in M.items():
        if k.startswith('_'): continue
        if v['joint'] == 'read':
            if k not in jp or v['env'] not in rc:   # module used by joint_picker, env key forwarded by recreate.apply_rules
                bad.append(k)
        else:
            assert v['joint'] == 'exempt' and v.get('reason'), f'{k}: exempt needs a reason'
    assert not bad, f'marked read but not wired: {bad}'

def test_joint_picker_actually_changes_with_the_flags():
    import sys; sys.path[:0] = [f'{ROOT}/protrans/replica', f'{ROOT}/src2']
    import joint_picker as JP
    r = dict(sa=dict(music_end=240, n_bars=245, drops=[[48, 100], [140, 236]], drop1=48, outro_start=224), sb=dict(music_end=240, n_bars=245, drop1=64, drops=[[64, 140]]))
    t = dict(win=['n', 96, None, 48, 8], X=8)
    assert JP.prior_nats(r, t, {}) == 0.0
    assert JP.prior_nats(r, t, {'SECTION_EXIT': '1'}) > 0 and JP.prior_nats(r, t, {'DATA_LIMITS': '1'}) > 0
    assert JP.prior_nats(r, t, {'DATA_LIMITS': '1', 'DATA_LIMITS_OFF': '1'}) == 0.0
