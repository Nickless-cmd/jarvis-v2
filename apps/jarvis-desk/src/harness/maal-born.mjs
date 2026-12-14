import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage()
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code', { waitUntil: 'networkidle' })
await p.waitForTimeout(300)

const born = () => p.evaluate(() => {
  const g = document.querySelector('.rv-gruppe-ydre')
  if (!g) return 'ingen gruppe'
  // Kun de synlige børn paa oeverste niveau, i DOM-raekkefoelge
  const list = Array.from(g.children).map((x) => {
    const r = x.getBoundingClientRect()
    const tekst = (x.textContent ?? '').replace(/\s+/g, ' ').trim()
    return `${x.className.split(' ')[0]}(h=${Math.round(r.height)},o=${Number(getComputedStyle(x).opacity).toFixed(2)}) "${tekst.slice(0, 22)}"`
  })
  return list
})

for (const t of [2, 3, 4, 5]) {
  await p.evaluate((n) => window.__trin(n), t)
  await p.waitForTimeout(600)
  console.log(`TRIN ${t}:`, JSON.stringify(await born()))
}
console.log('--- TRIN 4, foerste 600ms efter B ---')
await p.evaluate(() => window.__trin(3)); await p.waitForTimeout(400)
await p.evaluate(() => window.__trin(4))
for (let i = 0; i < 5; i++) { await p.waitForTimeout(110); console.log(`  +${(i+1)*110}:`, JSON.stringify(await born())) }
await b.close()
