import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 1200 } })
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code&len=6', { waitUntil: 'networkidle' })
await p.waitForTimeout(500)

const maal = () => p.evaluate(() => {
  const tekst = document.querySelectorAll('.rv-svar-tekst, .chat-flow-answer-text, .rv-mellem')
  let svarLen = 0
  tekst.forEach((e) => { svarLen += e.textContent.trim().length })
  const runder = [...document.querySelectorAll('.rv-runde, .rv-sen-runde, .rv-historisk-runde')]
    .map((e) => ({
      k: e.className.split(' ')[0],
      h: Math.round(e.getBoundingClientRect().height),
      o: Number(getComputedStyle(e).opacity),
      aktiv: e.hasAttribute('data-aktiv-runde') || e.getAttribute('data-aaben') === 'true',
      skjult: e.getAttribute('data-pacing-skjult') !== null,
    }))
    .filter((r) => r.h > 0 || r.o > 0)
  return { svarLen, runder }
})

// trin 3: SYNTESE-A + R1 er sidst
await p.evaluate(() => window.__trin(3))
await p.waitForTimeout(600)
console.log('TRIN3 (R1 sidst):', JSON.stringify(await maal()))

// trin 4: SYNTESE-B ankommer — rundelinjen maa IKKE staa fremme mens den skrives
await p.evaluate(() => window.__trin(4))
const prove = []
for (let i = 0; i < 40; i++) {
  prove.push(await maal())
  await p.waitForTimeout(100)
}
const voksende = prove.filter((x, i) => i > 0 && x.svarLen > prove[i - 1].svarLen)
const medRunde = voksende.filter((x) => x.runder.length > 0)
console.log('TRIN4 frames med voksende syntese:', voksende.length)
console.log('heraf frames hvor en rundelinje STAAR FREMME:', medRunde.length)
console.log('eksempel:', JSON.stringify(voksende.slice(0, 3)))
console.log('foerste:', JSON.stringify(prove[0]), 'sidste:', JSON.stringify(prove[prove.length - 1]))
await b.close()
