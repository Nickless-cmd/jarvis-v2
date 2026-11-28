import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage()
const fejl = []
p.on('pageerror', (e) => fejl.push(String(e)))
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code', { waitUntil: 'networkidle' })
await p.waitForTimeout(400)

const snap = () => p.evaluate(() => {
  const g = document.querySelector('.rv-gruppe-ydre')
  const svar = document.querySelector('.rv-svar')
  const txt = (el) => (el?.textContent ?? '').trim()
  const inde = (rod, ord) => !rod ? null : Array.from(rod.querySelectorAll('*'))
    .some((n) => n.children.length === 0 && txt(n).includes(ord))
  const r = (el) => el ? { h: Math.round(el.getBoundingClientRect().height), o: Number(getComputedStyle(el).opacity) } : null
  return {
    gruppe: g ? { aaben: g.getAttribute('data-aaben'), h: Math.round(g.getBoundingClientRect().height), rows: getComputedStyle(g).gridTemplateRows } : null,
    A_i_gruppe: inde(g, 'SYNTESE-A'), B_i_gruppe: inde(g, 'SYNTESE-B'), C_i_gruppe: inde(g, 'SYNTESE-C'),
    C_i_svar: inde(svar, 'SYNTESE-C'), A_i_svar: inde(svar, 'SYNTESE-A'),
    tur: r(document.querySelector('.rv-tur')),
    senRunder: Array.from(document.querySelectorAll('.rv-sen-runde')).map((x) => ({ h: Math.round(x.getBoundingClientRect().height), o: Number(getComputedStyle(x).opacity) })),
  }
})

for (const trin of [3, 4, 5, 6]) {
  await p.evaluate((n) => window.__trin(n), trin)
  await p.waitForTimeout(700)
  console.log(`TRIN ${trin}:`, JSON.stringify(await snap()))
}
await p.evaluate(() => window.__serverSlut())
await p.waitForTimeout(1000)
console.log('SLUT:', JSON.stringify(await snap()))
const k = await p.$('.rv-tur')
if (k) { await k.click(); await p.waitForTimeout(800) }
console.log('AABN:', JSON.stringify(await snap()))
console.log('PAGEERRORS:', fejl.length ? fejl.slice(0,2) : 'ingen')
await b.close()
