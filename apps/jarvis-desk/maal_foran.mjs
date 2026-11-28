import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 900 } })
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code', { waitUntil: 'load' })
await p.waitForFunction(() => typeof window.__trin === 'function')

const sample = () => p.evaluate(() => {
  const info = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el)
    return { h: Math.round(r.height*100)/100, o: Math.round(Number(cs.opacity)*100)/100,
      skjult: el.hasAttribute('data-pacing-skjult'), aktiv: el.hasAttribute('data-aktiv-runde'),
      t: (el.textContent ?? '').trim().slice(0,14) } }
  const svar = document.querySelector('.rv-svar')
  const tur = document.querySelector('.rv-tur')
  return { svarLen: svar ? (svar.textContent ?? '').trim().length : 0,
    turH: tur ? Math.round(tur.getBoundingClientRect().height*100)/100 : -1,
    ar: [...document.querySelectorAll('.rv-arbejdsrunde')].map(info),
    sen: [...document.querySelectorAll('.rv-sen-runde')].map(info) }
})

// TRIN 3 → R1 lander. TRIN 4 → Syntese B begynder at pace.
await p.evaluate(() => window.__trin(3)); await p.waitForTimeout(700)
await p.evaluate(() => window.__trin(4))
// mens B stadig paces: send R2 (runtime foran praesentation)
await p.waitForTimeout(120)
await p.evaluate(() => window.__trin(5))
console.log('=== R2 ankommer 120ms inde i Syntese B ===')
for (let i = 0; i < 40; i++) {
  const f = await sample()
  const a = f.ar.map(x=>`AR[h=${x.h},o=${x.o},aktiv=${x.aktiv},skjult=${x.skjult}]"${x.t}"`).join(' ')
  const s = f.sen.map(x=>`SEN[h=${x.h},o=${x.o}]"${x.t}"`).join(' ')
  console.log(`t=${String(i*40).padStart(4)}ms svar=${String(f.svarLen).padStart(4)} turH=${f.turH} ${a} | ${s}`)
  await p.waitForTimeout(40)
}
await b.close()
