"""Real-browser audit: late rounds collapse and reopen IN PLACE as one logical answer.

Kontrakten (Bjørn 10/12-2026): efter første foldning er synteser og tekstfragmenter ÉN samlet
besked uden for foldet; sene runder kollapser på egne pladser ved turens slut og genopstår præcis
dér ved udfoldning — samme DOM-noder, ingen remount, intet scrollhop, intet blink.

Måler FRAME FOR FRAME (rAF) i stedet for kun slutstillingen. Kør mod harnessen:

    cd apps/jarvis-desk && npx vite --port 5199 --strictPort &
    python src/harness/verify-sene-runder.py
"""
import json
import sys
from playwright.sync_api import sync_playwright

URL = 'http://127.0.0.1:5199/src/harness/chat-fold-audit.html'

SAMPLER = '''
() => {
  window.__frames = []; window.__events = []; window.__t0 = performance.now()
  const root = document.querySelector('.chat-flow')
  for (const type of ['transitionrun', 'transitionend', 'transitioncancel'])
    root.addEventListener(type, e => window.__events.push({ type, prop: e.propertyName, t: Math.round(performance.now() - window.__t0) }), true)
  const tick = () => {
    const texts = [...document.querySelectorAll('.chat-flow-answer-text')]
    const rounds = [...document.querySelectorAll('.chat-flow-answer > .chat-flow-runde')]
    const last = texts[texts.length - 1]
    window.__frames.push({
      t: Math.round(performance.now() - window.__t0), scrollY: window.scrollY,
      docH: document.documentElement.scrollHeight,
      firstY: texts[0]?.getBoundingClientRect().y,
      lastY: last?.getBoundingClientRect().y,
      rounds: rounds.map(r => ({ h: r.getBoundingClientRect().height, o: +getComputedStyle(r).opacity, y: r.getBoundingClientRect().y })),
    })
    if (window.__sampling) requestAnimationFrame(tick)
  }
  window.__sampling = true; requestAnimationFrame(tick)
}
'''

IDENTITY = '''
() => {
  window.__ids = { answer: [...document.querySelectorAll('.chat-flow-answer-text')], rounds: [...document.querySelectorAll('.chat-flow-answer > .chat-flow-runde')] }
  window.__sameNodes = () => ({
    answer: window.__ids.answer.every((n, i) => n === document.querySelectorAll('.chat-flow-answer-text')[i]),
    rounds: window.__ids.rounds.every((n, i) => n === document.querySelectorAll('.chat-flow-answer > .chat-flow-runde')[i]),
  })
}
'''

STATE = '''
() => ({
  fold: document.querySelector('.chat-flow-gruppe-ydre')?.dataset.aaben,
  order: [...document.querySelectorAll('.chat-flow-answer > *')].map(e => e.dataset.segment + ':' + (e.dataset.levetid || '')),
  rounds: [...document.querySelectorAll('.chat-flow-answer > .chat-flow-runde')].map(e => ({ h: e.getBoundingClientRect().height, o: +getComputedStyle(e).opacity, l: e.dataset.levetid, inert: e.hasAttribute('inert'), hidden: e.getAttribute('aria-hidden') })),
  texts: [...document.querySelectorAll('.chat-flow-answer-text')].map(e => e.textContent.slice(0, 14)),
  detailsRounds: document.querySelectorAll('.chat-flow-work-details .rv-arbejdsrunde').length,
  detailsText: document.querySelector('.chat-flow-work-details')?.textContent || '',
})
'''

failures = []
def check(ok, msg):
    print(('  ok   ' if ok else '  FEJL ') + msg, flush=True)
    if not ok: failures.append(msg)

def stop_sampling(page):
    page.evaluate('window.__sampling = false')
    page.wait_for_timeout(40)
    return page.evaluate('({frames: window.__frames, events: window.__events})')

