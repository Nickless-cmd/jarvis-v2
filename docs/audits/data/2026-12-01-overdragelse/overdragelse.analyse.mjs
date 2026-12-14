/**
 * OVERDRAGELSE-MÅLING — fem tidspunkter pr. runde mod dens EGEN syntese (per-node).
 *
 * Knytning: hver runde-node identificeres ved `rid` (autoritativ `<run>:round:<n>` når `rk=1`).
 * Syntesen knyttes til runden ved tidsmæssig nærhed: den syntese-node hvis len først bliver > 0
 * EFTER rundens `round_complete` og FØR næste rundes start.
 *
 * Tidspunkter:
 *   modtaget  — loggens `S{n}:foerste-delta` (serveren leverer syntesen)
 *   paced     — første frame hvor syntese-noden har len > 0 (pacerens cursor)
 *   synligt   — første frame hvor syntesens FØRSTE ord har egen opacity > 0,05 (ordanimationen maler)
 *   afvikStart— første frame hvor DENNE rundes ikon/ur falder under 0,9 (faden begynder)
 *   afvikSlut — første frame hvor DENNE rundes ikon/ur er under 0,05 (faden er færdig)
 *
 * Præcision: DOM samples pr. requestAnimationFrame (~16,7 ms); loggen er performance.now() i reduceren.
 */
import { readFileSync } from 'node:fs'
const r0 = (n) => Math.round(n)
for (const fil of process.argv.slice(2)) {
  const d = JSON.parse(readFileSync(fil))
  const t0 = d.t0
  const mk = d.log.filter((l) => l.mark).map((l) => ({ t: l.t - t0, m: l.mark }))
  const T = (m) => mk.find((x) => x.m === m)?.t
  console.log(`\n=== ${d.meta?.script ?? d.spec} / ${d.pace} — ${d.frames.length} frames ===`)
  const runder = [...new Set(mk.filter((x) => /^R\d+:tool-start$/.test(x.m)).map((x) => x.m.split(':')[0]))].sort()
  const syn = [...new Set(mk.filter((x) => /^S\d+:blok-start$/.test(x.m)).map((x) => x.m.split(':')[0]))].sort()
  console.log('SANDHED (ms fra tur-start):')
  for (const r of runder) console.log(`  ${r}: start ${r0(T(r + ':tool-start'))} · færdig ${r0(T(r + ':tool-faerdig'))} · round_complete ${T(r + ':round_complete') != null ? r0(T(r + ':round_complete')) : '—'}`)
  for (const s of syn) console.log(`  ${s}: foerste-delta ${r0(T(s + ':foerste-delta'))} · sidste-delta ${r0(T(s + ':sidste-delta'))}`)

  // Per runde-node: saml dens tilstandsforløb (ikon/ur) over tid.
  // rundeNodes: rid -> { foerst, afvikStart, afvikSlut }
  const rundeNodes = new Map()
  for (const f of d.frames) {
    const ft = f.t - t0
    for (const it of f.items) {
      if (it.k !== 'runde') continue
      const rid = it.rid
      let n = rundeNodes.get(rid)
      if (!n) { n = { foerst: ft, afvikStart: null, afvikSlut: null }; rundeNodes.set(rid, n) }
      const ikon = it.ikonO, ur = it.urO
      const fader = (ikon != null && ikon < 0.9) || (ur != null && ur < 0.9)
      if (fader && n.afvikStart == null) n.afvikStart = ft
      const ferdig = (ikon == null || ikon < 0.05) && (ur == null || ur < 0.05)
      if (ferdig && n.afvikStart != null && n.afvikSlut == null) n.afvikSlut = ft
    }
  }

  // Syntese-noder: knyt til runde via tid. For hver syntese S{i} finder vi dens
  // paced/synligt tidspunkter; runden er R{i} (samme indeks).
  const synTider = new Map()
  for (let i = 0; i < syn.length; i++) {
    const s = syn[i]
    const modtaget = T(s + ':foerste-delta')
    let paced = null, synlig = null
    for (const f of d.frames) {
      const ft = f.t - t0
      for (const it of f.items) {
        if (it.k !== 'syntese' && it.k !== 'svar') continue
        if (it.len > 0 && paced == null) paced = ft
        if (it.foersteOrdO != null && it.foersteOrdO > 0.05 && synlig == null) synlig = ft
      }
      if (synlig != null) break
    }
    synTider.set(s, { modtaget, paced, synlig })
  }

  for (let i = 0; i < runder.length; i++) {
    const r = runder[i]
    const s = syn[i]
    if (!s) continue
    const st = synTider.get(s)
    // find rundenoden for denne runde: i rk-mode er rid `<run>:round:<i>`
    // Fallback: tag runde-node hvis foerst ligger mellem R{i}'s start og næste rundes start.
    const rStart = T(r + ':tool-start')
    const rNext = i + 1 < runder.length ? T(runder[i + 1] + ':tool-start') : Infinity
    let node = null
    for (const [rid, n] of rundeNodes) {
      if (rid && String(rid).includes(`:round:${i}`)) { node = n; break }
    }
    if (!node) {
      // fallback: node født i vindue [rStart, rNext)
      let best = null
      for (const [rid, n] of rundeNodes) {
        if (n.foerst >= rStart && n.foerst < rNext) { best = n; break }
      }
      node = best
    }
    if (!node) { console.log(`\n  ${r} → ${s}: INGEN runde-node fundet`); continue }
    const fmt = (v) => (v == null ? '—' : r0(v))
    const dMod = (v) => (v != null && st.modtaget != null ? r0(v - st.modtaget) : '—')
    console.log(`\n  ${r} → ${s}:`)
    console.log(`    modtaget tegn      : ${fmt(st.modtaget)}`)
    console.log(`    pacede tegn (len>0): ${fmt(st.paced)}   (Δ ${dMod(st.paced)} ms)`)
    console.log(`    SYNLIGT tegn (ord) : ${fmt(st.synlig)}   (Δ ${dMod(st.synlig)} ms)`)
    console.log(`    afvikling START    : ${fmt(node.afvikStart)}   (Δ modtaget ${dMod(node.afvikStart)} ms · Δ synligt ${node.afvikStart != null && st.synlig != null ? r0(node.afvikStart - st.synlig) : '—'} ms)`)
    console.log(`    afvikling SLUT     : ${fmt(node.afvikSlut)}   (varighed ${node.afvikStart != null && node.afvikSlut != null ? r0(node.afvikSlut - node.afvikStart) : '—'} ms)`)
  }
}
