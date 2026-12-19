#!/usr/bin/env bash
# Række 71: Orca-tale af OVERSKRIFTER og STATUS.
#
# Måler de to ting den fulde måling (proeve-71-orca-fuld.sh) ikke dækkede:
#   A) om Orca taler hver overskrift når brugeren navigerer mellem dem ('h' i browse-tilstand)
#   B) om Orca annoncerer status-linjen (?dyn=1) og fejlfladen (?fejl=1)
#
# Forudsætter orca, xdotool, openbox, Xvfb og conda-playwright.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
DESK="$REPO/apps/jarvis-desk"
PORT="${PORT:-5397}"
DISPLAY_NUM="${DISPLAY_NUM:-:97}"
CONDA_PY="${CONDA_PY:-/home/bs/miniconda3/envs/ai/bin/python3}"
SYS_PY="${SYS_PY:-/usr/bin/python3}"
WORK="$(mktemp -d /tmp/proeve-71-tale-XXXXXX)"
VITE_PID=""
cleanup() {
  [ -n "$VITE_PID" ] && kill "$VITE_PID" 2>/dev/null || true
}
trap cleanup EXIT

if curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$PORT/flade-katalog-proeve.html" 2>/dev/null; then
  echo "FEJL: port $PORT er allerede optaget — vælg en anden med PORT=…"
  exit 1
fi

X_SOCK="/tmp/.X11-unix/X${DISPLAY_NUM#:}"
if [ ! -e "$X_SOCK" ]; then
  Xvfb "$DISPLAY_NUM" -extension GLX -screen 0 1280x1024x24 >"$WORK/xvfb.log" 2>&1 &
  sleep 2
fi
[ -e "$X_SOCK" ] || { echo "FEJL: Xvfb startede ikke på $DISPLAY_NUM"; cat "$WORK/xvfb.log"; exit 1; }

( cd "$DESK" && exec ./node_modules/.bin/vite --port "$PORT" --host 127.0.0.1 ) >"$WORK/vite.log" 2>&1 &
VITE_PID=$!
code=""
for _ in $(seq 1 40); do
  code="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/flade-katalog-proeve.html" || true)"
  [ "$code" = "200" ] && break
  sleep 0.5
done
[ "$code" = "200" ] || { echo "FEJL: Vite svarede $code"; tail -5 "$WORK/vite.log"; exit 1; }

cat > "$WORK/driver.py" <<'PY'
"""Playwright-driver: A) 'h'-navigation mellem overskrifter, B) status/fejl-tale."""
import json, subprocess, sys, time
from playwright.sync_api import sync_playwright

base, work = sys.argv[1], sys.argv[2]
out = {}

def xdo(*args):
    return subprocess.run(['xdotool', *args], capture_output=True)

def wait_klar(page):
    page.wait_for_function("() => document.body.dataset.klar === '1'", timeout=60000)

