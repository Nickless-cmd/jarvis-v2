#!/usr/bin/env bash
# Række 71 (fuld): Orca-måling af ALLE 22 katalogtyper, piletast mellem faner og
# dynamiske status-/fejlmeddelelser — med ægte skærmlæseroutput.
#
# Bygger på proeve-71-orca-atspi.sh (samme Xvfb/dbus/openbox/Orca-opsætning) og måler
# de tre ting den første måling ikke dækkede:
#   A) læserækkefølge for alle 22 katalogtyper (AT-SPI-træet + Orcas tale)
#   B) piletast-navigation mellem faner (aria-selected + Orca-tale)
#   C) dynamiske meddelelser: status-linjen (?dyn=1) og fejlfladen (?fejl=1)
#
# Forudsætter orca, xdotool, openbox, Xvfb, python3-pyatspi og conda-playwright.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
DESK="$REPO/apps/jarvis-desk"
PORT="${PORT:-5399}"
DISPLAY_NUM="${DISPLAY_NUM:-:98}"
CONDA_PY="${CONDA_PY:-/home/bs/miniconda3/envs/ai/bin/python3}"
SYS_PY="${SYS_PY:-/usr/bin/python3}"
WORK="$(mktemp -d /tmp/proeve-71-fuld-XXXXXX)"
VITE_PID=""
KLAR="$WORK/klar"
GO="$WORK/go"

cleanup() {
  [ -n "$VITE_PID" ] && kill "$VITE_PID" 2>/dev/null || true
}
trap cleanup EXIT

# En optaget port giver et 200-svar fra en FREMMED vite — og så måler vi det forkerte træ.
if curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$PORT/flade-katalog-proeve.html" 2>/dev/null; then
  echo "FEJL: port $PORT er allerede optaget — vælg en anden med PORT=…"
  exit 1
fi

# X-socket i stedet for pgrep: «pgrep -f 'Xvfb :98'» matcher scriptets EGEN kommandolinje
# og ville melde at displayet kørte mens det ikke gjorde (målt 19/12-2026).
X_SOCK="/tmp/.X11-unix/X${DISPLAY_NUM#:}"
if [ ! -e "$X_SOCK" ]; then
  # `-extension GLX`: uden det segfaulter Xvfb i nvidia-EGL/swrast her i containeren
  # (målt 19/12-2026) — det virkende proeve-71-orca-atspi.sh har samme flag.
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
"""Playwright-driver: måler A) læserækkefølge, B) piletast mellem faner, C) dynamiske meddelelser."""
import json, os, subprocess, sys, time
from playwright.sync_api import sync_playwright

base, work, klar_file, go_file = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
out = {}

def wait_klar(page):
    page.wait_for_function("() => document.body.dataset.klar === '1'", timeout=60000)

def sections(page):
    return page.evaluate("""() => Array.from(document.querySelectorAll('section[data-type]')).map(s => {
        const al = s.getAttribute('aria-label') || (s.querySelector('[aria-label]') && s.querySelector('[aria-label]').getAttribute('aria-label')) || '';
        return { type: s.dataset.type, aria: al, text: (s.innerText || '').replace(/\\s+/g, ' ').slice(0, 140) };
    })""")

def xdo(*args):
    return subprocess.run(['xdotool', *args], capture_output=True)

