/**
 * GLIDEMÅLINGEN (21/12-2026) — hele turens forløb set billede for billede, som Bjørn ser det i desk.
 *
 *   npx vite --port 5392 --strictPort &
 *   node src/harness/maal-glid.mjs [scenarie] [ud.json]          # standard N-live-21-12, pace=code
 *   KRAV=1 node src/harness/maal-glid.mjs ...                    # exit 1 hvis et krav brydes
 *
 * Målt i desk (skærmoptagelse, ny session, «kør bash date, skriv 1-25»):
 *   - hovedet «Tænker» tændtes/slukkedes 5 gange på 0,4 s da linjen blev monteret
 *   - ved første indhold skiftede layoutet seks gange på 350 ms: rundelinjen og sætningen sprang nedad,
 *     en «Arbejdet · N output»-række blev sat IND OVER dem, sætningen forsvandt, alt foldedes
 *   - slutsvaret gik BAGLÆNS: 22 linjer → 18 → 23 mens layoutet svingede ±28 px seks gange på ét sekund
 *   - den aktive rundelinje stod pludseligt der (opacity 1 i første billede) i stedet for at glide eller fade ind
 *
 * Kravene herunder er de SAMME fire oplevelser vendt om til noget der kan fejle. Tallene er valgt så de
 * adskiller «blinker/hopper» fra «glider», ikke så de passer til den nuværende kode.
 */
import { chromium } from 'playwright'
import { writeFileSync } from 'node:fs'
import { SCENARIER_LIVE, SCENARIER } from './livscyklus.scripts.mjs'

const navn = process.argv[2] ?? 'N-live-21-12'
const ud = process.argv[3]
const url = process.env.KONT_URL ?? 'http://localhost:5392/src/harness/kontinuitet.html'
const pace = process.env.PACE ?? 'code'
const script = SCENARIER_LIVE[navn] ?? SCENARIER[navn]
if (!script) { console.error('ukendt scenarie', navn); process.exit(2) }

const b = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const p = await b.newPage({ viewport: { width: 900, height: 800 } })
await p.goto(`${url}?pace=${pace}&rk=1&h=420&hist=0`, { waitUntil: 'networkidle' })
await p.waitForSelector('#scroll')
await p.evaluate((s) => window.__spil(s), script)
const dump = await p.evaluate(() => window.__dump())
await b.close()
if (ud) writeFileSync(ud, JSON.stringify(dump))

