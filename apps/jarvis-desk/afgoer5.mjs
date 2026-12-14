import { chromium } from 'playwright'
import { readFile } from 'node:fs/promises'
const tok = JSON.parse(await readFile('/home/bs/.jarvis-v2/config/e2e_playwright_token.json','utf8')).token
const browser = await chromium.launch()
const ctx = await browser.newContext({ viewport: { width: 393, height: 851 } })
const page = await ctx.newPage()
await page.goto('https://api.srvlab.dk/', { waitUntil: 'domcontentloaded', timeout: 45000 })
await page.evaluate((t) => { localStorage.setItem('jarvis:web-auth', JSON.stringify({ origin: location.origin, authToken: t })); localStorage.setItem('jarvis-desk:ai-notice-v1','1') }, tok)
await page.goto('https://api.srvlab.dk/?session=chat-8046b986cdf34a3b922d90a7a728dddf', { waitUntil: 'domcontentloaded', timeout: 45000 })
await page.waitForTimeout(4500)
await page.evaluate(() => { document.querySelectorAll('button').forEach(b => { if (b.textContent?.trim()==='Forstået') b.click() }) })
await page.waitForTimeout(1500)
const res = await page.evaluate(() => {
  const alle = [...document.querySelectorAll('p')]
  const korte = alle.filter(p => { const t=(p.textContent||'').trim(); return t.length>0 && t.length<=8 })
  const sti = (el) => { const out=[]; let e=el.parentElement; for(let i=0;i<7&&e;i++){ out.push(e.tagName+'.'+(e.className||'').toString().split(/\s+/).slice(0,2).join('.')); e=e.parentElement } return out.join(' < ') }
  const grupper = {}
  for (const p of korte) { const s = sti(p); grupper[s] = (grupper[s]||0)+1 }
  const top = Object.entries(grupper).sort((a,b)=>b[1]-a[1]).slice(0,5)
  const eksempel = korte.slice(0,6).map(p => ({ tekst:(p.textContent||'').trim(), w:Math.round(p.getBoundingClientRect().width), sti: sti(p) }))
  // find den dybeste .jarvis-body med mange korte p
  const bodies = [...document.querySelectorAll('.jarvis-body')].map(b => ({ k:(b.className||'').toString(), antalP:b.querySelectorAll('p').length, korteP:[...b.querySelectorAll('p')].filter(p=>{const t=(p.textContent||'').trim();return t.length>0&&t.length<=8}).length, w:Math.round(b.getBoundingClientRect().width) }))
  return { antalP: alle.length, antalKorte: korte.length, topGrupper: top, eksempel, bodies: bodies.filter(b=>b.korteP>0).slice(0,5) }
})
console.log(JSON.stringify(res, null, 1))
await browser.close()
