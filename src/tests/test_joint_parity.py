"""Both engines must receive every change (the listener 2026-11-28, standing rule).
Any feature flag that gates default planning (src2/mix_simple.py, src2/plan_search.py) must be classified in
protrans/replica/joint_parity.json as read by the joint (ML) picker or exempt with a reason. A new flag without an entry fails."""
import json, re, os
import pytest
ROOT = '/workspace/mixes'
SNAP = f'{ROOT}/protrans/replica/nightly_1126_work/accepted_snapshot.jsonl'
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
    jp = open(f'{ROOT}/protrans/replica/joint_picker.py').read(); rc = open(f'{ROOT}/protrans/recreate.py').read() + open(f'{ROOT}/protrans/rules_env.py').read()
    bad = []
    for k, v in M.items():
        if k.startswith('_'): continue
        if v['joint'] == 'read':
            # Module name in joint_picker, or the env key when the flag is implemented there
            # (joint_v24lb selects the pack inside joint_picker; it is not a separate module).
            # The env key must also be forwarded by recreate / rules_env.
            if (k not in jp and v['env'] not in jp) or v['env'] not in rc:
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


# ---- no-fallback default (the listener 2026-11-28: "40% is bad. Can we just remove the fallback?") ----
def _row():
    if not os.path.exists(SNAP):
        pytest.skip('accepted snapshot not on this box')
    import sys; sys.path[:0] = [f'{ROOT}/protrans/replica', f'{ROOT}/protrans', f'{ROOT}/src2']
    import ridegate_live as R
    return next(r for r in R.load_all_built() if r['id'] == 'joe_syntax_hospital__09')   # margin 0.763 <= tau 1.0: the old rule fell back here

def _huge_tau(monkeypatch, JP):
    # pack-agnostic legacy rule: with tau above any margin the old rule must abstain (packs are retrained, margins move)
    ms, _ = JP.load_live(); monkeypatch.setattr(JP, 'load_live', lambda dest=None: (ms, 1e9))

def test_no_fallback_is_default_and_flag_restores_old_rule(monkeypatch):
    import joint_picker as JP
    r = _row()
    assert not JP.fallback_on({}) and JP.fallback_on({'JOINT_FALLBACK': '1'})
    _huge_tau(monkeypatch, JP)
    new, old = JP.decide_live(r, {}), JP.decide_live(r, {'JOINT_FALLBACK': '1'})
    assert old['is_default'] and old['joint_src'] == 'fallback_low_confidence'
    assert not new['is_default'] and new['joint_src'] in ('own', 'own_is_default')
    assert new['win'] == new['ranked'][0]['win'] and len(new['ranked']) > 1       # own top pick + own next-best list
    ms = [c['joint_margin'] for c in new['ranked']]; assert ms == sorted(ms, reverse=True)

def test_veto_takes_next_best_never_the_default(monkeypatch):
    import ridegate_live as R, joint_picker as JP, ride_preview as RP
    r = _row(); new = JP.decide_live(r, {}); wins = [list(c['win']) for c in new['ranked']]
    dwin = ['n', int(r['dex']), None, int(r['dcue']), int(r['dX'])]
    cs = [dict(win=w) for w in wins] + [dict(win=dwin)]
    monkeypatch.setattr(R, 'row_for_render', lambda *a, **k: r)
    monkeypatch.setattr(R, 'predict_rows', lambda pack, rows: [dict(win=None, is_default=True)])
    monkeypatch.setattr(RP, 'lock_preview_on', lambda *a, **k: True)
    monkeypatch.setattr(RP, 'pump_preview_on', lambda *a, **k: False)
    vetoed = {tuple(wins[0])}
    monkeypatch.setattr(RP, 'preview_lock', lambda a, b, w: dict(ok=tuple(w) not in vetoed, reason='x'))
    hit, dec, _ = R.maybe_apply(None, r['sa'], r['sb'], dwin, cs, a_yt='a', b_yt='b', env={'JOINT_PICKER': '1'})
    assert dec['joint_src'] == 'own_after_veto' and list(hit['win']) == wins[1] != dwin
    assert dec['joint_vetoes'][0]['win'] == wins[0] and dec['joint_vetoes'][0]['why'] == 'lock'
    vetoed.update(tuple(w) for w in wins)       # everything vetoed -> report it, engine window
    hit, dec, _ = R.maybe_apply(None, r['sa'], r['sb'], dwin, cs, a_yt='a', b_yt='b', env={'JOINT_PICKER': '1'})
    assert dec['joint_src'] == 'all_vetoed' and hit is None
    # legacy rule: a veto falls back to the default
    _huge_tau(monkeypatch, JP)
    vetoed.clear(); vetoed.update([tuple(JP.decide_live(r, {'JOINT_FALLBACK': '1', 'x': 1})['win'] or [])])
    hit, dec, _ = R.maybe_apply(None, r['sa'], r['sb'], dwin, cs, a_yt='a', b_yt='b', env={'JOINT_PICKER': '1', 'JOINT_FALLBACK': '1'})
    assert dec['joint_src'] == 'fallback_low_confidence' and hit is None


# ---- render-verify chain + per-length price (11-28 8-bar overuse fix) ----
def test_joint_alts_are_the_models_own_later_picks_never_the_default(monkeypatch):
    import ridegate_live as R, joint_picker as JP, ride_preview as RP
    r = _row(); new = JP.decide_live(r, {}); wins = [list(c['win']) for c in new['ranked']]
    dwin = ['n', int(r['dex']), None, int(r['dcue']), int(r['dX'])]
    monkeypatch.setattr(R, 'row_for_render', lambda *a, **k: r)
    monkeypatch.setattr(R, 'predict_rows', lambda pack, rows: [dict(win=None, is_default=True)])
    monkeypatch.setattr(RP, 'lock_preview_on', lambda *a, **k: False); monkeypatch.setattr(RP, 'pump_preview_on', lambda *a, **k: False)
    hit, dec, _ = R.maybe_apply(None, r['sa'], r['sb'], dwin, [dict(win=w) for w in wins], a_yt='a', b_yt='b', env={'JOINT_PICKER': '1'})
    assert list(hit['win']) == wins[0] and dec['joint_alts'] == [w for w in wins[1:] if w != dwin][:6]
    assert dwin not in dec['joint_alts'] and wins[0] not in dec['joint_alts']

def test_verify_is_default_on_with_an_off_switch():
    rc = open(f'{ROOT}/protrans/recreate.py').read()
    assert "'JOINT_VERIFY_OFF'" in rc and "_flag_on(rules.get('JOINT_VERIFY')" not in rc   # default on, rollback JOINT_VERIFY_OFF=1
    assert "ridegate_info['joint_src'] = 'own_after_render_veto'" in rc

def test_len_price_only_from_the_pack_and_zero_for_the_default_pack(tmp_path, monkeypatch):
    import json, shutil, joint_picker as JP
    r = _row(); t = dict(win=['n', 96, None, 48, 8], X=8)
    assert JP.len_price() == {} and JP.prior_nats(r, t, {}) == 0.0
    d = tmp_path / 'pk'; shutil.copytree(JP.PACK_DIR, d)
    m = json.load(open(d / 'pack.json')); m['len_price'] = {'8': 1.5, '16': 0.0, '32': 0.4}; json.dump(m, open(d / 'pack.json', 'w'))
    monkeypatch.setenv('JOINT_PACK', str(d))
    assert JP.len_price() == {8: 1.5, 16: 0.0, 32: 0.4} and JP.prior_nats(r, t, {}) == 1.5
