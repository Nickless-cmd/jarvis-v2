import { chromium } from 'playwright'
const mode = process.argv[2] ?? 'code'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 900 } })
await p.goto(`http://localhost:5299/src/harness/rundelivscyklus.html?mode=${mode}`, { waitUntil: 'load' })
await p.waitForFunction(() => typeof window.__trin === 'function')

const sample = () => p.evaluate(() => {
  const vis = (el) => {
    const r = el.getBoundingClientRect()
    const cs = getComputedStyle(el)
    return { h: Math.round(r.height * 100) / 100, o: Number(cs.opacity), d: cs.display, v: cs.visibility }
  }
  const svarEl = document.querySelector('.rv-svar')
  const svarLen = svarEl ? (svarEl.textContent ?? '').trim().length : 0
  const svarVis = svarEl ? vis(svarEl) : null
  const ture = [...document.querySelectorAll('.rv-tur')].map((el) => ({
    ...vis(el), tekst: (el.textContent ?? '').trim().slice(0, 24),
    aktiv: el.className.includes('aktiv') || el.hasAttribute('data-aktiv-runde'),
  }))
  const runder = [...document.querySelectorAll('.rv-sen-runde')].map((el) => ({
    ...vis(el), tekst: (el.textContent ?? '').trim().slice(0, 24),
  }))
  return { svarLen, svarVis, ture, runder }
})

const ud = []
for (let trin = 1; trin <= 6; trin++) {
  await p.evaluate((n) => window.__trin(n), trin)
  const frames = []
  for (let i = 0; i < 70; i++) {
    frames.push(await sample())
    await p.waitForTimeout(60)
  }
  // kun frames hvor noget ændrede sig
  const unikke = []
  let sidste = ''
  for (const f of frames) {
    const noegle = JSON.stringify([f.svarLen, f.ture.map((t) => [t.h > 2, t.o > 0.01]), f.runder.map((r) => [r.h > 2, r.o > 0.01])])
    if (noegle !== sidste) { unikke.push(f); sidste = noegle }
  }
  ud.push({ trin, unikke })
}
console.log(`===== ${mode.toUpperCase()} =====`)
for (const { trin, unikke } of ud) {
  console.log(`\n--- TRIN ${trin} (${unikke.length} skift) ---`)
  for (const f of unikke) {
    const t = f.ture.map((x) => `tur[h=${x.h},o=${x.o},aktiv=${x.aktiv}]"${x.tekst}"`).join(' ')
    const r = f.runder.map((x) => `sen[h=${x.h},o=${x.o}]"${x.tekst}"`).join(' ')
    console.log(`  svar=${String(f.svarLen).padStart(4)} ${t} | ${r}`)
  }
}
await b.close()
