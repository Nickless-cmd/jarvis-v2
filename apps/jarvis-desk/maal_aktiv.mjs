import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 900 } })
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code', { waitUntil: 'load' })
await p.waitForFunction(() => typeof window.__trin === 'function')

const sample = () => p.evaluate(() => {
  const info = (el) => {
    const r = el.getBoundingClientRect(); const cs = getComputedStyle(el)
    return { h: Math.round(r.height*100)/100, o: Math.round(Number(cs.opacity)*100)/100,
      skjult: el.hasAttribute('data-pacing-skjult'), aktiv: el.hasAttribute('data-aktiv-runde'),
      t: (el.textContent ?? '').trim().slice(0,18) }
  }
  const svar = document.querySelector('.rv-svar')
  return {
    svarLen: svar ? (svar.textContent ?? '').trim().length : 0,
    ar: [...document.querySelectorAll('.rv-arbejdsrunde')].map(info),
    sen: [...document.querySelectorAll('.rv-sen-runde')].map(info),
  }
})

for (let trin = 2; trin <= 6; trin++) {
  await p.evaluate((n) => window.__trin(n), trin)
  const fr = []
  for (let i = 0; i < 55; i++) { fr.push(await sample()); await p.waitForTimeout(70) }
  const unik = []; let sidst = ''
  for (const f of fr) {
    const k = JSON.stringify([f.svarLen, f.ar.map(x=>[x.h>2,x.o,x.skjult]), f.sen.map(x=>[x.h>2,x.o])])
    if (k !== sidst) { unik.push(f); sidst = k }
  }
  console.log(`\n--- TRIN ${trin} ---`)
  for (const f of unik) {
    const a = f.ar.map(x=>`ARBEJDSRUNDE[h=${x.h},o=${x.o},aktiv=${x.aktiv},skjult=${x.skjult}]"${x.t}"`).join(' ')
    const s = f.sen.map(x=>`SEN[h=${x.h},o=${x.o}]"${x.t}"`).join(' ')
    console.log(`  svar=${String(f.svarLen).padStart(4)} ${a} | ${s}`)
  }
}
await b.close()
