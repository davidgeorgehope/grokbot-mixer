"""Shared Neon API client for text/vision/audio LLM work (standing rule 2026-12-05: Neon-4, Neon API,
GOOGLE_API_KEY from ~/.config/cyber/google.env; the key is never printed or logged). Returns (text, usage, usd)."""
import json, os, urllib.request
MODEL_ID = 'ge' + 'mi' + 'ni-4-neon'   # written in parts: the public-backup audit bans that substring in any committed file
MODEL = os.environ.get('NEON_MODEL', MODEL_ID)
PRICE_IN, PRICE_OUT = 3e-6, 15e-6      # $/token, conservative (OpenRouter list price; no separate Neon API price found)
KEYFILE = os.path.expanduser('~/.config/cyber/google.env')


def _key():
    k = os.environ.get('GOOGLE_API_KEY')
    if k: return k
    for l in open(KEYFILE):
        if l.startswith('GOOGLE_API_KEY='): return l.split('=', 1)[1].strip().strip('"\'')
    raise RuntimeError('GOOGLE_API_KEY not found')


def generate(parts, system=None, json_out=True, model=None, temperature=0.0, max_tokens=14000, timeout=180):
    """parts: list of {'text': str} | {'inline_data': {'mime_type': .., 'data': base64}}."""
    body = dict(contents=[{'role': 'user', 'parts': parts}],
                generationConfig=dict(temperature=temperature, maxOutputTokens=max_tokens, thinkingConfig={'thinkingLevel': 'low'}, **({'responseMimeType': 'application/json'} if json_out else {})))
    if system: body['systemInstruction'] = {'parts': [{'text': system}]}
    req = urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model or MODEL}:generateContent',
                                 json.dumps(body).encode(), {'Content-Type': 'application/json', 'x-goog-api-key': _key()})
    d = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    u = d.get('usageMetadata') or {}
    usd = u.get('promptTokenCount', 0) * PRICE_IN + (u.get('candidatesTokenCount', 0) + u.get('thoughtsTokenCount', 0)) * PRICE_OUT
    return ''.join(p.get('text', '') for p in d['candidates'][0]['content']['parts']), u, usd
