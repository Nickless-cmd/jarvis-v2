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
  const svar = [...document.querySelectorAll('.msg-jarvis')]
  const ud = svar.map((s,i) => {
    const body = s.querySelector('.jarvis-body')
    if (!body) return { i, ingenBody: true }
    const ps = [...body.querySelectorAll('p')]
    return { i, antalP: ps.length, boernTags: [...body.children].slice(0,8).map(c=>c.tagName),
      foersteP: ps.slice(0,8).map(p => JSON.stringify((p.textContent||'').slice(0,30))),
      html: body.innerHTML.slice(0,300) }
  }).filter(x => x.antalP > 20)
  return { antalSvar: svar.length, medMangeP: ud.length, ud: ud.slice(0,2) }
})
console.log(JSON.stringify(res, null, 1))
await browser.close()
