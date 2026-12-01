"""Verifikation mod VIRKELIGE serverdata (lokal jarvis.db, skrivebeskyttet): gemte beskeder og runtime.agentic_round_start.
Udskriver kun optælling, aldrig indhold. Kør: python real_data.py [sti til jarvis.db]"""
import sqlite3, json, sys, collections, os
db = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/.jarvis-v2/state/jarvis.db')
c = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
KODE = {'thinking': 'k', 'text': 's', 'tool_use': 't', 'tool_result': 'r'}
n = 0; med_rid = 0; adj = collections.Counter(); runder_uden_vaerktoej = 0; besked_med_taenk_efter_sidste = 0
for (cj,) in c.execute("select content_json from chat_messages where role='assistant' and content_json like '%tool_use%' order by rowid desc limit 2000"):
    try: bl = json.loads(cj)
    except Exception: continue
    if not isinstance(bl, list): continue
    n += 1
    seq = [KODE.get(b.get('type'), '?') for b in bl if isinstance(b, dict) and b.get('type') in KODE]
    med_rid += sum(1 for b in bl if isinstance(b, dict) and (b.get('round_id') or b.get('roundId')))
    s = ''.join(seq)
    # efter et tool_result: hvad kommer så? t = tvetydigt (ny runde eller parallelt kald?), k/s = tydelig rundegrænse
    for i, ch in enumerate(s[:-1]):
        if ch == 'r': adj[s[i + 1]] += 1
    if s.endswith('k') or s.endswith('ks'): besked_med_taenk_efter_sidste += 1
print(f'gemte beskeder med tool_use: {n} · blokke med round_id: {med_rid}')
tot = sum(adj.values())
print('hvad følger efter et tool_result:', {k: f'{v} ({100*v/tot:.0f} %)' for k, v in adj.most_common()}, '(t = tvetydigt: parallelt kald eller ny runde uden tænkning/tekst imellem)')
rows = c.execute("select payload_json from events where kind='runtime.agentic_round_start'").fetchall()
runs = collections.defaultdict(list)
for (p,) in rows:
    d = json.loads(p); runs[d.get('run_id')].append(d.get('round'))
bad = [r for r, v in runs.items() if v != list(range(1, len(v) + 1))]
print(f'runtime.agentic_round_start: {len(rows)} events i {len(runs)} runs · runs hvor round ikke er 1..N uden huller/gentagelser: {len(bad)}')
print('længste run:', max(len(v) for v in runs.values()), 'runder')
