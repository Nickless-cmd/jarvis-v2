"""Real-browser audit (Code Mode): late rounds are born, collapse and reopen in place, frame-measured.

Samme kontrakt som verify-sene-runder.py (chat): ingen remount, intet hop, vending midt i en fold
glider fra den aktuelle højde. Kør mod harnessen:

    cd apps/jarvis-desk && npx vite --port 5199 --strictPort &
    python src/harness/verify-sene-runder-code.py
"""
import sys
from playwright.sync_api import sync_playwright

URL = 'http://127.0.0.1:5199/src/harness/fold-audit.html'
SAMPLER = '''() => { window.__f = []; window.__s = true; window.__ev = [];
  document.addEventListener('transitioncancel', e => window.__ev.push('cancel'), true)
  const tick = () => { const r = [...document.querySelectorAll('.rv-sen-runde')];
    window.__f.push({ y: window.scrollY, h: r.reduce((a, e) => a + e.getBoundingClientRect().height, 0),
                      o: r.map(e => +getComputedStyle(e).opacity) });
    if (window.__s) requestAnimationFrame(tick) }; requestAnimationFrame(tick) }'''
STATE = '''() => [...document.querySelectorAll('.rv-sen-runde')].map(e => ({ samles: e.dataset.samles, h: e.getBoundingClientRect().height }))'''

failures = []
def check(ok, msg):
    print(('  ok   ' if ok else '  FEJL ') + msg, flush=True)
    if not ok: failures.append(msg)
def step(v): return max((abs(b - a) for a, b in zip(v, v[1:])), default=0)
def stop(page):
    page.evaluate('window.__s = false'); page.wait_for_timeout(50)
    return page.evaluate('({ f: window.__f, ev: window.__ev })')

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1000, 'height': 700})
    errors = []; page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(URL); page.wait_for_load_state('networkidle')
    st = lambda n: page.evaluate('(n)=>window.__auditStage(n)', n)

    print('1. fødsel: en ny sen runde glider ind i stedet for at poppe')
    st(1); page.wait_for_timeout(600)
    page.evaluate(SAMPLER); st(2); page.wait_for_timeout(800)
    m = stop(page); hs = [f['h'] for f in m['f']]
    live = page.evaluate(STATE)
    check(len(live) == 2 and all(r['samles'] == 'false' and r['h'] > 20 for r in live), f'to sene runder står synligt: {live}')
    tot = max(hs) - min(hs)
    check(tot > 0 and step(hs) <= 0.5 * tot + 1, f'fødslen er ikke ét pop (størst {step(hs):.1f} af {tot:.1f} px/frame)')
    page.evaluate("window.__ids = [...document.querySelectorAll('.rv-sen-runde')]")

    print('2. turstop: runderne samles på stedet')
    page.evaluate(SAMPLER); st(3); page.wait_for_timeout(900)
    m = stop(page); hs = [f['h'] for f in m['f']]
    check(all(r['samles'] == 'true' and r['h'] < 1 for r in page.evaluate(STATE)), 'runderne er samlet (0 px)')
    check(page.evaluate("window.__ids.every((n,i)=>n===document.querySelectorAll('.rv-sen-runde')[i])"), 'samme DOM-noder (ingen remount)')
    check(all(b <= a + 0.5 for a, b in zip(hs, hs[1:])), 'højden falder monotont')
    check(step([f['y'] for f in m['f']]) == 0, 'ingen scrollhop')

    print('3. udfoldning, så hurtig toggle midt i animationen')
    page.locator('.rv-tur').click(); page.wait_for_timeout(700)
    opened = page.evaluate(STATE)
    check(all(r['samles'] == 'false' and r['h'] > 20 for r in opened), 'udfoldet: runderne genopstår på deres pladser')
    page.locator('.rv-tur').click(); page.wait_for_timeout(70)
    page.evaluate(SAMPLER)
    for i in range(3):
        page.locator('.rv-tur').click(); page.wait_for_timeout(60 if i < 2 else 1000)
    m = stop(page); hs = [f['h'] for f in m['f']]
    tot = max(hs) - min(hs)
    print('   højde pr. frame:', [round(h) for h in hs][:36])
    check(tot > 0 and step(hs) <= 0.25 * tot + 1, f'intet højdehop over 25 % ved vending (størst {step(hs):.1f} af {tot:.1f} px)')
    check(step([f['y'] for f in m['f']]) == 0, 'ingen scrollhop under hurtig toggle')
    check(page.evaluate("window.__ids.every((n,i)=>n===document.querySelectorAll('.rv-sen-runde')[i])"), 'samme DOM-noder efter hurtig toggle')

    print('4. reduced motion')
    ctx = browser.new_context(reduced_motion='reduce', viewport={'width': 1000, 'height': 700})
    rm = ctx.new_page(); rm.goto(URL); rm.wait_for_load_state('networkidle')
    for n in (2, 3): rm.evaluate('(n)=>window.__auditStage(n)', n); rm.wait_for_timeout(300)
    check(all(r['h'] < 1 for r in rm.evaluate(STATE)), 'samlet øjeblikkeligt med reduced motion')
    rm.locator('.rv-tur').click(); rm.wait_for_timeout(200)
    check(all(r['h'] > 20 for r in rm.evaluate(STATE)), 'genopstår på stedet med reduced motion')
    check(not errors, f'ingen JS-fejl: {errors}')
    browser.close()

print('\nRESULTAT:', 'GRØNT' if not failures else f'{len(failures)} brud')
sys.exit(1 if failures else 0)