with sync_playwright() as p:
    b = p.chromium.launch(headless=False, args=[
        '--no-sandbox', '--disable-dev-shm-usage', '--force-renderer-accessibility',
        '--disable-features=Translate,TranslateUI', '--lang=da-DK',
    ])
    page = b.new_page(viewport={'width': 1280, 'height': 900})

    # --- A) læsetilstand: alle 22 typer ---
    page.goto(base + '?alle=1')
    wait_klar(page)
    out['fase1'] = sections(page)
    print('FASE1 klar, sektioner:', len(out['fase1']), flush=True)
    open(klar_file, 'w').write('1')
    for _ in range(240):
        if os.path.exists(go_file):
            break
        time.sleep(0.5)

    # Orca skal have fokus i dokumentet: xdotool aktiverer vinduet og klikker i siden
    # (samme opskrift som proeve-71-orca-atspi.sh, som gav 85 tale-linjer).
    xdo('search', '--name', 'Fladekatalog', 'windowactivate', '--sync')
    time.sleep(1.2)
    xdo('mousemove', '640', '500', 'click', '1')
    time.sleep(1.2)

    # Tab-rækkefølgen: Orca taler hvert fokuseret element.
    tab_log = []
    for _ in range(24):
        page.keyboard.press('Tab')
        time.sleep(0.8)
        tab_log.append(page.evaluate("""() => { const a = document.activeElement;
            const l = a.getAttribute('aria-label') || a.innerText || a.value || a.tagName;
            return a.tagName + ' | ' + String(l).replace(/\\s+/g, ' ').slice(0, 50) }"""))
    out['tab'] = tab_log
    print('TAB-række:', len(tab_log), flush=True)

    # Say All (Orcas KP_Enter): læser hele dokumentet fra toppen — samme vej som en bruger.
    # Ned-pil gennem 80 linjer gav kun 2 af 22 overskrifter (målt 19/12-2026).
    xdo('key', 'ctrl+Home')
    time.sleep(1.0)
    xdo('key', 'KP_Enter')
    time.sleep(45)
    # H = næste overskrift i browse mode — Orca taler hver af de 25 headings.
    xdo('key', 'ctrl+Home')
    time.sleep(0.8)
    for _ in range(26):
        xdo('key', 'h')
        time.sleep(0.7)

    # B) piletast mellem faner
    page.evaluate("""() => { const t = document.querySelector('[role=tab]'); if (t) t.focus(); }""")
    time.sleep(0.5)
    def tabs_state():
        return page.evaluate("""() => Array.from(document.querySelectorAll('[role=tab]')).map(t => ({
            label: (t.innerText || '').replace(/\\s+/g, ' ').trim(),
            sel: t.getAttribute('aria-selected'),
            fokus: document.activeElement === t,
        }))""")
    out['fane_foer'] = tabs_state()
    page.keyboard.press('ArrowRight')
    time.sleep(1.0)
    out['fane_efter'] = tabs_state()
    out['fane_panel'] = page.evaluate("""() => {
        const sel = document.querySelector('[role=tab][aria-selected=true]');
        const p = sel && sel.getAttribute('aria-controls');
        const panel = p ? document.getElementById(p) : null;
        return panel ? (panel.innerText || '').replace(/\\s+/g, ' ').slice(0, 120) : null;
    }""")

    # C1) dynamisk statusmeddelelse (?dyn=1): linjen opstår 3 s efter load.
    page.goto(base + '?alle=1&dyn=1')
    wait_klar(page)
    time.sleep(5.0)
    out['dyn_status'] = page.evaluate("""() => Array.from(document.querySelectorAll('.flade-status')).map(e => ({
        text: (e.innerText || '').replace(/\\s+/g, ' ').trim(),
        role: e.getAttribute('role'), live: e.getAttribute('aria-live'),
    }))""")
    print('DYN status-linjer:', len(out['dyn_status']), flush=True)

    # C2) fejlflade ved tryk på et valgkort (?fejl=1)
    page.goto(base + '?alle=1&fejl=1')
    wait_klar(page)
    page.click("section[data-type='choices'] button")
    time.sleep(1.0)
    out['fejl'] = page.evaluate("""() => Array.from(document.querySelectorAll('.native-handling-fejl')).map(e => ({
        text: (e.innerText || '').replace(/\\s+/g, ' ').trim(), role: e.getAttribute('role'),
    }))""")
    out['prompts'] = page.evaluate("() => window.__prompts")
    print('FEJL-linjer:', out['fejl'], flush=True)
    time.sleep(3)

    b.close()

json.dump(out, open(work + '/driver-resultat.json', 'w'), ensure_ascii=False, indent=1)
print('DRIVER færdig', flush=True)
PY

cat > "$WORK/atspi-walk.py" <<'PY'
"""Dump af Chromiums AT-SPI-træ: én linje pr. node, 'rolle|navn'."""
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
        out.append((node.getRoleName(), (node.name or '').replace('\n', ' ').strip()))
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
    print(f'{role}|{name}')
PY

cat > "$WORK/vurder.py" <<'PY'
"""Vurdering: læser driver-resultat.json, AT-SPI-dumpet og Orcas debug-log."""
import json, re, sys

work = sys.argv[1]
res = json.load(open(work + '/driver-resultat.json'))
atspi = []
for line in open(work + '/atspi-walk.log', errors='replace'):
    if '|' in line:
        role, _, name = line.partition('|')
        atspi.append((role.strip(), name.strip()))

