import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 1400 } })
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code&len=6', { waitUntil: 'networkidle' })
await p.waitForTimeout(400)
for (const n of [2, 3, 4, 5, 6]) {
  await p.evaluate((k) => window.__trin(k), n)
  await p.waitForTimeout(700)
  const ud = await p.evaluate(() => {
    const q = (s) => [...document.querySelectorAll(s)]
    return {
      runder: q('.rv-runde, .rv-sen-runde, .rv-historisk-runde').map((e) => ({
        k: e.className.split(' ').slice(0, 2).join('.'),
        h: Math.round(e.getBoundingClientRect().height),
        o: Number(getComputedStyle(e).opacity),
        t: (e.textContent || '').trim().slice(0, 22),
      })),
      svarLen: q('.rv-svar-tekst').reduce((a, e) => a + e.textContent.trim().length, 0),
      hoved: q('.rv-tur').map((e) => (e.getAttribute('data-koerer') || '') + '/' + (e.getAttribute('data-levende') || '')),
      gruppe: q('.rv-gruppe-ydre').map((e) => e.getAttribute('data-aaben')),
    }
  })
  console.log(`TRIN${n}:`, JSON.stringify(ud))
}
await b.close()