def max_step(values):
    return max((abs(b - a) for a, b in zip(values, values[1:])), default=0)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1000, 'height': 700})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(URL)
    page.wait_for_load_state('networkidle')
    stage = lambda n: page.evaluate('(n)=>window.__auditStage(n)', n)

    print('1. levende: sene runder står på egne pladser mellem besvarelsens fragmenter')
    stage(2); page.wait_for_timeout(600)
    live = page.evaluate(STATE)
    check(live['order'] == ['besvarelse:', 'runde:live', 'besvarelse:', 'runde:live', 'besvarelse:'], f"rækkefølge i kildeorden: {live['order']}")
    check(all(r['h'] > 20 for r in live['rounds']), 'begge runder har højde mens turen kører')
    page.evaluate(IDENTITY)

    print('2. turstop: runderne kollapser på stedet (frame-målt)')
    page.evaluate(SAMPLER); stage(3); page.wait_for_timeout(900)
    m = stop_sampling(page)
    fr = m['frames']
    check(page.evaluate('window.__sameNodes()') == {'answer': True, 'rounds': True}, 'samme DOM-noder før og efter turstop (ingen remount)')
    final = page.evaluate(STATE)
    check(all(r['h'] < 1 and r['o'] == 0 and r['inert'] for r in final['rounds']), f"runderne er kollapset, usynlige og inerte: {final['rounds']}")
    check('a.txt' in final['detailsText'] and 'b.txt' not in final['detailsText'] and 'c.txt' not in final['detailsText'],
          'hovedets detaljer har KUN den tidlige runde; de sene lever på deres egne pladser (én destination)')
    heights = [sum(r['h'] for r in f['rounds']) for f in fr]
    check(all(b <= a + 0.5 for a, b in zip(heights, heights[1:])), 'rundehøjden falder monotont (ingen frame vokser)')
    total = max(heights) - min(heights)
    check(total > 0 and max_step(heights) <= 0.25 * total + 1, f'intet enkelt spring over 25 % ({max_step(heights):.1f} af {total:.1f} px)')
    check(max_step([f['scrollY'] for f in fr]) == 0, 'ingen scrollhop')
    check(max_step([f['firstY'] for f in fr]) == 0, 'første besvarelsesfragment står stille (ingen layoutskift over det)')
    check(not any(e['type'] == 'transitioncancel' for e in m['events']), 'ingen transitioncancel ved en ren kollaps')

    print('3. udfoldning: runderne genopstår præcis på deres pladser')
    before_y = page.evaluate(STATE)
    page.evaluate(SAMPLER)
    page.locator('.rv-tur').click(); page.wait_for_timeout(700)
    m = stop_sampling(page); fr = m['frames']
    opened = page.evaluate(STATE)
    check(opened['order'] == ['besvarelse:', 'runde:aaben', 'besvarelse:', 'runde:aaben', 'besvarelse:'], f"samme rækkefølge efter udfoldning: {opened['order']}")
    check(all(r['h'] > 20 and r['o'] == 1 and not r['inert'] for r in opened['rounds']), 'runderne er synlige igen')
    check(page.evaluate('window.__sameNodes()') == {'answer': True, 'rounds': True}, 'samme DOM-noder gennem udfoldningen')
    check('b.txt' not in opened['detailsText'] and 'c.txt' not in opened['detailsText'],
          'udfoldede sene runder er ikke duplikeret ind i hovedets detaljer')
    check(max_step([f['scrollY'] for f in fr]) == 0, 'ingen scrollhop ved udfoldning')
    hs = [sum(r['h'] for r in f['rounds']) for f in fr]
    check(all(b >= a - 0.5 for a, b in zip(hs, hs[1:])), 'rundehøjden vokser monotont (ingen frame krymper)')

    print('4. hurtig toggle midt i animationen (transition cancellation)')
    page.locator('.rv-tur').click(); page.wait_for_timeout(70)
    page.evaluate(SAMPLER)
    page.locator('.rv-tur').click(); page.wait_for_timeout(60)
    page.locator('.rv-tur').click(); page.wait_for_timeout(60)
    page.locator('.rv-tur').click(); page.wait_for_timeout(1000)
    m = stop_sampling(page); fr = m['frames']
    after = page.evaluate(STATE)
    check(page.evaluate('window.__sameNodes()') == {'answer': True, 'rounds': True}, 'samme DOM-noder efter hurtig toggle')
    check(after['order'] == ['besvarelse:', 'runde:aaben', 'besvarelse:', 'runde:aaben', 'besvarelse:'] and all(r['h'] > 20 for r in after['rounds']),
          f"endelig tilstand følger sidste klik (fire klik fra åben = åben): {after['order']}")
    print('   rundehøjde pr. frame:', [round(h) for h in [sum(r['h'] for r in f['rounds']) for f in fr]])
    check(all(f['rounds'][0]['h'] >= 0 for f in fr if f['rounds']), 'ingen negativ højde / tom frame')
    check(max_step([f['scrollY'] for f in fr]) == 0, 'ingen scrollhop under hurtig toggle')
    hs = [sum(r['h'] for r in f['rounds']) for f in fr]
    tot = max(hs) - min(hs)
    check(tot > 0 and max_step(hs) <= 0.25 * tot + 1, f'intet højdehop over 25 % ved vending midt i animationen (størst {max_step(hs):.1f} af {tot:.1f} px/frame)')
    print('   transition-events:', json.dumps([e['type'] for e in m['events']]))

    print('5. reduced motion: samme destinationer, ingen animation')
    ctx = browser.new_context(reduced_motion='reduce', viewport={'width': 1000, 'height': 700})
    rm = ctx.new_page(); rm.goto(URL); rm.wait_for_load_state('networkidle')
    rm.evaluate('(n)=>window.__auditStage(n)', 2); rm.wait_for_timeout(500)
    rm.evaluate('(n)=>window.__auditStage(n)', 3); rm.wait_for_timeout(300)
    s = rm.evaluate(STATE)
    check(all(r['h'] < 1 for r in s['rounds']) and s['order'][1] == 'runde:kollapset', 'kollapset på stedet også med reduced motion')
    rm.locator('.rv-tur').click(); rm.wait_for_timeout(300)
    s = rm.evaluate(STATE)
    check(s['order'] == ['besvarelse:', 'runde:aaben', 'besvarelse:', 'runde:aaben', 'besvarelse:'] and all(r['h'] > 20 for r in s['rounds']), 'genopstår på stedet med reduced motion')

    check(not errors, f'ingen JS-fejl: {errors}')
    page.screenshot(path=sys.argv[1] if len(sys.argv) > 1 else 'sene-runder.png', full_page=True)
    browser.close()

print('\nRESULTAT:', 'GRØNT' if not failures else f'{len(failures)} brud')
sys.exit(1 if failures else 0)
