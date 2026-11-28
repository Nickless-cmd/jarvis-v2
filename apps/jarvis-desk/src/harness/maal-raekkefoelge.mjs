import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage()
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code', { waitUntil: 'networkidle' })
await p.waitForTimeout(300)

const probe = () => p.evaluate(() => {
  const g = document.querySelector('.rv-gruppe-ydre')
  if (!g) return null
  const syn = (ord) => {
    const n = Array.from(g.querySelectorAll('*')).find((x) => x.children.length === 0 && (x.textContent ?? '').includes(ord))
    if (!n) return null
    const r = n.getBoundingClientRect()
    return { len: (n.textContent ?? '').length, h: Math.round(r.height), o: Number(getComputedStyle(n).opacity) }
  }
  const runder = Array.from(g.querySelectorAll('[data-aktiv-runde], .rv-arbejdsrunde, .rv-turC')).map((x) => {
    const r = x.getBoundingClientRect()
    return { k: x.className.split(' ')[0], aktiv: x.getAttribute('data-aktiv-runde'), h: Math.round(r.height), o: Number(getComputedStyle(x).opacity), t: (x.textContent ?? '').trim().slice(0, 12) }
  })
  return { A: syn('SYNTESE-A'), B: syn('SYNTESE-B'), runder }
})

console.log('--- TRIN 3 (R1 ankommet, foer B) ---')
await p.evaluate(() => window.__trin(3))
await p.waitForTimeout(500)
console.log(JSON.stringify(await probe()))

console.log('--- TRIN 4 (B skrives) — foelg pacingen ---')
await p.evaluate(() => window.__trin(4))
for (let i = 0; i < 8; i++) {
  await p.waitForTimeout(120)
  const s = await probe()
  const bs = s?.B ? `B.len=${s.B.len} h=${s.B.h}` : 'B=ingen'
  const akt = s?.runder.filter((r) => r.aktiv === 'true').map((r) => `${r.t}[h=${r.h},o=${r.o}]`).join(',') || '-'
  const alle = s?.runder.map((r) => `${r.t}[h=${r.h}]`).join(',') || '-'
  console.log(`  t+${(i + 1) * 120}ms ${bs} | aktiv=${akt} | alle=${alle}`)
}
await b.close()
