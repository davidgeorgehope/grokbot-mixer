"""One call every compare / eval script makes to attach the pro pass (pro_pass.py) to its own output. Never raises: a failure is returned as {'error': ...}
so a compare run cannot be broken by it.
    import pro_pass_hook; out['pro_pass'] = pro_pass_hook.for_compare(dev=arms_json_by_arm, fresh=rows_by_arm_then_id)
  dev   = {arm: measure json (has 'picks': {id: {'win': ...}} and 'rows': [{'id','hc': {...}}])}            (approximate: window, +-1 bar)
  fresh = {arm: {id: gate_ckpt row (has 'ours' exact decision, 'hard': {...})}}                              (exact)
Adds per set: pickers_vs_pro (exit/cue/overlap error vs what the pro did on the same pair, with the random-pro null), checks_vs_pro (fails per named hard check next to
its pro fail rate, SUSPECT when > 5% of pro blends fail it), and a ready markdown block."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HARD = ('beat_clash', 'bass_hole', 'pumping', 'incoming_vanish', 'halfbeat_fail')
def _fails(rows):
    c = {k: 0 for k in HARD}
    for r in rows:
        h = r.get('hard') or r.get('hc') or {}
        for k in HARD: c[k] += int(bool(h.get(k)))
    return c
def for_compare(dev=None, fresh=None):
    try:
        import pro_pass
        out = {}
        if dev:
            arms = {a: j.get('picks', {}) for a, j in dev.items()}; rep = pro_pass.report(arms=arms, check_fails=None)
            fails = {a: _fails([r for r in j.get('rows', []) if 'hc' in r]) for a, j in dev.items()}
            rep['checks_vs_pro'] = {a: pro_pass.annotate(f) for a, f in fails.items()}; out['dev27'] = rep
        if fresh:
            rep = pro_pass.report(arms={a: list(R.values()) for a, R in fresh.items()}, check_fails=None)
            rep['checks_vs_pro'] = {a: pro_pass.annotate(_fails(list(R.values()))) for a, R in fresh.items()}; out['fresh18'] = rep
        out['suspect_checks'] = sorted(pro_pass.suspects())
        out['markdown'] = markdown(out)
        return out
    except Exception as e:
        return {'error': f'{type(e).__name__}: {e}'}
def markdown(out):
    import pro_pass
    L = []
    for k in ('dev27', 'fresh18'):
        r = out.get(k)
        if not r: continue
        L.append(f'## Pro pass: {k}'); L.append(pro_pass.markdown({'pickers_vs_pro': r.get('pickers_vs_pro')}).split('\n\nSuspect')[0])
        for arm, c in (r.get('checks_vs_pro') or {}).items():
            L.append(f'\n`{arm}` named hard checks vs pro:'); L.append(pro_pass.markdown({'checks_vs_pro': c, 'suspect_checks': []}).split('\n', 1)[1].split('\n\nSuspect')[0])
    L.append('\nSuspect checks (> 5% of pro blends fail): ' + ', '.join(out.get('suspect_checks') or ['none'])); return '\n'.join(L)
def write_md(out, path):
    open(path, 'w').write(out.get('markdown') or json.dumps(out, indent=1))

def nightly(tag):
    """run_nightly_card.sh hook: score every gate_ckpt/<tag>*.jsonl arm against the pro and write replica/<tag>_pro_pass.md (+ .json)."""
    import glob
    G = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'replica', 'gate_ckpt')
    fresh = {os.path.basename(p)[:-6]: {json.loads(l)['id']: json.loads(l) for l in open(p) if l.strip()} for p in sorted(glob.glob(os.path.join(G, tag + '*.jsonl')))}
    out = for_compare(fresh=fresh) if fresh else {'error': f'no gate_ckpt/{tag}*.jsonl arms'}
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'replica', f'{tag}_pro_pass')
    json.dump({k: v for k, v in out.items() if k != 'markdown'}, open(base + '.json', 'w'), indent=1); write_md(out, base + '.md'); print(out.get('markdown') or out); return out
if __name__ == '__main__' and len(sys.argv) > 2 and sys.argv[1] == 'nightly': nightly(sys.argv[2])
