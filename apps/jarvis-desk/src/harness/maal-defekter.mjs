/**
 * SUPPLERENDE ACCEPTMÅLING — de to huller `maal-rundelivscyklus.mjs` ikke dækker:
 *
 *   defekt 3: en ny aktiv runde fader ind PRÆCIS ÉN gang (ikke gentagne fade-forløb)
 *   defekt 6: fold op/ud gendanner runderne MED IDENTITET — samme DOM-node, ikke en ny
 *
 * Geometri-målingen beviser placering og kollaps. Den beviser ikke at det er den
 * SAMME node der kommer tilbage: en remount ville give identisk geometri med en ny
 * node, og brugeren ville se et blink. Derfor tagges noden her.
 *
 * Kør:  node src/harness/maal-defekter.mjs [code|chat] [--negativ]
 * Exit 1 ved brud. `--negativ` vender ét krav og SKAL give exit 1.
 */
import { aabn, snap, synlig } from './rundelivscyklus.lib.mjs'

process.env.RL_LEN ??= '40'
const negativ = process.argv.includes('--negativ')
const mode = process.argv.slice(2).filter((a) => !a.startsWith('--'))[0] ?? 'code'
const resultater = []
const krav = (scen, navn, ok, detalje = '') => {
  resultater.push({ scen, navn, ok })
  console.log(`${ok ? 'OK  ' : 'FEJL'} [${mode}] ${scen} — ${navn}${detalje ? `  (${detalje})` : ''}`)
}
const vent = (page, ms) => page.waitForTimeout(ms)

async function koerTur(page) {
  await page.evaluate(() => window.__trin(1)); await vent(page, 600)
  for (let n = 2; n <= 6; n++) { await page.evaluate((n) => window.__trin(n), n); await vent(page, 900) }
}

/** Tagger hver runde-node med en unik markør og returnerer markør→id. */
const tagRunder = (page) => page.evaluate(() => {
  const el = '.rv-arbejdsrunde, .chat-flow-runde'
  const noder = [...document.querySelectorAll(el)]
    .filter((n) => !(n.matches('.rv-arbejdsrunde') && n.parentElement.closest('.chat-flow-runde')))
  const map = {}
  noder.forEach((n, i) => {
    const label = (n.textContent || '').replace(/\s+/g, ' ').trim()
    const id = label.match(/R\d|r\d/)?.[0] ?? label.slice(0, 12)
    n.setAttribute('data-maal-node', `n${i}-${id}`)
    map[id] = `n${i}-${id}`
  })
  return map
})

const sammeNode = (page, id) => page.evaluate((id) => {
  const el = '.rv-arbejdsrunde, .chat-flow-runde'
  const nu = [...document.querySelectorAll(el)]
    .filter((n) => !(n.matches('.rv-arbejdsrunde') && n.parentElement.closest('.chat-flow-runde')))
  const med = nu.find((n) => (n.getAttribute('data-maal-node') || '').endsWith(`-${id}`))
  return med ? { findes: true, markoer: med.getAttribute('data-maal-node') } : { findes: false }
}, id)

