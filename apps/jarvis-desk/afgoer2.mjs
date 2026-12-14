import { chromium } from 'playwright'
import { readFile } from 'node:fs/promises'
const tok = JSON.parse(await readFile('/home/bs/.jarvis-v2/config/e2e_playwright_token.json','utf8')).token
const browser = await chromium.launch()
const ctx = await browser.newContext({ viewport: { width: 393, height: 851 }, deviceScaleFactor: 2 })
const page = await ctx.newPage()
await page.goto('https://api.srvlab.dk/', { waitUntil: 'domcontentloaded', timeout: 45000 })
await page.evaluate((t) => {
  localStorage.setItem('jarvis:web-auth', JSON.stringify({ origin: location.origin, authToken: t }))
  localStorage.setItem('jarvis-desk:ai-notice-v1','1')
}, tok)
await page.goto('https://api.srvlab.dk/?session=chat-8046b986cdf34a3b922d90a7a728dddf', { waitUntil: 'domcontentloaded', timeout: 45000 })
await page.waitForTimeout(4500)
await page.evaluate(() => { document.querySelectorAll('button').forEach(b => { if (b.textContent?.trim()==='Forstået') b.click() }) })
await page.waitForTimeout(2000)
const res = await page.evaluate(() => {
  const q = (s) => [...document.querySelectorAll(s)]
  const beskriv = (el) => {
    const cs = getComputedStyle(el); const r = el.getBoundingClientRect()
    const rects = []
    if (el.firstChild && el.childNodes.length) { const rg = document.createRange(); rg.selectNodeContents(el); rects.push(...[...rg.getClientRects()].map(x=>Math.round(x.width))) }
    const s = rects.slice().sort((a,b)=>a-b)
    return { tag: el.tagName, k: (el.className||'').toString().slice(0,45), w: Math.round(r.width), h: Math.round(r.height),
      display: cs.display, minW: cs.minWidth, maxW: cs.maxWidth, ow: cs.overflowWrap, wb: cs.wordBreak, ws: cs.whiteSpace,
      fs: cs.fontSize, lh: cs.lineHeight, ff: cs.fontFamily.slice(0,40), flex: cs.flex, cols: cs.gridTemplateColumns.slice(0,40),
      linjeBokse: rects.length, median: s.length ? s[Math.floor(s.length/2)] : null, foerste: rects[0] ?? null,
      tekst: (el.textContent||'').trim().slice(0,45) }
  }
  const paras = q('.msg-jarvis .jarvis-body p, .msg-jarvis p')
  const svar = q('.msg-jarvis')
  const smaleste = paras.map(p=>({p, r:p.getBoundingClientRect()})).sort((a,b)=>a.r.width-b.r.width)[0]
  const kaede = []
  if (smaleste) { let el = smaleste.p; for (let i=0;i<12&&el&&el!==document.documentElement;i++){ kaede.push(beskriv(el)); el=el.parentElement } }
  return {
    antalMsgJarvis: svar.length,
    antalParas: paras.length,
    harStreamWord: q('jarvis-stream-word').length,
    harChatFlowAnswer: q('.chat-flow-answer').length,
    harChatFlowAnswerText: q('.chat-flow-answer-text').length,
    kropsKlasser: [...new Set(q('*').flatMap(e=>(e.className||'').toString().split(/\s+/)).filter(Boolean))].filter(c=>/chat-flow|jarvis-body|streaming|msg-jarvis|transcript|chatview/.test(c)).sort(),
    paras: paras.slice(0,6).map(beskriv),
    kaede
  }
})
console.log(JSON.stringify(res, null, 1))
await browser.close()
