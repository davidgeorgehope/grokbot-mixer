#!/usr/bin/env python3
"""JOINT_LEN_QUOTA (n1129, flag, off by default): per-mix blend-length quota for the joint picker.

Blend length is mostly a DJ habit and cannot be predicted per pair from the tracks (DROP_BLEND_2026-11-27.md), so the joint
model's own picks drift to one length (93-96% 8-bar on dev-27 / fresh). Instead of a per-pair guess, the planner fixes the MIX's
length shares at the pro rate and lets the model decide WHICH blends get which length: Hungarian assignment over slots that
cuts the summed model-score loss (best triple in the assigned length vs the pair's own top). Inside its length the model's
own ranking + the hard-check veto chain apply unchanged (joint_picker.decide_live). Nothing about style is hand-coded; the rate
is the measured pro share (DJ-balanced, dev rows only), stored in joint_pack/len_quota.json.

  joint_len_quota.py target                      -> refit joint_pack/len_quota.json from dev pro overlaps (DJ-balanced)
  joint_len_quota.py assign <dump.jsonl> <mixmap.json> <out_map.json>
      dump: JOINT_LEN_DUMP lines from a JOINT_PICKER=1 picks pass; mixmap: {pair_key: mix_id}. Writes {pair_key: X}.
Use: JOINT_PICKER=1 JOINT_LEN_QUOTA=1 JOINT_LEN_MAP=<out_map.json>. Rollback: unset, or JOINT_LEN_QUOTA_OFF=1."""
import json, os, sys, collections
import numpy as np
H = os.path.dirname(os.path.abspath(__file__))
TGT_P = os.path.join(H, 'joint_pack', 'len_quota.json')
B = lambda x: 8 if x <= 11 else 16 if x <= 23 else 32


def target():
    return {int(k): float(v) for k, v in json.load(open(TGT_P))['share'].items()}


def quotas(n, tgt):
    raw = {c: tgt[c] * n for c in tgt}; q = {c: int(np.floor(raw[c])) for c in raw}
    for c in sorted(raw, key=lambda c: raw[c] - q[c], reverse=True)[: n - sum(q.values())]:
        q[c] += 1
    return q


def assign_mix(entries, tgt=None):
    """entries: [{key, top, best: {X: {score}}}] for ONE mix -> {key: X}"""
    from scipy.optimize import linear_sum_assignment
    tgt = tgt or target(); n = len(entries); q = quotas(n, tgt)
    slots = [c for c in sorted(q) for _ in range(q[c])]
    M = np.zeros((n, n))
    for i, e in enumerate(entries):
        bb = {}
        for x, v in e['best'].items():
            c = B(int(x)); bb[c] = max(bb.get(c, -1e9), v['score'])
        for k, c in enumerate(slots):
            M[i, k] = e['top'] - bb.get(c, -1e6)   # a length with no legal triple is effectively forbidden
    ri, ci = linear_sum_assignment(M)
    return {entries[i]['key']: int(slots[k]) for i, k in zip(ri, ci)}


def cmd_target():
    sys.path.insert(0, os.path.join(H, 'joint_work'))
    meta = json.load(open(os.path.join(H, 'joint_work', 'meta.json')))
    dev = [m for m in meta if m['set'] == 'dev' and m['pro'][2]]
    n = collections.Counter(m['dj'] for m in dev); t = collections.Counter()
    for m in dev:
        t[B(m['pro'][2])] += 1 / n[m['dj']]
    s = sum(t.values()); share = {str(c): round(t[c] / s, 4) for c in (8, 16, 32)}
    json.dump(dict(share=share, n_dev=len(dev), n_dj=len(n), how='DJ-balanced pro overlap buckets (<=11 -> 8, <=23 -> 16, else 32), dev rows only',
                   written='n1129'), open(TGT_P, 'w'), indent=1)
    print(share)


def cmd_assign(dump, mixmap, out):
    mm = json.load(open(mixmap)); last = {}
    for l in open(dump):
        e = json.loads(l); last[e['key']] = e   # last line per pair wins (render-verify reruns repeat the same decision)
    missing = [k for k in mm if k not in last]
    if missing:
        raise SystemExit(f'no dump for {len(missing)} pairs: {missing[:5]}')
    by = collections.defaultdict(list)
    for k, mix in mm.items():
        by[mix].append(last[k])
    res = {}
    for mix, es in sorted(by.items()):
        res.update(assign_mix(es))
    json.dump(res, open(out, 'w'), indent=1)
    print('assigned', len(res), dict(collections.Counter(res.values())))


if __name__ == '__main__':
    if sys.argv[1] == 'target':
        cmd_target()
    elif sys.argv[1] == 'assign':
        cmd_assign(*sys.argv[2:5])
