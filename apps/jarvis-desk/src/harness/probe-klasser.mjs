import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 1200 } })
await p.goto('http://localhost:5299/src/harness/rundelivscyklus.html?mode=code&len=6', { waitUntil: 'networkidle' })
await p.waitForTimeout(500)
await p.evaluate(() => window.__trin(3))
await p.waitForTimeout(700)
const ud = await p.evaluate(() => {
  const alle = [...document.querySelectorAll('*')]
  const klasser = new Set()
  alle.forEach((e) => e.classList.forEach((c) => klasser.add(c)))
  const synlige = alle.filter((e) => {
    const r = e.getBoundingClientRect()
    return r.height > 2 && getComputedStyle(e).display !== 'none'
  }).map((e) => ({
    cls: [...e.classList].join('.'),
    h: Math.round(e.getBoundingClientRect().height),
    o: Number(getComputedStyle(e).opacity),
    attrs: [...e.attributes].filter((a) => a.name.startsWith('data-')).map((a) => a.name + '=' + a.value).join(','),
    tekst: (e.textContent || '').trim().slice(0, 40),
  })).filter((x) => x.cls)
  return { klasser: [...klasser].sort(), synlige: synlige.slice(0, 40) }
})
console.log('=== ALLE KLASSER ===')
console.log(ud.klasser.join(' | '))
console.log('\n=== SYNLIGE ELEMENTER (h>2) ===')
ud.synlige.forEach((x) => console.log(`  ${x.cls} h=${x.h} o=${x.o} [${x.attrs}] "${x.tekst}"`))
await b.close()
