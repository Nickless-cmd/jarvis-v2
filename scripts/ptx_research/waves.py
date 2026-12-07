#!/usr/bin/env python3
"""Barrier-group eligibility for bash: how much would read-only bash change parallelism?

Run on the Jarvis host (CT105). Uses the `mutating` flag that `tool.completed` already carries (set by
`shell_command_is_mutating`, which is conservative: unknown commands are mutating). A call is "safe" if its tool is
on the existing allow-list, or it is `bash` classified read-only. Unknown / missing classification stays exclusive.
Reports (a) rounds that are fully parallel today, (b) rounds that would be fully parallel with read-only bash allowed,
(c) the share of calls that overlap under DSH-style barrier groups (consecutive safe calls overlap, an exclusive call
is a barrier). Measures ELIGIBILITY only: it does not model shared shell state, cwd or file conflicts (README section 5).
"""
sys.path.insert(0,"/media/projects/jarvis-v2")
from core.services.tool_concurrency import _PARALLEL_SAFE
db=sqlite3.connect("file:/home/bs/.jarvis-v2/state/jarvis.db?mode=ro",uri=True)
L="-7 days"; S="strftime('%Y-%m-%dT%H:%M:%S','now',?)"
rs={}
for ts,pj in db.execute(f"select created_at,payload_json from events where kind='runtime.agentic_round_start' and created_at>={S}",(L,)):
    p=json.loads(pj); rs.setdefault(p['run_id'],[]).append((ts,p['round']))
tl=collections.defaultdict(list)
for ts,pj in db.execute(f"select created_at,payload_json from events where kind='tool.completed' and created_at>={S}",(L,)):
    try:p=json.loads(pj)
    except ValueError:  # unparseable payload carries no tool name — nothing to assign to a round
        continue
    r=p.get('run_id') or p.get('_runtime_turn_id')
    if r and p.get('tool'): tl[r].append((ts,p['tool'],p.get('mutating')))
def safe(name,mut):
    if name in _PARALLEL_SAFE: return True
    return name=='bash' and mut is False       # classifier says read-only; unknown/None stays exclusive
multi=0; cur_ok=0; new_ok=0; calls_m=0; calls_overlap=0; groups=collections.Counter()
for rid,rounds in rs.items():
    st=sorted(rounds); times=[t for t,_ in st]; per=collections.defaultdict(list)
    for ts,n,m in tl.get(rid,[]):
        i=bisect.bisect_right(times,ts)-1
        if i>=0: per[st[i][1]].append((ts,n,m))
    for r,cs in per.items():
        if len(cs)<2: continue
        cs.sort(); multi+=1; calls_m+=len(cs)
        if all(n in _PARALLEL_SAFE for _,n,_ in cs): cur_ok+=1
        flags=[safe(n,m) for _,n,m in cs]
        if all(flags): new_ok+=1
        # barrier groups: consecutive safe calls overlap; an exclusive call is its own group
        i=0
        while i<len(flags):
            if flags[i]:
                j=i
                while j<len(flags) and flags[j]: j+=1
                groups[j-i]+=1
                if j-i>=2: calls_overlap+=j-i
                i=j
            else: groups[1]+=0; i+=1
print("multi-call rounds:",multi,"calls in them:",calls_m)
print("fully parallel today (allowlist, all-or-nothing):",cur_ok,f"{100*cur_ok/multi:.1f}%")
print("fully parallel with read-only bash allowed:",new_ok,f"{100*new_ok/multi:.1f}%")
print("calls that would overlap under barrier groups:",calls_overlap,f"{100*calls_overlap/calls_m:.1f}% of calls in multi-call rounds")