with sync_playwright() as p:
    b = p.chromium.launch(headless=False, args=[
        '--no-sandbox', '--disable-dev-shm-usage', '--force-renderer-accessibility',
        '--disable-features=Translate,TranslateUI', '--lang=da-DK',
    ])
    page = b.new_page(viewport={'width': 1280, 'height': 900})

    # A) overskrifter: klik på tekst (browse-tilstand), Ctrl+Home, derefter 'h' 26 gange
    page.goto(base + '?alle=1')
    wait_klar(page)
    out['overskrifter'] = page.evaluate("""() => Array.from(document.querySelectorAll('h4')).map(h => (h.innerText||'').trim())""")
    xdo('search', '--name', 'Fladekatalog', 'windowactivate', '--sync')
    time.sleep(1.2)
    xdo('mousemove', '640', '500', 'click', '1')
    time.sleep(1.5)
    xdo('key', 'ctrl+Home')
    time.sleep(1.0)
    for _ in range(26):
        xdo('key', 'h')
        time.sleep(0.9)
    print('h x26 færdig', flush=True)

    # B) status-linjen (?dyn=1): opstår 3 s efter load
    page.goto(base + '?alle=1&dyn=1')
    wait_klar(page)
    time.sleep(6.0)
    out['dyn_status'] = page.evaluate("""() => Array.from(document.querySelectorAll('.flade-status')).map(e => ({
        text: (e.innerText||'').replace(/\\s+/g,' ').trim(), role: e.getAttribute('role'), live: e.getAttribute('aria-live')}))""")
    print('DYN:', len(out['dyn_status']), flush=True)

    # C) fejlfladen (?fejl=1) ved tryk på valgkort.
    # Maalt 19/12-2026: klik lige efter `wait_klar` gav INGEN tale — tale-regionerne
    # var ikke monteret og registreret i AT-SPI endnu. Vent paa dem, og giv Orca
    # tid til at skrive loggen faerdig (debug-filen er bufret).
    page.goto(base + '?alle=1&fejl=1')
    wait_klar(page)
    page.wait_for_function("() => document.querySelectorAll('.flade-tale').length >= 2", timeout=30000)
    time.sleep(2.5)
    page.click("section[data-type='choices'] button")
    time.sleep(6.0)
    out['fejl'] = page.evaluate("""() => Array.from(document.querySelectorAll('.native-handling-fejl')).map(e => ({
        text: (e.innerText||'').replace(/\\s+/g,' ').trim(), role: e.getAttribute('role')}))""")
    print('FEJL:', out['fejl'], flush=True)
    time.sleep(2)
    b.close()

json.dump(out, open(work + '/driver-resultat.json', 'w'), ensure_ascii=False, indent=1)
print('DRIVER færdig', flush=True)
PY

export DISPLAY="$DISPLAY_NUM" WORK PORT CONDA_PY
dbus-run-session -- bash -c '
  set -e
  openbox > "$WORK/openbox.log" 2>&1 &
  sleep 2
  orca --replace --no-setup --debug-file "$WORK/orca-debug.out" > "$WORK/orca-run.log" 2>&1 &
  ORCA_PID=$!
  sleep 5
  "$CONDA_PY" "$WORK/driver.py" "http://127.0.0.1:$PORT/flade-katalog-proeve.html" "$WORK" > "$WORK/driver.log" 2>&1 || true
  sleep 3
  kill -TERM "$ORCA_PID" 2>/dev/null || true
  sleep 2
' > "$WORK/dbus-run.log" 2>&1 || true

echo "=== driver.log ==="
cat "$WORK/driver.log" 2>/dev/null
echo "=== vurdering ==="
"$SYS_PY" - "$WORK" <<'PY'
import json, re, sys
work = sys.argv[1]
res = json.load(open(work + '/driver-resultat.json'))
tale = []
for line in open(work + '/orca-debug.out', errors='replace'):
    if 'SPEECH OUTPUT' in line:
        m = re.search(r"SPEECH OUTPUT: '(.*?)'(?:\s*\{|$)", line)
        if m:
            tale.append(m.group(1))
tekst = ' | '.join(tale)
print('Orca-tale-linjer:', len(tale))
ov = res.get('overskrifter', [])
talt = [h for h in ov if h and h.lower() in tekst.lower()]
print('overskrifter i DOM:', len(ov), '| talt af Orca:', len(talt))
for h in ov:
    print(f"  {'TALT ' if h and h.lower() in tekst.lower() else '    -'} {h!r}")
dyn = res.get('dyn_status') or []
if dyn:
    t = dyn[0]['text']
    print('status-linjer:', len(dyn), '| eksempel:', t[:70])
    print('status talt af Orca:', t.lower() in tekst.lower())
else:
    print('status-linjer: 0')
for f in res.get('fejl') or []:
    print('fejl-linje:', f['text'][:60], '| rolle:', f['role'], '| talt:', f['text'].lower() in tekst.lower())
PY
echo "=== artefakter: $WORK ==="
