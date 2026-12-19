#!/usr/bin/env bash
# Række 71: faktisk skærmlæser-måling af fladekataloget.
#
# Starter Orca 50.3 i en dbus/X-session sammen med Chromium (med
# --force-renderer-accessibility), lader skærmlæseren tale siden og de
# kontroller Tab-rækkefølgen fører til, og læser Orcas egen tale fra dens
# debug-log (SPEECH OUTPUT-linjer).
#
# To python-installationer bruges, fordi playwright kun findes i conda-miljøet
# og pyatspi (AT-SPI) kun i system-python3.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
DESK="$REPO/apps/jarvis-desk"
PORT="${PORT:-5199}"
DISPLAY_NUM="${DISPLAY_NUM:-:99}"
CONDA_PY="${CONDA_PY:-/home/bs/miniconda3/envs/ai/bin/python3}"
SYS_PY="${SYS_PY:-/usr/bin/python3}"
WORK="$(mktemp -d /tmp/proeve-71-XXXXXX)"
VITE_PID=""
GO_TABS="$WORK/go-tabs"

cleanup() {
  [ -n "$VITE_PID" ] && kill "$VITE_PID" 2>/dev/null || true
  rm -f "$GO_TABS"
}
trap cleanup EXIT

pgrep -x Xvfb >/dev/null || (Xvfb "$DISPLAY_NUM" -screen 0 1280x900x24 >"$WORK/xvfb.log" 2>&1 & sleep 2)

( cd "$DESK" && exec ./node_modules/.bin/vite --port "$PORT" --host 127.0.0.1 ) >"$WORK/vite.log" 2>&1 &
VITE_PID=$!
for _ in $(seq 1 40); do
  code="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/flade-katalog-proeve.html" || true)"
  [ "$code" = "200" ] && break
  sleep 0.5
done
[ "$code" = "200" ] || { echo "FEJL: Vite svarede $code"; tail -5 "$WORK/vite.log"; exit 1; }

cat > "$WORK/open-page.py" <<'PY'
import os, sys, time
from playwright.sync_api import sync_playwright
url, go_file = sys.argv[1], sys.argv[2]
with sync_playwright() as p:
    b = p.chromium.launch(headless=False, args=[
        '--no-sandbox', '--disable-dev-shm-usage', '--force-renderer-accessibility',
        '--disable-features=Translate,TranslateUI', '--lang=da-DK',
    ])
    page = b.new_page(viewport={'width': 1280, 'height': 900})
    page.goto(url)
    page.wait_for_function("() => document.body.dataset.klar === '1'", timeout=60000)
    print('PAGE klar, sektioner:', page.locator('section[data-type]').count(), flush=True)
    for _ in range(120):
        if os.path.exists(go_file):
            break
        time.sleep(0.5)
    for i in range(16):
        page.keyboard.press('Tab')
        time.sleep(0.9)
        info = page.evaluate(
            "() => { const a = document.activeElement;"
            " const l = a.getAttribute('aria-label') || a.innerText || a.tagName;"
            " return a.tagName + ' | ' + String(l).replace(/\\s+/g,' ').slice(0,50) }")
        print(f'TAB {i+1}: {info}', flush=True)
    time.sleep(25)
    b.close()
PY

cat > "$WORK/atspi-walk.py" <<'PY'
import sys, time
import pyatspi

def wait_app(substr, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        for app in pyatspi.Registry.getDesktop(0):
            if app is not None and substr.lower() in (app.name or '').lower():
                return app
        time.sleep(1)
    return None

def walk(node, out):
    try:
        out.append((node.getRoleName(), node.name or ''))
        for child in node:
            walk(child, out)
    except Exception:
        pass

app = wait_app('chrom', 60)
if app is None:
    print('INGEN chromium-app'); sys.exit(1)
nodes = []
walk(app, nodes)
print('AT-SPI noder:', len(nodes))
for role, name in nodes:
    if role in ('button', 'page tab', 'slider', 'combo box', 'check box', 'page tab list'):
        print(f'  {role}: {name!r}')
PY

export DISPLAY="$DISPLAY_NUM"
export WORK PORT GO_TABS CONDA_PY SYS_PY

dbus-run-session -- bash -c '
  set -e
  openbox > "$WORK/openbox.log" 2>&1 &
  sleep 2
  orca --replace --no-setup --debug-file "$WORK/orca-debug.out" > "$WORK/orca-run.log" 2>&1 &
  sleep 5
  "$CONDA_PY" "$WORK/open-page.py" "http://127.0.0.1:$PORT/flade-katalog-proeve.html?alle=1" "$GO_TABS" > "$WORK/open-page.log" 2>&1 &
  sleep 16
  xdotool search --name "Fladekatalog" windowactivate --sync > /dev/null 2>&1 || true
  sleep 1
  xdotool mousemove 640 500 click 1
  sleep 1
  "$SYS_PY" "$WORK/atspi-walk.py" > "$WORK/atspi-walk.log" 2>&1 || true
  touch "$GO_TABS"
  sleep 45
' > "$WORK/dbus-run.log" 2>&1

echo "=== AT-SPI-træ (pyatspi) ==="
head -25 "$WORK/atspi-walk.log"

echo "=== Orcas tale ==="
grep -a "SPEECH OUTPUT" "$WORK/orca-debug.out" 2>/dev/null | sed 's/ {.*//' | tail -40
echo "tale-linjer: $(grep -ac 'SPEECH OUTPUT' "$WORK/orca-debug.out" 2>/dev/null || echo 0)"

FEJL=0
grep -aq "SPEECH OUTPUT: 'Ja'" "$WORK/orca-debug.out" || { echo "FEJL: Orca talte ikke 'Ja'"; FEJL=1; }
grep -aq "SPEECH OUTPUT: 'Nej'" "$WORK/orca-debug.out" || { echo "FEJL: Orca talte ikke 'Nej'"; FEJL=1; }
grep -aqE "SPEECH OUTPUT: '(Timer|Antal|Effekt)'" "$WORK/orca-debug.out" || { echo "FEJL: Orca talte ingen slider"; FEJL=1; }
grep -aq "page tab: 'Faner'\|page tab list: 'Faner'" "$WORK/atspi-walk.log" || { echo "FEJL: fanelisten 'Faner' findes ikke i AT-SPI-træet"; FEJL=1; }
grep -aq "button: 'Ja'" "$WORK/atspi-walk.log" || { echo "FEJL: knappen 'Ja' findes ikke i AT-SPI-træet"; FEJL=1; }

echo "=== artefakter: $WORK ==="
[ "$FEJL" = "0" ] && echo "PROEVE 71: OK" || { echo "PROEVE 71: FEJLET"; exit 1; }
