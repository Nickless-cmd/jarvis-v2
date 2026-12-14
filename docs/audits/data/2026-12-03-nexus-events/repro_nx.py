"""Reproduces the three findings in GPT's review of 188587ae8 (run from anywhere; prints before/after numbers).

Measured 3/12-2026 on the earlier shape: temp file 0644, 37 queued against a limit of 30, 148 deliveries of 37 events.
After the fix: temp 0600, exactly 30 queued, 30 deliveries and 0 duplicates.
"""
import base64, json, multiprocessing as mp, os, socket, stat, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))  # repo root
tmp = tempfile.mkdtemp(prefix="nxrepro-")
from core.runtime import state_store
state_store._STATE_DIR = __import__("pathlib").Path(tmp)
from core.services import nexus_collaboration as nx
from core.services.nexus_events import emit, outbox, subscriptions, callback_guard
KEY = "whsec" + "_" + base64.b64encode(bytes(range(32))).decode()  # pragma: allowlist secret  (a throwaway test key)
PUBLIC = lambda h, p, type=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("52.6.94.121", p))]
def ok_post(t, h, b): 
    j = json.loads(b); return 200, json.dumps({"challenge": j.get("challenge")}).encode()
m = nx.resolve_external("external:chatgpt")
subscriptions.subscribe(m, {"name": "nexus.message.created", "arguments": {}, "delivery": {"mode": "webhook", "url": "https://hooks.example.com/cb", "secret": KEY}, "ttlMs": 3600000}, post=ok_post, resolver=PUBLIC)

print("=== 1. filrettigheder under atomisk skrivning ===")
modes = []
real_replace = os.replace
def spy(src, dst):
    modes.append((os.path.basename(str(src))[-30:], oct(stat.S_IMODE(os.stat(src).st_mode)))); return real_replace(src, dst)
os.replace = spy; os.umask(0o022)
subscriptions._save(subscriptions._load()); os.replace = real_replace
print("temp-fil lige før os.replace:", modes[-1], "| endelig fil:", oct(stat.S_IMODE(os.stat(os.path.join(tmp, 'nexus_event_subscriptions.json')).st_mode)))
print("state-mappe:", oct(stat.S_IMODE(os.stat(tmp).st_mode)))
sd = os.path.expanduser("~/.jarvis-v2/state"); print("rigtig state-mappe (denne maskine):", oct(stat.S_IMODE(os.stat(sd).st_mode)) if os.path.exists(sd) else "findes ikke her")

print("=== 2. rate-limit under samtidige processer (graense 30, 8 processer x 10 emissions = 80) ===")
def worker(i):
    for j in range(10):
        emit.emit("nexus.message.created", "external:chatgpt", {"message_id": f"m{i}-{j}", "thread_id": "t", "message_type": "q", "priority": "low", "sender_principal": "jarvis", "correlation_id": "c", "created_at": "x"}, dedupe_key=f"k{i}-{j}")
ps = [mp.Process(target=worker, args=(i,)) for i in range(8)]
[p.start() for p in ps]; [p.join() for p in ps]
print("queued i outbox:", len(outbox._load()), "(graense", emit.RATE_LIMIT, ")")

print("=== 3. samtidige dispatchere: dubletter ===")
log = os.path.join(tmp, "delivered.log")
def counting_post(t, h, b):
    time.sleep(0.05)
    with open(log, "a") as f: f.write(h["webhook-id"] + "\n")
    return 200, b""
def disp(i): outbox.dispatch_due(post=counting_post, resolver=PUBLIC, limit=100)
ps = [mp.Process(target=disp, args=(i,)) for i in range(4)]
[p.start() for p in ps]; [p.join() for p in ps]
ids = open(log).read().split()
print("leverancer:", len(ids), "| unikke events:", len(set(ids)), "| dubletter:", len(ids) - len(set(ids)))