# Orca-linjer har `{'established': …}` efter talen — regex'en må ikke kræve slutning.
orca_tale = []
try:
    for line in open(work + '/orca-debug.out', errors='replace'):
        if 'SPEECH OUTPUT' in line:
            m = re.search(r"SPEECH OUTPUT: '(.*?)'(?:\s*\{|$)", line)
            orca_tale.append(m.group(1) if m else line.strip())
except FileNotFoundError:
    pass

fase1 = res.get('fase1', [])
atspi_names = [n for _, n in atspi]
atspi_tekst = ' | '.join(atspi_names)
tale_tekst = ' | '.join(orca_tale)

print('=== A) læserækkefølge, alle 22 katalogtyper ===')
print('sektioner i DOM:', len(fase1), '| AT-SPI-noder:', len(atspi), '| Orca-tale-linjer:', len(orca_tale))
pos = []
for s in fase1:
    navn = (s.get('aria') or '').strip()
    # Landmark-noden er sektionens egen a11y-repræsentation (rolle 'landmark', navn = aria-label).
    i_atspi = next((i for i, (role, n) in enumerate(atspi) if role == 'landmark' and n.lower() == navn.lower()), None)
    i_tale = 1 if (navn and navn.lower() in tale_tekst.lower()) else 0
    pos.append((s['type'], navn, i_atspi, i_tale))
    print(f"  {s['type']:<16} navn={navn!r:<14} landmark-pos={i_atspi}  talt={bool(i_tale)}")
i_med = [p[2] for p in pos if p[2] is not None]
print('  i AT-SPI (landmark):', len(i_med), 'af', len(fase1), '| i rækkefølge:', i_med == sorted(i_med))
print('  talt af Orca:', sum(p[3] for p in pos), 'af', len(fase1))
print('  TAB-række (fokus):', res.get('tab', [])[:6], '…')

print('=== B) piletast mellem faner ===')
print('  før:  ', res.get('fane_foer'))
print('  efter:', res.get('fane_efter'))
print('  panel:', res.get('fane_panel'))
foer_sel = [t['sel'] for t in res.get('fane_foer', [])]
efter_sel = [t['sel'] for t in res.get('fane_efter', [])]
print('  aria-selected flyttet:', foer_sel != efter_sel)

print('=== C) dynamiske meddelelser ===')
dyn = res.get('dyn_status', [])
print('  status-linjer:', len(dyn), '| eksempel:', dyn[0] if dyn else None)
print('  status-tekst i AT-SPI:', any(dyn and dyn[0]['text'][:30] in n for _, n in atspi))
print('  status-tekst talt:', bool(dyn) and dyn[0]['text'][:25].lower() in tale_tekst.lower())
print('  fejl-linjer:', res.get('fejl'))
print('  fejl-tekst i AT-SPI:', any(f['text'] in n for f in res.get('fejl', []) for _, n in atspi))
print('  fejl-tekst talt:', any(f['text'].lower() in tale_tekst.lower() for f in res.get('fejl', [])))
print('  prompts:', res.get('prompts'))
print('=== sidste 25 Orca-tale-linjer ===')
for t in orca_tale[-25:]:
    print('  ', t[:110])
PY

export DISPLAY="$DISPLAY_NUM"
export WORK PORT KLAR GO CONDA_PY SYS_PY

dbus-run-session -- bash -c '
  set -e
  openbox > "$WORK/openbox.log" 2>&1 &
  sleep 2
  orca --replace --no-setup --debug-file "$WORK/orca-debug.out" > "$WORK/orca-run.log" 2>&1 &
  sleep 5
  "$CONDA_PY" "$WORK/driver.py" "http://127.0.0.1:$PORT/flade-katalog-proeve.html" "$WORK" "$KLAR" "$GO" > "$WORK/driver.log" 2>&1 &
  DRIVER=$!
  for _ in $(seq 1 180); do [ -f "$KLAR" ] && break; sleep 0.5; done
  if [ -f "$KLAR" ]; then
    "$SYS_PY" "$WORK/atspi-walk.py" > "$WORK/atspi-walk.log" 2>&1 || true
  else
    echo "FEJL: driveren blev aldrig klar" > "$WORK/atspi-walk.log"
  fi
  touch "$GO"
  wait $DRIVER || true
' > "$WORK/dbus-run.log" 2>&1 || true

echo "=== driver.log ==="
cat "$WORK/driver.log" 2>/dev/null
echo "=== vurdering ==="
"$SYS_PY" "$WORK/vurder.py" "$WORK" 2>&1 || true
echo "=== artefakter: $WORK ==="
