/**
 * Rundens faktiske livscyklus (log) mod dens visuelle fremkomst (DOM pr. frame). Registrerer, dømmer ikke.
 *   node rundeliv.analyse.mjs <data.json> [...]
 *
 * Pr. DOM-rundenode: første frame, første tilstand, tilstandsforløb (active → settling → settled) med varighed,
 * rid (data-round-id) og dens skift, tid som synlig AKTIV linje (state active og opacity > 0,5), samt hvornår den blev
 * mekanisk færdig i DOM. Mod sandheden fra loggen: værktøjsstart, værktøjsfærdig, round_complete, tænkeintervaller, syntesernes
 * første/sidste delta. Plus: tid under tænkning uden aktiv linje, og tid uden nogen synlig aktivitet.
 */
import { readFileSync } from 'node:fs'
const r0 = (n) => Math.round(n)
for (const fil of process.argv.slice(2)) {
  const d = JSON.parse(readFileSync(fil))
  const t0 = d.t0
  const mk = d.log.filter((l) => l.mark).map((l) => ({ t: l.t - t0, m: l.mark }))
  const T = (m) => mk.find((x) => x.m === m)?.t
  const F = d.frames.map((f) => ({ t: f.t - t0, it: f.items, venter: f.venter, head: f.head, gruppe: f.gruppe }))
  console.log(`\n=== ${d.meta?.script ?? d.spec} / ${d.pace} — ${F.length} frames, fejl ${d.fejl.length} ===`)
  // Sandhed
  const runder = [...new Set(mk.filter((x) => /^R\d+:tool-start$/.test(x.m)).map((x) => x.m.split(':')[0]))]
  const tanker = [...new Set(mk.filter((x) => /^T\d+:tanke-start$/.test(x.m)).map((x) => x.m.split(':')[0]))]
  const syn = [...new Set(mk.filter((x) => /^S\d+:blok-start$/.test(x.m)).map((x) => x.m.split(':')[0]))]
  const sandhed = []
  for (const r of runder)
    sandhed.push(
      `${r}: start ${r0(T(r + ':tool-start'))} · færdig ${r0(T(r + ':tool-faerdig'))} · round_complete ${T(r + ':round_complete') != null ? r0(T(r + ':round_complete')) : '—'}`,
    )
  for (const t of tanker) sandhed.push(`${t}: tænker ${r0(T(t + ':tanke-start'))}–${r0(T(t + ':tanke-slut'))}`)
  for (const s of syn) sandhed.push(`${s}: leveres ${r0(T(s + ':foerste-delta'))}–${r0(T(s + ':sidste-delta'))}`)
  console.log('SANDHED (log, ms fra tur-start):\n  ' + sandhed.join('\n  '))
  // Rundenoder
  const noder = new Map()
  for (const f of F)
    for (const i of f.it) {
      if (i.k !== 'runde') continue
      let n = noder.get(i.id)
      if (!n) {
        n = {
          id: i.id,
          foerst: f.t,
          sidst: f.t,
          rid: [],
          state: [],
          aktivMs: 0,
          mekFoerst: null,
          lab: i.lab,
          labSidst: i.lab,
          kon: null,
          o0: i.o,
          trin: i.trin,
          iFold0: i.iFold,
        }
        noder.set(i.id, n)
      }
      const dt = n.sidstT != null ? f.t - n.sidstT : 0
      n.sidstT = f.t
      n.sidst = f.t
      if (n.rid.at(-1)?.v !== i.rid) n.rid.push({ t: f.t, v: i.rid })
      if (n.state.at(-1)?.v !== i.state) n.state.push({ t: f.t, v: i.state })
      if (i.state === 'active' && i.o > 0.5) n.aktivMs += dt
      if (i.mekFaerdig && n.mekFoerst == null) n.mekFoerst = f.t
      n.labSidst = i.lab
      n.trinSidst = i.trin
    }
  console.log(
    'DOM-RUNDENODER (' + noder.size + ' mod ' + runder.length + ' kald' + (tanker.length ? ', ' + tanker.length + ' tankeblokke' : '') + '):',
  )
  for (const n of noder.values()) {
    const forl = n.state.map((s) => `${s.v}@${r0(s.t)}`).join(' → ')
    const rid = n.rid.map((x) => `${x.v}@${r0(x.t)}`).join(' ⇒ ')
    console.log(
      `  node ${n.id}: først ${r0(n.foerst)} · aktiv synlig ${r0(n.aktivMs)} ms · mek.færdig i DOM ${n.mekFoerst != null ? r0(n.mekFoerst) : '—'}${n.rid.length > 1 ? ' · RID SKIFTER' : ''}\n    forløb: ${forl}\n    rid: ${rid} · label «${n.lab}» → «${n.labSidst}» · trin ${n.trin}→${n.trinSidst}`,
    )
  }
  // Remount: samme rid på flere noder
  const perRid = new Map()
  for (const n of noder.values())
    for (const x of n.rid) {
      if (!x.v) continue
      perRid.set(x.v, (perRid.get(x.v) ?? new Set()).add(n.id))
    }
  const rem = [...perRid.entries()].filter(([, s]) => s.size > 1)
  console.log(`  remounts (samme rid, flere noder): ${rem.length ? rem.map(([k, s]) => k + '×' + s.size).join(', ') : 'ingen'}`)
  // Tænkning uden synlig aktiv linje, og tid uden nogen aktivitet
  const intervaller = tanker.map((t) => [T(t + ':tanke-start'), T(t + ':tanke-slut')])
  const aktivNu = (f) => f.it.some((i) => i.k === 'runde' && i.state === 'active' && i.o > 0.5) || f.venter
  let tankeMs = 0,
    tankeUdenMs = 0
  for (let k = 1; k < F.length; k++) {
    const dt = F[k].t - F[k - 1].t
    if (intervaller.some(([a, b]) => F[k].t >= a && F[k].t <= b)) {
      tankeMs += dt
      if (!aktivNu(F[k])) tankeUdenMs += dt
    }
  }
  if (tanker.length) console.log(`TÆNKNING: ${r0(tankeMs)} ms i alt, heraf ${r0(tankeUdenMs)} ms uden synlig aktiv rundelinje`)
  // Aktivitet: aktiv linje, tekstvækst inden for 250 ms, eller venter-ring
  const len = (f) => f.it.reduce((s, i) => s + (i.k === 'syntese' || i.k === 'svar' ? (i.len ?? 0) : 0), 0)
  let sidstV = 0,
    sidstVt = F[0].t,
    tom = 0,
    tomMax = 0,
    run = 0
  const slut = T('message_stop') ?? F.at(-1).t
  for (let k = 1; k < F.length; k++) {
    const dt = F[k].t - F[k - 1].t
    if (F[k].t > slut) break
    const l = len(F[k])
    if (l > sidstV) {
      sidstV = l
      sidstVt = F[k].t
    }
    const aktiv = aktivNu(F[k]) || F[k].t - sidstVt < 250
    if (!aktiv) {
      tom += dt
      run += dt
      tomMax = Math.max(tomMax, run)
    } else run = 0
  }
  console.log(`STILHED (hverken aktiv linje, ring eller tekstvækst ≤250 ms) før message_stop: ${r0(tom)} ms, længste ${r0(tomMax)} ms`)
}
