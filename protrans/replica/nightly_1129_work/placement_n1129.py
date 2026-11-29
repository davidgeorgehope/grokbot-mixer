"""placement comparison: where the pro exited/cued vs each engine (bars, section, mix time) on tonight's fresh pairs + dev-27"""
import json, os, sys
H = '/workspace/mixes/protrans/replica'; sys.path.insert(0, H)
sys.path.insert(0, os.path.join(H, 'prefs_1127'))
import joint_picker as J
FEAT = '/workspace/mixes/protrans/corpus_v2/features'
acc = {json.loads(l)['id']: json.loads(l) for l in open('/workspace/mixes/protrans/corpus_v2/accepted.jsonl')}
cmp_ = json.load(open(os.path.join(H, 'nightly_1129_work', 'cmp_all.json')))['per_pair']
def sec(s, b): return J._sec(s, int(b))
def mmss(t): return f'{int(t // 60)}:{int(t % 60):02d}'
lines = []; agg = {}
for SET in ('fresh', 'dev27'):
    labs = list(cmp_[SET]); ids = sorted(set.intersection(*[set(cmp_[SET][l]) for l in labs]))
    lines.append(f'\n## {SET}\n\n| pair | mix time | pro: A leaves from bar (section, bars left) / B cue (section) / len | ' + ' | '.join(labs) + ' |\n|---|---|---|' + '---|' * len(labs))
    for i in ids:
        f = json.load(open(os.path.join(FEAT, i + '.json'))); sa, sb = f['track_a']['sections'], f['track_b']['sections']; pd = f['pro_decision']
        na = int(sa.get('music_end') or sa['n_bars']); po = pd['outgoing_exit_bar']; pi = pd['incoming_cue_bar']; ov = f.get('overlap_bars') or 0
        t = acc.get(i, {}).get('t_b')
        cells = []
        for l in labs:
            w = cmp_[SET][l][i]['win']; X = int(w[4]); e0 = int(w[1]) - X
            cells.append(f"{e0} ({sec(sa, e0)}, {na - e0} left) / {int(w[3])} ({sec(sb, w[3])}) / {X}")
            a = agg.setdefault((SET, l), dict(n=0, leave_mid=0, exit_late=0)); a['n'] += 1; a['leave_mid'] += int(na - e0 > 32); a['exit_late'] += int(e0 - po > 16)
        p = agg.setdefault((SET, 'pro'), dict(n=0, leave_mid=0)); p['n'] += 1; p['leave_mid'] += int(na - po > 32)
        lines.append(f"| {i.split('_')[0]}…{i[-4:]} | {mmss(t) if t else '-'} | {po:.0f} ({sec(sa, po)}, {na - po:.0f} left) / {pi:.0f} ({sec(sb, pi)}) / {ov:.0f} | " + ' | '.join(cells) + ' |')
lines.append('\n## share of blends that start more than 32 bars before the outgoing track ends ("leave mid-track"), and exits more than 16 bars later than the pro\n')
for (SET, l), a in agg.items():
    lines.append(f"- {SET} {l}: leave mid-track {a['leave_mid']}/{a['n']}" + (f", exit >16 bars after pro {a['exit_late']}/{a['n']}" if 'exit_late' in a else ''))
open(os.path.join(H, 'nightly_1129_work', 'placement_n1129.md'), 'w').write('\n'.join(lines) + '\n')
print('\n'.join(lines))
