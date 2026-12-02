/**
 * ANALYSE af den aktive rundelinjes livscyklus mod runtime (2/12-2026). Læser en optagelse fra `kontinuitet.tsx` (`frames` = DOM pr. billede, `log` = hvad
 * runtime sendte, begge på samme ur) og dømmer tre ting:
 *
 *   TOMRUM       tidsrum midt i turen uden en aktiv rundelinje, uden at en syntese skrives og uden en linje der er ved at overdrage
 *   FOR TIDLIGT  en linje mistede sin aktive tilstand FØR efterfølgerens første synlige tegn (negativ forskel)
 *   ALDRIG AKTIV en linje der aldrig var aktiv, selvom efterfølgerens første synlige tegn kom mere end 150 ms efter at linjen blev født
 *                (en linje født med synlig efterfølger er en lovlig, øjeblikkelig overdragelse)
 *
 *   node livscyklus.analyse.mjs <optagelse.json> [--json]
 */
import { readFileSync } from 'node:fs'
export function analyser(d) {
  const t0 = d.t0
  const T = (f) => f.t - t0
  const frames = d.frames
  const log = d.log.map((l) => ({ ...l, t: l.t - (l.rel ? 0 : t0) }))
  // runtime-hændelser med tid (log.t er performance.now() i harnessen)
  const rt = d.log.map((l) => ({ t: (l.t ?? 0) - t0, kind: l.kind, mark: l.mark })).filter((x) => x.kind || x.mark)
  const slut = rt.find((x) => x.mark === 'message_stop')?.t ?? T(frames.at(-1))
  const start = rt.find((x) => x.mark === 'tur-start')?.t ?? 0
  // syntese-vækst pr. frame
  const synLen = new Map(); const skriverAt = []
  for (const f of frames) {
    let skriver = false
    for (const i of f.items) if (i.k === 'syntese' || i.k === 'svar') { const prev = synLen.get(i.id) ?? 0; const len = i.len ?? i.tail ?? 0; if (len > prev) skriver = true; synLen.set(i.id, len) }
    skriverAt.push(skriver)
  }
  // TOMRUM pr. INTERVAL mellem to optagne billeder (harnessen optager hvert billede, appen kun ændringer — et langt stille stykke er ÉT interval). En syntese der er
  // vokset tæller som «skriver» i 250 ms efter væksten; derefter er tidsrummet et tomrum, hvis intet er aktivt eller ved at overdrage.
  const tomrum = []
  let sidsteVaekst = -1e9
  for (let k = 0; k < frames.length; k++) {
    const f = frames[k]; const fra = T(f); const til = k + 1 < frames.length ? T(frames[k + 1]) : slut
    if (skriverAt[k]) sidsteVaekst = fra
    const a = Math.max(fra, start + 700, sidsteVaekst + 250), z = Math.min(til, slut)
    if (z <= a) continue
    const runder = f.items.filter((i) => i.k === 'runde')
    if (runder.some((i) => i.aktiv) || runder.some((i) => i.state === 'settling')) continue
    const sidste = tomrum.at(-1)
    if (sidste && Math.abs(sidste.til - a) < 1) sidste.til = z
    else tomrum.push({ fra: a, til: z, ingenLinjerEndnu: runder.length === 0 })
  }
  const lange = tomrum.filter((g) => g.til - g.fra >= 400).map((g) => {
    const sidste = rt.filter((x) => x.t <= g.fra).at(-1)
    return { fraMs: Math.round(g.fra), varMs: Math.round(g.til - g.fra), ingenLinjer: g.ingenLinjerEndnu, sidsteRuntime: sidste ? (sidste.mark ?? sidste.kind) : null }
  })
  // pr. node. «Efter» = længere nede i dokumentet: harnessens billeder er grupperet pr. art og bærer `y`; appens billeder står i DOM-rækkefølge uden `y`.
  const efter = (f, i, x) => (i.y != null && x.y != null ? x.y > i.y : f.items.indexOf(x) > f.items.indexOf(i))
  const synlig = (x) => (x.k === 'syntese' || x.k === 'svar') && (x.len ?? x.tail ?? 0) > 0
  const noder = new Map()
  // Appens optager gemmer kun billeder ved ÆNDRING: en tilstand gælder derfor til næste optagne billede, ikke kun i det billede den blev set (ellers ser en rolig, aktiv linje ud til at forsvinde for tidligt).
  frames.forEach((f, k) => { const t = T(f); const til = k + 1 < frames.length ? T(frames[k + 1]) : slut
    for (const i of f.items.filter((x) => x.k === 'runde')) {
      let n = noder.get(i.id); if (!n) { n = { id: i.id, rid: i.rid, foedt: t, aktivFoerst: null, aktivSidst: null }; noder.set(i.id, n) }
      if (i.aktiv) { n.aktivFoerst ??= t; n.aktivSidst = til }
      // efterfølgerens første synlige tegn (en syntese med indhold, længere nede end linjen)
      if (n.succT == null && f.items.some((x) => synlig(x) && efter(f, i, x))) n.succT = t
    } })
  const liste = [...noder.values()].sort((a, b) => a.foedt - b.foedt)
  const forTidligt = liste.filter((n) => n.succT != null && n.aktivSidst != null && n.aktivSidst < n.succT - 120).map((n) => ({ id: n.id, rid: String(n.rid).slice(-9), tidligtMs: Math.round(n.succT - n.aktivSidst) }))
  // En linje der aldrig var aktiv, selvom efterfølgerens første synlige tegn først kom MERE end 150 ms efter at linjen blev født (ellers er det en lovlig, øjeblikkelig overdragelse).
  const aldrigAktiv = liste.filter((n) => n.aktivFoerst == null && (n.succT == null || n.succT - n.foedt > 150)).map((n) => ({ id: n.id, rid: String(n.rid).slice(-9), foedtMs: Math.round(n.foedt) }))
  const korteTomrum = tomrum.filter((g) => g.til - g.fra < 400).length
  return { turMs: Math.round(slut - start), noder: liste.length, tomrum: lange, antalKorteTomrum: korteTomrum, samletTomrumMs: Math.round(lange.reduce((a, g) => a + g.varMs, 0)), forTidligt, aldrigAktiv }
}
if (process.argv[1]?.endsWith('livscyklus.analyse.mjs') && process.argv[2]) {
  const r = analyser(JSON.parse(readFileSync(process.argv[2])))
  console.log(JSON.stringify(r, null, process.argv.includes('--json') ? 0 : 1))
}
