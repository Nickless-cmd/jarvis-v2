#!/usr/bin/env bash
# Række 71: kontrolleret måling af FEJLFLADENS tale i Orca.
#
# Den fulde måling (proeve-71-orca-tale.sh) klikkede valgkortet umiddelbart
# efter `wait_klar` og lukkede browseren 4 s senere. Loggen viste at Orca nåede
# `SPEECH PRESENTER: Adjusting 'kunne ikke sende'` — og derefter sluttede filen
# midt i blokken. Målingen var derfor utæt: enten blev beskeden ikke talt, eller
# også blev den talt efter vi var holdt op med at kigge.
#
# Denne kørsel venter på at BEGGE tale-regioner er monteret og registreret,
# tager et frisk log-offset, aktiverer valgkortet med tastatur (Enter) og
# poller Orcas SPEECH OUTPUT i op til 20 s. Orca får derefter tid til at
# skrive færdigt før den afsluttes.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
DESK="$REPO/apps/jarvis-desk"
PORT="${PORT:-5398}"
DISPLAY_NUM="${DISPLAY_NUM:-:98}"
CONDA_PY="${CONDA_PY:-/home/bs/miniconda3/envs/ai/bin/python3}"
SYS_PY="${SYS_PY:-/usr/bin/python3}"
WORK="$(mktemp -d /tmp/proeve-71-fejl-XXXXXX)"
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
"""Kontrolleret fejlmåling: vent på tale-regionerne, frisk offset, tastatur, poll."""
import json, os, subprocess, sys, time
from playwright.sync_api import sync_playwright

base, work = sys.argv[1], sys.argv[2]
log = os.path.join(work, 'orca-debug.out')
out = {}

def xdo(*args):
    return subprocess.run(['xdotool', *args], capture_output=True)

def wait_klar(page):
    page.wait_for_function("() => document.body.dataset.klar === '1'", timeout=60000)

def tale_linjer_efter(offset):
    try:
        with open(log, 'rb') as f:
            f.seek(offset)
            data = f.read().decode('utf-8', 'replace')
    except FileNotFoundError:
        return []
    return [l.rstrip() for l in data.splitlines() if 'SPEECH OUTPUT' in l]

with sync_playwright() as p:
    b = p.chromium.launch(headless=False, args=[
        '--no-sandbox', '--disable-dev-shm-usage', '--force-renderer-accessibility',
        '--disable-features=Translate,TranslateUI', '--lang=da-DK',
    ])
    page = b.new_page(viewport={'width': 1280, 'height': 900})
    page.goto(base + '?alle=1&fejl=1')
    wait_klar(page)
    page.wait_for_function("() => document.querySelectorAll('.flade-tale').length >= 2", timeout=30000)
    out['tale_regioner'] = page.evaluate("""() => Array.from(document.querySelectorAll('.flade-tale')).map(e => ({
        live: e.getAttribute('aria-live'), atomic: e.getAttribute('aria-atomic'),
        tekst: (e.innerText || '').trim()}))""")
    print('tale-regioner:', out['tale_regioner'], flush=True)
    time.sleep(2.5)

    xdo('search', '--name', 'Fladekatalog', 'windowactivate', '--sync')
    time.sleep(1.0)
    xdo('mousemove', '640', '500', 'click', '1')
    time.sleep(1.0)

    offset = os.path.getsize(log)
    knap = page.locator("section[data-type='choices'] button").first
    knap.focus()
    time.sleep(0.5)
    xdo('key', 'Return')
    time.sleep(1.0)

    out['fejl'] = page.evaluate("""() => Array.from(document.querySelectorAll('.native-handling-fejl')).map(e => ({
        text: (e.innerText || '').replace(/\\s+/g, ' ').trim()}))""")
    print('FEJL:', out['fejl'], flush=True)

    t0 = time.time()
    fundet = []
    while time.time() - t0 < 20:
        fundet = tale_linjer_efter(offset)
        if any('kunne ikke sende' in l for l in fundet):
            break
        time.sleep(0.5)
    out['tale_efter_klik'] = fundet[-30:]
    out['tale_fundet'] = any('kunne ikke sende' in l for l in fundet)
    out['sekunder'] = round(time.time() - t0, 1)
    print('TALE FUNDET:', out['tale_fundet'], 'efter', out['sekunder'], 's', flush=True)
    time.sleep(3)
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
echo "=== driver-resultat.json ==="
cat "$WORK/driver-resultat.json" 2>/dev/null || echo "(ingen)"
echo "=== SPEECH OUTPUT-linjer med fejlteksten ==="
grep -a 'SPEECH OUTPUT' "$WORK/orca-debug.out" 2>/dev/null | grep -a -i 'kunne ikke sende' || echo "(ingen)"
echo "=== LIVE REGION-blokke ==="
grep -a -c 'PRESENT LIVE REGION MESSAGE' "$WORK/orca-debug.out" 2>/dev/null || echo 0
echo "=== artefakter: $WORK ==="
