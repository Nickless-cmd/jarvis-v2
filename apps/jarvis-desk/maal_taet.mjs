import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 900 } })
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code', { waitUntil: 'load' })
await p.waitForFunction(() => typeof window.__trin === 'function')
const s = () => p.evaluate(() => {
  const svar = document.querySelector('.rv-svar')
  const sen = [...document.querySelectorAll('.rv-sen-runde')].map(el => {
    const r = el.getBoundingClientRect(); const cs = getComputedStyle(el)
    return `${el.dataset.noegle} h=${Math.round(r.height)} o=${Number(cs.opacity).toFixed(2)} samles=${el.dataset.samles} rows=${cs.gridTemplateRows}`
  })
  return `svar=${String(svar?(svar.textContent??'').trim().length:0).padStart(4)} | ${sen.join(' ; ') || '(ingen sen-runde)'}`
})
await p.evaluate(() => window.__trin(3)); await p.waitForTimeout(1200)
console.log('TRIN3 slut :', await s())
await p.evaluate(() => window.__trin(4))
for (let i = 0; i < 16; i++) { console.log(`  +${String(i*45).padStart(4)}ms`, await s()); await p.waitForTimeout(45) }
await b.close()
