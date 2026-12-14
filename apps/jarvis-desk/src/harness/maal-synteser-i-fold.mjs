import { chromium } from 'playwright'

const b = await chromium.launch()
const p = await b.newPage()
const fejl = []
p.on('pageerror', (e) => fejl.push(String(e)))
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code', { waitUntil: 'networkidle' })
await p.waitForTimeout(400)

const snapshot = () => p.evaluate(() => {
  const gruppe = document.querySelector('.chat-flow-gruppe-ydre')
  const svar = document.querySelector('.rv-svar')
  const tekst = (el) => (el?.textContent ?? '').trim()
  const iGruppe = (ord) => {
    if (!gruppe) return null
    return Array.from(gruppe.querySelectorAll('*')).some((n) => tekst(n).includes(ord) && n.children.length === 0)
  }
  const iSvar = (ord) => {
    if (!svar) return null
    return Array.from(svar.querySelectorAll('*')).some((n) => tekst(n).includes(ord) && n.children.length === 0)
  }
  return {
    gruppeFindes: !!gruppe,
    aaben: gruppe?.getAttribute('data-aaben'),
    gruppeHoejde: gruppe ? Math.round(gruppe.getBoundingClientRect().height * 100) / 100 : null,
    rows: gruppe ? getComputedStyle(gruppe).gridTemplateRows : null,
    A_i_gruppe: iGruppe('SYNTESE-A'), B_i_gruppe: iGruppe('SYNTESE-B'), C_i_gruppe: iGruppe('SYNTESE-C'),
    A_i_svar: iSvar('SYNTESE-A'), B_i_svar: iSvar('SYNTESE-B'), C_i_svar: iSvar('SYNTESE-C'),
    runder: Array.from(document.querySelectorAll('.rv-sen-runde')).map((r) => Math.round(r.getBoundingClientRect().height)),
  }
})

for (const trin of [3, 5, 6]) {
  await p.evaluate((n) => window.__trin(n), trin)
  await p.waitForTimeout(700)
  console.log(`TRIN ${trin}:`, JSON.stringify(await snapshot()))
}

// terminal: serveren melder slut
await p.evaluate(() => window.__serverSlut())
await p.waitForTimeout(900)
console.log('SLUT:', JSON.stringify(await snapshot()))

// åbn foldet manuelt
const knap = await p.$('.chat-flow-gruppe-ydre [role="button"], .chat-flow-gruppe-ydre button, .rv-tur')
if (knap) { await knap.click(); await p.waitForTimeout(700) }
console.log('EFTER KLIK:', JSON.stringify(await snapshot()))
console.log('PAGEERRORS:', fejl.length ? fejl.slice(0, 3) : 'ingen')
await b.close()
