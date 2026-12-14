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
const sess = 'chat-8046b986cdf34a3b922d90a7a728dddf'
await page.goto(`https://api.srvlab.dk/?session=${sess}`, { waitUntil: 'domcontentloaded', timeout: 45000 })
await page.waitForTimeout(4000)
await page.evaluate(() => { document.querySelectorAll('button').forEach(b => { if (b.textContent?.trim()==='Forstået') b.click() }) })
await page.waitForTimeout(2000)
let res = await page.evaluate(() => {
  const paras = [...document.querySelectorAll('.chat-flow-answer-text')]
  const out = []
  for (const p of paras) {
    const cs = getComputedStyle(p); const r = p.getBoundingClientRect()
    const spans = [...p.querySelectorAll('jarvis-stream-word, span')]
    const rects = []
    if (p.firstChild) { const rg = document.createRange(); rg.selectNodeContents(p); rects.push(...[...rg.getClientRects()].map(x=>Math.round(x.width))) }
    out.push({ w: Math.round(r.width), h: Math.round(r.height), display: cs.display, ow: cs.overflowWrap, wb: cs.wordBreak, ws: cs.whiteSpace, minW: cs.minWidth, maxW: cs.maxWidth, flex: cs.flex,
      boern: p.children.length, spans: spans.length,
      spanProve: spans.slice(0,3).map(s => { const sc=getComputedStyle(s); const sr=s.getBoundingClientRect(); return { tag:s.tagName, k:(s.className||'').toString().slice(0,30), w:Math.round(sr.width), disp:sc.display, ws:sc.whiteSpace, wProp:sc.width } }),
      linjeBokse: rects.length, medianLinje: rects.length ? rects.slice().sort((a,b)=>a-b)[Math.floor(rects.length/2)] : null,
      tekst: (p.textContent||'').slice(0,50) })
  }
  let smal = null
  for (const p of paras) { const r = p.getBoundingClientRect(); if (!smal || r.width < smal.r.width) smal = { el: p, r } }
  const kaede = []
  if (smal) { let el = smal.el; for (let i=0;i<10&&el&&el!==document.documentElement;i++){ const cs=getComputedStyle(el); const r=el.getBoundingClientRect(); kaede.push({tag:el.tagName,k:(el.className||'').toString().slice(0,45),w:Math.round(r.width),display:cs.display,minW:cs.minWidth,maxW:cs.maxWidth,ow:cs.overflowWrap}); el=el.parentElement } }
  return { url: location.href, antalParas: paras.length, krop: document.body.innerText.slice(0,120), out, kaede }
})
if (res.antalParas === 0) {
  await page.evaluate(() => {
    const el = [...document.querySelectorAll('*')].find(e => e.children.length===0 && /Eachine EX3/.test(e.textContent||''))
    if (el) (el.closest('button,a,[role=button],li') || el.parentElement)?.click()
  })
  await page.waitForTimeout(4000)
  res = await page.evaluate(() => {
    const paras = [...document.querySelectorAll('.chat-flow-answer-text')]
    return { url: location.href, antalParas: paras.length, krop: document.body.innerText.slice(0,160),
      out: paras.map(p => { const cs=getComputedStyle(p); const r=p.getBoundingClientRect(); return { w:Math.round(r.width), display:cs.display, ow:cs.overflowWrap, minW:cs.minWidth, tekst:(p.textContent||'').slice(0,50) } }), kaede: [] }
  })
}
console.log(JSON.stringify(res, null, 1))
await browser.close()
