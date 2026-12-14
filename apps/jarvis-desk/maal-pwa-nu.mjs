import { chromium } from 'playwright'
import { readFileSync } from 'node:fs'
const tok = JSON.parse(readFileSync('/home/bs/.jarvis-v2/config/e2e_playwright_token.json','utf8')).token
const session = 'chat-8046b986cdf34a3b922d90a7a728dddf', origin = 'https://api.srvlab.dk'
const browser = await chromium.launch()
const ctx = await browser.newContext({ viewport:{width:393,height:851}, deviceScaleFactor:2, isMobile:true, hasTouch:true,
  userAgent:'Mozilla/5.0 (Linux; Android 14; SM-S921B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36' })
await ctx.addInitScript(([o,t]) => {
  localStorage.setItem('jarvis:web-auth', JSON.stringify({origin:o,authToken:t}))
  localStorage.setItem('jarvis-desk:ai-notice-v1','1')
}, [origin,tok])
const page = await ctx.newPage()
await page.goto(`${origin}/?session=${session}`, { waitUntil:'domcontentloaded', timeout:60000 })
await page.waitForSelector('.transcript', { timeout:45000 }).catch(()=>{})
await page.waitForTimeout(4000)
await page.locator('button:has-text("Forstået")').first().click({timeout:2000}).catch(()=>{})
await page.waitForTimeout(800)

// hvilke paneler er aabne?
const paneler = await page.evaluate(() => [...document.querySelectorAll('[class*="panel"]')]
  .filter(e => { const r=e.getBoundingClientRect(); return r.width>200 && r.height>300 })
  .slice(0,8).map(e => ({ k:String(e.className).slice(0,50), w:Math.round(e.getBoundingClientRect().width), x:Math.round(e.getBoundingClientRect().x) })))

// luk: klik alle luk-knapper i paneler
for (let i=0;i<6;i++){
  const luk = page.locator('[class*="panel"] button[aria-label*="uk"], [class*="panel"] button[title*="uk"], [class*="panel"] button:has-text("×")')
  if (!(await luk.count())) break
  await luk.first().click({timeout:2000}).catch(()=>{})
  await page.waitForTimeout(700)
}
const efter = await page.evaluate(() => ({
  paneler: [...document.querySelectorAll('[class*="panel"]')].filter(e=>{const r=e.getBoundingClientRect(); return r.width>200&&r.height>300}).length,
  transcriptW: Math.round(document.querySelector('.transcript')?.getBoundingClientRect().width||0),
}))

const maal = await page.evaluate(() => {
  const kasserFor = (el) => { const ud=[]; const w=document.createTreeWalker(el,NodeFilter.SHOW_TEXT); let n
    while ((n=w.nextNode())) { if(!n.textContent.trim()) continue
      const r=document.createRange(); r.selectNodeContents(n)
      for (const k of r.getClientRects()) if (k.width>0) ud.push(Math.round(k.width)) } return ud }
  const svar=[...document.querySelectorAll('.msg-jarvis')]
  const sidste=svar[svar.length-1]
  const body=sidste.querySelector('.jarvis-body')||sidste
  const p=[...body.querySelectorAll('p')].slice(0,3).map(x=>{const k=kasserFor(x);return {kasser:k.length,foerste:k[0],tekst:(x.textContent||'').slice(0,40)}})
  return { bredde:Math.round(sidste.getBoundingClientRect().width), p }
})
await page.evaluate(()=>{const s=[...document.querySelectorAll('.msg-jarvis')]; s[s.length-1].scrollIntoView({block:'start'})})
await page.waitForTimeout(1000)
const fil='/home/bs/.jarvis-v2/workspaces/bjorn/memory/generated/pwa-rent-393.png'
await page.screenshot({ path: fil })
console.log(JSON.stringify({ paneler, efter, ...maal, fil }, null, 1))
await browser.close()
