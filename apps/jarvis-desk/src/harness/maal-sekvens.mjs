import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage()
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code', { waitUntil: 'networkidle' })
await p.waitForTimeout(300)

const sekvens = () => p.evaluate(() => {
  const g = document.querySelector('.rv-gruppe-ydre')
  if (!g) return 'ingen'
  // Find ALLE loevnoder i DOM-raekkefoelge og marker hvad de er
  const out = []
  const gaa = (n) => {
    for (const c of n.children) {
      const t = (c.textContent ?? '').replace(/\s+/g, ' ').trim()
      if (c.children.length === 0 && t) {
        if (/^SYNTESE-/.test(t)) out.push(`[SYNTESE ${t.split('.')[0]} len=${t.length}]`)
        else if (/^Kørte|^Bash|^0s/.test(t) && t.length < 30) out.push(`(runde "${t.slice(0,14)}")`)
      } else gaa(c)
    }
  }
  gaa(g)
  return out.join(' ')
})

for (const t of [3, 4, 5, 6]) {
  await p.evaluate((n) => window.__trin(n), t)
  await p.waitForTimeout(800)
  console.log(`TRIN ${t}: ${await sekvens()}`)
}
await b.close()
