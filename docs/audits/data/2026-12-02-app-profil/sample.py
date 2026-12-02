import os, sys, time, subprocess, json, re
HZ = os.sysconf('SC_CLK_TCK')
def pids():
    out = subprocess.run(['pgrep','-f','jarvis-desktop'],capture_output=True,text=True).stdout.split()
    res = {}
    for p in out:
        try:
            cmd = open(f'/proc/{p}/cmdline').read().replace('\0',' ')
        except Exception: continue
        t = re.search(r'--type=(\S+)', cmd)
        res[int(p)] = t.group(1) if t else 'main'
    return res
def snap(pid):
    d = {}
    try:
        for t in os.listdir(f'/proc/{pid}/task'):
            try:
                st = open(f'/proc/{pid}/task/{t}/stat').read()
                name = st[st.index('(')+1:st.rindex(')')]
                f = st[st.rindex(')')+2:].split()
                d[int(t)] = (name, int(f[11]) + int(f[12]))
            except Exception: pass
    except Exception: pass
    return d
dur = int(sys.argv[1]); step = 1.0
pp = pids(); prev = {p: snap(p) for p in pp}; t0 = time.time()
rows = []
while time.time() - t0 < dur:
    time.sleep(step)
    now = {p: snap(p) for p in pp}
    row = {'t': round(time.time()-t0,1)}
    for p, typ in pp.items():
        for tid, (name, ticks) in now[p].items():
            dt = ticks - prev[p].get(tid, (name, ticks))[1]
            if dt: row[f'{typ}:{p}:{name}'] = round(100*dt/HZ/step, 1)
    rows.append(row); prev = now
json.dump({'pids': pp, 'rows': rows}, open(sys.argv[2], 'w'))
