"""Neon vision judge client (Neon-4 via the Neon API, shared protrans/neon_llm.py). Every call is appended to
runs/calls.jsonl with token usage. Switched from the previous provider on 2026-12-05 (standing rule: Neon 4 Neon for LLM work)."""
import base64, json, os, sys, time
H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(H))
import neon_llm as GT
MODEL = os.environ.get('JUDGE_MODEL', GT.MODEL)
LOG = os.path.join(H, 'runs', 'calls.jsonl')

def img(path):
    return {'inline_data': {'mime_type': 'image/png', 'data': base64.b64encode(open(path, 'rb').read()).decode()}}

def _part(p):
    return {'text': p['text']} if isinstance(p, dict) and p.get('type') == 'text' else p

def ask(system, parts, tag, model=None, temperature=0.0, retries=3):
    model = model or MODEL; err = ''
    for att in range(retries):
        try:
            t0 = time.time()
            txt, u, cost = GT.generate([_part(p) for p in parts], system=system, json_out=True, model=model, temperature=temperature)
            try: out = json.loads(txt)
            except Exception: out = {'_unparsed': txt[:2000]}
            open(LOG, 'a').write(json.dumps(dict(tag=tag, model=model, t=round(time.time() - t0, 1), usage=u, cost=round(cost, 5), out=out)) + '\n')
            return out
        except Exception as ex:
            err = f'{type(ex).__name__}: {str(ex)[:250]}'; time.sleep(3 * (att + 1))
    open(LOG, 'a').write(json.dumps(dict(tag=tag, model=model, error=err)) + '\n')
    return {'_error': err}
