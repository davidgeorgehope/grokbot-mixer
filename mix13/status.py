#!/usr/bin/env python3
"""Mix 13 STATUS.json helper (atomic, flock'd).
usage: status.py init | set <stage> <state> [job] [note] | get <stage> | note <key> <value> | show"""
import json, os, sys, time, fcntl
P = '/workspace/mixes/deliver/13/STATUS.json'
STAGES = ['tracklist', 'fetch', 'search', 'render', 'tests', 'deliver_audio', 'visuals', 'youtube', 'backup']
now = lambda: time.strftime('%Y-%m-%dT%H:%M:%S%z')
def load():
    if os.path.exists(P):
        return json.load(open(P))
    return dict(mix=13, title='DJ Grok Bot - Mix 13', created=now(), chain='/workspace/mixes/jobs/mix13_chain.sh',
                stages={s: dict(state='pending', job=None, started=None, finished=None, note='') for s in STAGES}, notes={})
def save(d):
    d['updated'] = now(); tmp = P + '.tmp'; json.dump(d, open(tmp, 'w'), indent=1); os.replace(tmp, P)
os.makedirs(os.path.dirname(P), exist_ok=True)
with open(P + '.lock', 'w') as L:
    fcntl.flock(L, fcntl.LOCK_EX)
    d = load(); a = sys.argv[1:]
    if a[0] == 'init':
        save(d)
    elif a[0] == 'set':
        st = d['stages'][a[1]]; st['state'] = a[2]
        if len(a) > 3 and a[3]: st['job'] = a[3]
        if len(a) > 4: st['note'] = a[4]
        if a[2] == 'running': st['started'] = now(); st['finished'] = None
        if a[2] in ('done', 'failed', 'skipped'): st['finished'] = now()
        save(d)
    elif a[0] == 'get':
        print(d['stages'][a[1]]['state'])
    elif a[0] == 'note':
        d['notes'][a[1]] = a[2]; save(d)
    elif a[0] == 'show':
        print(json.dumps(d, indent=1))
