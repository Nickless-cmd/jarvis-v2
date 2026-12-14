import { chromium } from 'playwright'
import { readFileSync } from 'node:fs'
const tok = JSON.parse(readFileSync('/home/bs/.jarvis-v2/config/e2e_playwright_token.json','utf8')).token
const session = 'chat-8046b986cdf34a3b922d90a7a728dddf', origin = 'https://api.srvlab.dk'
const browser = await chromium.launch()
const ctx = await browser.newContext({ viewport:{width:393,height:851}, isMobile:true, hasTouch:true,
  userAgent:'Mozilla/5.0 (Linux; Android 14; SM-S921B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36' })
await ctx.addInitScript(([o,t]) => localStorage.setItem('jarvis:web-auth', JSON.stringify({origin:o,authToken:t})), [origin,tok])
const page = await ctx.newPage()
await page.goto(`${origin}/?session=${session}`, { waitUntil:'domcontentloaded', timeout:60000 })
for (const t of ['Forstået','Genindlæs']) { const b = page.locator(`button:has-text("${t}")`); if (await b.count()) { await b.first().click({timeout:2000}).catch(()=>{}); await page.waitForTimeout(500) } }
await page.waitForSelector('.transcript', { timeout:45000 }).catch(()=>{})
await page.waitForTimeout(6000)
const d = await page.evaluate(() => {
  const tr = document.querySelector('.transcript')
  const klasser = {}
  tr?.querySelectorAll('*').forEach(e => { const k = e.className; if (typeof k === 'string' && k) klasser[k.split(' ')[0]] = (klasser[k.split(' ')[0]]||0)+1 })
  const svar = [...document.querySelectorAll('[class*="answer"], [class*="msg-jarvis"]')].slice(0,6).map(e => ({k:e.className, w: Math.round(e.getBoundingClientRect().width), h: Math.round(e.getBoundingClientRect().height), t:(e.textContent||'').slice(0,60)}))
  return { transcriptBørn: tr?.children.length ?? null, klasser, svar, krop: (document.body.innerText||'').slice(0,400) }
})
console.log(JSON.stringify(d, null, 1))
await browser.close()
