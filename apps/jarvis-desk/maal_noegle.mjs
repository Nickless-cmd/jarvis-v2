import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 900 } })
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code', { waitUntil: 'load' })
await p.waitForFunction(() => typeof window.__trin === 'function')
const s = () => p.evaluate(() => [...document.querySelectorAll('.rv-sen-runde')].map(el => {
  const r = el.getBoundingClientRect(); const cs = getComputedStyle(el)
  return `${el.dataset.noegle}|h=${Math.round(r.height)}|o=${Math.round(Number(cs.opacity)*100)/100}|s=${el.dataset.samles}`
}).join('  '))
await p.evaluate(() => window.__trin(3)); await p.waitForTimeout(900)
console.log('TRIN3 slut :', await s())
await p.evaluate(() => window.__trin(4)); await p.waitForTimeout(120)
console.log('TRIN4 +120 :', await s())
await p.waitForTimeout(300)
console.log('TRIN4 +420 :', await s())
await p.waitForTimeout(600)
console.log('TRIN4 slut :', await s())
await b.close()