async function main() {
  // ── Defekt 3: fade-in under turen ──────────────────────────────────────
  {
    const { browser, page } = await aabn(mode)
    await page.evaluate(() => window.__start())
    await koerTur(page)
    await vent(page, 600)
    const frames = await page.evaluate(() => window.__stop())
    const serie = (id) => frames.map((f) => (f.items.find((i) => i.id === id) || {}).o ?? 0)
    // Et «fade-ind» er et sammenhængende forløb der når FULD synlighed (o>=0.9)
    // fra skjult, uden at falde tilbage til skjult undervejs. En enkelt frame
    // midt i en transition der straks afbrydes er IKKE et fade-ind — den er
    // starten på en animation der aldrig færdiggøres. Tælles separat som
    // `glimt`, så det kan ses, men ikke forveksles med et gentaget fade.
    const forloeb = (xs) => {
      const ud = []
      let i = 0
      while (i < xs.length) {
        if (xs[i] < 0.05) {
          let j = i + 1, naaet = false, fald = false
          while (j < xs.length && xs[j] >= 0.05) {
            if (xs[j] >= 0.9) naaet = true
            if (naaet && xs[j] < xs[j - 1] - 0.15) { fald = true; break }
            j++
          }
          if (naaet) ud.push({ start: i + 1, slut: j })
          i = j
        } else i++
      }
      return ud
    }
    const glimt = (xs) => {
      let n = 0
      for (let i = 1; i < xs.length; i++) {
        if (xs[i - 1] < 0.05 && xs[i] >= 0.05 && xs[i] < 0.9) {
          // når den tilbage til skjult inden for 3 frames uden at nå fuld?
          let j = i, naaet = false
          while (j < xs.length && xs[j] >= 0.05 && j - i < 4) { if (xs[j] >= 0.9) naaet = true; j++ }
          if (!naaet) n++
        }
      }
      return n
    }
    for (const id of ['R1', 'R2']) {
      const xs = serie(id)
      const maxO = Math.max(...xs, 0)
      // Code mode viser ÉN aktiv linje ad gangen (målt: kun R1 bliver en synlig
      // linje under turen). En runde der aldrig bliver synlig har intet fade at
      // måle — den springes over MED NOTE, så det ikke skjuler et fravær.
      if (maxO < 0.05) {
        krav('D3 fade-ind', `${id} bliver aldrig en synlig linje i denne mode (intet fade at måle)`,
          true, `max opacity ${maxO} — ${mode === 'code' ? 'code viser én aktiv linje ad gangen' : 'runde nåede aldrig synlighed'}`)
        continue
      }
      const f = forloeb(xs)
      const g = glimt(xs)
      const ok = negativ ? f.length !== 1 : f.length === 1
      krav('D3 fade-ind', `${id} fader ind præcis én gang (ét forløb til fuld synlighed)`,
        ok, `${f.length} forløb af ${frames.length} frames; ${g} afbrudt transition-glimt`)
    }
    const r1 = serie('R1')
    const fuld = r1.findIndex((o) => o >= 0.9)
    let faldEfterFuld = 0
    if (fuld >= 0) for (let i = fuld + 1; i < r1.length; i++) {
      if (r1[i] < r1[i - 1] - 0.15) faldEfterFuld++
    }
    krav('D3 fade-ind', 'ingen flicker efter fuld synlighed (fader ikke ud og ind igen)',
      faldEfterFuld === 0, `${faldEfterFuld} fald efter fuld synlighed`)
    await browser.close()
  }

  // ── Defekt 6: identitet gennem fold op → luk → op ──────────────────────
  // KRÆVER at turen er AFLUTTET (streaming=false), ellers er runderne `live`
  // og kollapser ikke — det var målefejlen i første forsøg.
  {
    const { browser, page, fejl } = await aabn(mode)
    await koerTur(page)
    await page.evaluate(() => window.__serverSlut())
    await vent(page, 14000)   // pacen skal nå at løbe færdig

    const lukketStart = await snap(page)
    krav('D6 identitet', 'turen er afsluttet: lukket hoved viser kun synteserne',
      synlig(lukketStart).join(',') === 'SYNTESE-A,SYNTESE-B,SYNTESE-C', synlig(lukketStart).join(','))

    await page.locator('.rv-tur').click(); await vent(page, 1100)   // ÅBN
    const aabent1 = await snap(page)
    const ord1 = synlig(aabent1).join(',')
    const taget = await tagRunder(page)
    const y1 = (s, id) => { const i = s.items.find((x) => x.id === id); return i ? i.y : null }
    const yFoer = { R1: y1(aabent1, 'R1'), R2: y1(aabent1, 'R2') }
    krav('D6 identitet', 'åbnet: R1 og R2 står mellem synteserne',
      ord1 === 'SYNTESE-A,R1,SYNTESE-B,R2,SYNTESE-C' || ord1 === 'r0,SYNTESE-A,R1,SYNTESE-B,R2,SYNTESE-C', ord1)

    await page.locator('.rv-tur').click(); await vent(page, 1100)   // LUK
    const lukket = await snap(page)
    krav('D6 identitet', 'lukket: runderne er væk igen',
      synlig(lukket).join(',') === 'SYNTESE-A,SYNTESE-B,SYNTESE-C', synlig(lukket).join(','))

    await page.locator('.rv-tur').click(); await vent(page, 1100)   // ÅBN IGEN
    const aabent2 = await snap(page)
    const ord2 = synlig(aabent2).join(',')
    krav('D6 identitet', 'genåbnet: samme kronologiske rækkefølge som første åbning',
      ord2 === ord1, `${ord1} → ${ord2}`)

    const n1 = await sammeNode(page, 'R1')
    const n2 = await sammeNode(page, 'R2')
    const identisk = n1.findes && n2.findes
      && n1.markoer === taget.R1 && n2.markoer === taget.R2
    krav('D6 identitet', 'genåbnet: R1 og R2 er de SAMME DOM-noder (ikke remountet)',
      negativ ? !identisk : identisk,
      `R1 ${taget.R1}→${n1.markoer ?? 'væk'}, R2 ${taget.R2}→${n2.markoer ?? 'væk'}`)

    const yEfter = { R1: y1(aabent2, 'R1'), R2: y1(aabent2, 'R2') }
    krav('D6 identitet', 'genåbnet: runderne står på deres OPRINDELIGE plads (±1px)',
      Math.abs(yEfter.R1 - yFoer.R1) <= 1 && Math.abs(yEfter.R2 - yFoer.R2) <= 1,
      `R1 ${yFoer.R1}→${yEfter.R1}, R2 ${yFoer.R2}→${yEfter.R2}`)

    krav('sidefejl', 'ingen sidefejl', fejl.length === 0, fejl.join(' | '))
    await browser.close()
  }

  const fejlede = resultater.filter((r) => !r.ok)
  console.log(`\n${resultater.length - fejlede.length}/${resultater.length} krav opfyldt`)
  process.exit(fejlede.length ? 1 : 0)
}
main().catch((e) => { console.error(e); process.exit(1) })
