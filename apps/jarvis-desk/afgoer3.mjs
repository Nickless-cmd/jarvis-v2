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
  const paras = q('.msg-jarvis .jarvis-body p, .msg-jarvis p')
  const smaleste = paras.map(p=>({p, r:p.getBoundingClientRect()})).sort((a,b)=>a.r.width-b.r.width)[0]
  const linje = (el) => { const rects=[]; if (el.childNodes.length){ const rg=document.createRange(); rg.selectNodeContents(el); rects.push(...[...rg.getClientRects()].map(x=>Math.round(x.width))) } const s=rects.slice().sort((a,b)=>a-b); return { n: rects.length, med: s.length?s[Math.floor(s.length/2)]:null } }
  const kaede = []
  if (smaleste) { let el = smaleste.p; for (let i=0;i<9&&el&&el!==document.documentElement;i++){ const cs=getComputedStyle(el); const r=el.getBoundingClientRect(); const L=linje(el); kaede.push(`${el.tagName}.${(el.className||'').toString().slice(0,32)} w=${Math.round(r.width)} h=${Math.round(r.height)} disp=${cs.display} minW=${cs.minWidth} maxW=${cs.maxWidth} ow=${cs.overflowWrap} wb=${cs.wordBreak} ws=${cs.whiteSpace} flex=${cs.flex} | linjer=${L.n} med=${L.med}`); el=el.parentElement } }
  const pSmal = smaleste ? (() => { const cs=getComputedStyle(smaleste.p); const r=smaleste.p.getBoundingClientRect(); const b=smaleste.p.children; const L=linje(smaleste.p); return `P w=${Math.round(r.width)} h=${Math.round(r.height)} disp=${cs.display} minW=${cs.minWidth} maxW=${cs.maxWidth} ow=${cs.overflowWrap} wb=${cs.wordBreak} ws=${cs.whiteSpace} fs=${cs.fontSize} lh=${cs.lineHeight} boern=${b.length} linjer=${L.n} med=${L.med} tekst="${(smaleste.p.textContent||'').slice(0,40)}"` })() : null
  const boern = smaleste ? [...smaleste.p.children].slice(0,5).map(c => { const cs=getComputedStyle(c); const r=c.getBoundingClientRect(); return `${c.tagName}.${(c.className||'').toString().slice(0,28)} w=${Math.round(r.width)} disp=${cs.display} ws=${cs.whiteSpace} wProp=${cs.width} tekst="${(c.textContent||'').slice(0,25)}"` }) : []
  const boernNoder = smaleste ? [...smaleste.p.childNodes].slice(0,8).map(n => n.nodeType===3 ? `TEXT(${JSON.stringify(n.nodeValue.slice(0,18))})` : `${n.tagName}`) : []
  return { antalMsgJarvis: q('.msg-jarvis').length, antalParas: paras.length, harStreamWord: q('jarvis-stream-word').length,
    harChatFlowAnswer: q('.chat-flow-answer').length, harChatFlowAnswerText: q('.chat-flow-answer-text').length,
    pSmal, boern, boernNoder, kaede }
})
console.log(JSON.stringify(res, null, 1))
await browser.close()