export function maal(dump) {
  const F = dump.frames
  const t0 = F[0].t
  const rel = (t) => Math.round(t - t0)
  const res = { billeder: F.length, varighedMs: rel(F[F.length - 1].t) }

  // 1) HOVEDETS FLIMMER: hvor mange gange skifter hovedet mellem synligt (o > 0,5) og usynligt de første 4 s?
  let sidste = null, flip = 0; const flipTider = []
  for (const f of F) {
    if (rel(f.t) > 4000) break
    const syn = !!f.head && f.head.o > 0.5 && f.head.h > 4
    if (sidste !== null && syn !== sidste) { flip++; flipTider.push(rel(f.t)) }
    sidste = syn
  }
  res.hoved = { flip, flipTider: flipTider.slice(0, 12) }
  // hovedets indgang: fra første billede med h > 4 — hvor mange billeder tager det at nå fuld opacity?
  const hh = F.findIndex((f) => f.head && f.head.h > 4)
  if (hh >= 0) {
    const o0 = F[hh].head.o
    let n = 0
    for (let i = hh; i < F.length && F[i].head && F[i].head.o < 0.95 && n < 200; i++) n++
    res.hoved.foersteOpacity = o0; res.hoved.billederTilFuld = n
  }

  // 2) RUNDELINJENS INDGANG: opacity i første billede hvor den findes, og hvor mange billeder den tager at nå fuld.
  const runder = new Map()
  F.forEach((f, i) => f.items.filter((x) => x.k === 'runde').forEach((x) => { if (!runder.has(x.id)) runder.set(x.id, { i, o: x.o, y: x.y, lab: x.lab }) }))
  res.rundelinjer = [...runder.entries()].map(([id, r]) => {
    let n = 0
    for (let k = r.i; k < F.length; k++) {
      const it = F[k].items.find((x) => x.id === id)
      if (!it || it.o >= 0.95) break
      n++
    }
    return { id, tMs: rel(F[r.i].t), foersteOpacity: r.o, billederTilFuld: n, lab: r.lab }
  })

  // 3) HOP: lodret flytning af et element mellem to billeder, uden at det er voksende tekst i bunden.
  const hop = []
  for (let i = 1; i < F.length; i++) {
    const A = F[i - 1], B = F[i]
    for (const x of B.items) {
      const a = A.items.find((y) => y.id === x.id)
      if (!a) continue
      const dy = x.y - a.y
      if (Math.abs(dy) > 6) hop.push({ tMs: rel(B.t), k: x.k, lab: (x.lab ?? '').slice(0, 24), dy: Math.round(dy * 10) / 10 })
    }
    if (A.head && B.head && B.head.h > 4 && A.head.h > 4 && Math.abs(B.head.y - A.head.y) > 6) hop.push({ tMs: rel(B.t), k: 'hoved', lab: B.head.txt, dy: Math.round((B.head.y - A.head.y) * 10) / 10 })
  }
  res.hop = { antal: hop.length, stoerste: hop.sort((a, b) => Math.abs(b.dy) - Math.abs(a.dy)).slice(0, 8) }

  // 4) FORSVUNDET INDHOLD: et element der var tydeligt synligt (o > 0,6) og så er VÆK i næste billede uden at have faded.
  const vaek = []
  for (let i = 1; i < F.length; i++) {
    for (const a of F[i - 1].items) {
      if (a.o > 0.6 && a.vh > 4 && !F[i].items.some((y) => y.id === a.id)) vaek.push({ tMs: rel(F[i].t), k: a.k, lab: (a.lab ?? '').slice(0, 30), oSidst: a.o })
    }
  }
  res.forsvundet = { antal: vaek.length, liste: vaek.slice(0, 8) }

  // 5) TEKST BAGLÆNS: længden af en tekstblok (syntese/svar) må aldrig falde mellem to billeder.
  const tilbage = []
  const sidstLen = new Map()
  for (const f of F) {
    for (const x of f.items) {
      if (x.k !== 'syntese' && x.k !== 'svar') continue
      const prev = sidstLen.get(x.id)
      if (prev !== undefined && x.len < prev - 2) tilbage.push({ tMs: rel(f.t), k: x.k, fra: prev, til: x.len })
      sidstLen.set(x.id, x.len)
    }
  }
  res.tekstBaglaens = { antal: tilbage.length, stoerste: tilbage.sort((a, b) => (b.fra - b.til) - (a.fra - a.til)).slice(0, 6) }
  // samlet synlig tekst på tværs af id'er (fanger også at en blok afløses af en kortere)
  let maxTot = 0, regTot = 0; const regTider = []
  for (const f of F) {
    const tot = f.items.filter((x) => (x.k === 'syntese' || x.k === 'svar') && x.o > 0.15).reduce((s, x) => s + x.len, 0)
    if (tot < maxTot - 6) { regTot = Math.max(regTot, maxTot - tot); if (regTider.length < 6) regTider.push({ tMs: rel(f.t), fra: maxTot, til: tot }) }
    maxTot = Math.max(maxTot, tot)
  }
  res.samletTekst = { stoerstFald: regTot, eksempler: regTider }

  // 6) SVARHØJDE: svaret (.rv-svar) må ikke blive lavere mens turen kører.
  let maxH = 0, faldH = 0
  for (const f of F) { if (f.svarH < maxH - 12) faldH = Math.max(faldH, maxH - f.svarH); maxH = Math.max(maxH, f.svarH) }
  res.svarHoejde = { stoerstFald: Math.round(faldH * 10) / 10 }
  return res
}

export const KRAV = [
  ['hovedet flimrer højst 1 gang (tænd én gang)', (r) => r.hoved.flip <= 1],
  ['hovedet fader ind (>= 3 billeder fra første synlighed til fuld opacity)', (r) => (r.hoved.billederTilFuld ?? 0) >= 3],
  ['hver rundelinje fader/glider ind (første opacity < 0,6, >= 3 billeder til fuld)', (r) => r.rundelinjer.every((x) => x.foersteOpacity < 0.6 && x.billederTilFuld >= 3)],
  ['intet element springer mere end 24 px mellem to billeder', (r) => r.hop.stoerste.every((x) => Math.abs(x.dy) <= 24)],
  ['intet tydeligt synligt indhold forsvinder pludseligt', (r) => r.forsvundet.antal === 0],
  ['en tekstblok bliver aldrig kortere', (r) => r.tekstBaglaens.antal === 0],
  ['den samlede synlige tekst går aldrig baglæns', (r) => r.samletTekst.stoerstFald <= 6],
]

const r = maal(dump)
console.log(JSON.stringify(r, null, 1))
let brudt = 0
console.log('\nKRAV')
for (const [tekst, fn] of KRAV) { const ok = fn(r); if (!ok) brudt++; console.log(ok ? '  ok   ' : '  BRUDT', tekst) }
console.log(`\n${KRAV.length - brudt}/${KRAV.length} krav opfyldt`)
if (process.env.KRAV === '1' && brudt) process.exit(1)
