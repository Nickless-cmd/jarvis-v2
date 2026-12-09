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

  // ── Syntese-noder: PER DOM-NODE, ikke per frame ──────────────────────
  //
  // Første udgave tog «første frame hvor EN syntese-node har len>0». Det gav
  // S0's tal for alle runder, fordi S0's node stadig stod i DOM'en. Hver node
  // holdes derfor for sig, nøglet på dens DOM-id (WeakMap → nyt id ved
  // remount), og knyttes til sin S{i} ved at matche fødslen til nærmeste
  // `foerste-delta`.
  const noder = new Map()
  for (const f of d.frames) {
    const ft = f.t - t0
    for (const it of f.items) {
      if (it.k !== 'syntese' && it.k !== 'svar') continue
      if (it.id == null) continue
      let n = noder.get(it.id)
      if (!n) {
        n = { id: it.id, k: it.k, foerst: ft, foersteLen: null, foersteSynligt: null,
              maksLen: 0, maksSynligt: 0, fuldt: null, kollaps: null }
        noder.set(it.id, n)
      }
      const vis = it.synligt ?? 0
      if (it.len > 0 && n.foersteLen == null) n.foersteLen = ft
      if (vis > 0 && n.foersteSynligt == null) n.foersteSynligt = ft
      if (vis > 0 && (it.vh ?? 0) <= 1 && n.kollaps == null) n.kollaps = ft
      if (it.len > n.maksLen) n.maksLen = it.len
      if (vis > n.maksSynligt) n.maksSynligt = vis
      if (it.len > 0 && vis >= it.len && n.fuldt == null) n.fuldt = ft
    }
  }
  const nodeListe = [...noder.values()].sort((a, b) => a.foerst - b.foerst)

  // Hvor mange DISTINKTE syntese-noder sås i alt? Et remount giver et nyt
  // DOM-id for samme logiske node, altså flere id'er end der er synteser.
  console.log(`\nDOM-IDENTITET: ${nodeListe.length} distinkte syntese-noder set, ${syn.length} synteser i turen`)
  console.log(`  ${nodeListe.length === syn.length ? 'OK — ingen remount' : 'AFVIGELSE — ' + (nodeListe.length - syn.length) + ' ekstra node-id(er), altså remount'}`)

  for (let i = 0; i < runder.length; i++) {
    const r = runder[i]
    const s = syn[i]
    if (!s) continue
    const st = nodeListe[i] ?? { foersteLen: null, foersteSynligt: null, fuldt: null, kollaps: null, maksLen: 0, maksSynligt: 0 }
    const rStart = T(r + ':tool-start')
    const rNext = i + 1 < runder.length ? T(runder[i + 1] + ':tool-start') : Infinity
    let node = null
    for (const [, n] of rundeNodes) {
      if (String(n.rid ?? '').includes(`:round:${i}`)) { node = n; break }
    }
    if (!node) {
      for (const [, n] of rundeNodes) if (n.foerst >= rStart && n.foerst < rNext) { node = n; break }
    }
    const fmt = (v) => (v == null ? '—' : r0(v))
    const dMod = (v) => (v != null && T(s + ':foerste-delta') != null ? r0(v - T(s + ':foerste-delta')) : '—')
    const modtaget = T(s + ':foerste-delta')
    console.log(`\n  ${r} → ${s}:`)
    console.log(`    ── DE OTte BEGIVENHEDER, HVER FOR SIG ──`)
    console.log(`    1 syntesetekst ankommer i kilden : ${fmt(modtaget)}`)
    console.log(`    2 FOERSTE SYNLIGE TEGN (malet)   : ${fmt(st.foersteSynligt)}   (Δ fra kilden ${dMod(st.foersteSynligt)} ms)`)
    console.log(`    3 aktiv rundelinje afleveret     : ${fmt(node?.afvikStart)}   (Δ fra synligt tegn ${node?.afvikStart != null && st.foersteSynligt != null ? r0(node.afvikStart - st.foersteSynligt) : '—'} ms)`)
    console.log(`    4 syntese faerdigpraesenteret    : ${fmt(st.fuldt)}   (Δ fra synligt tegn ${st.fuldt != null && st.foersteSynligt != null ? r0(st.fuldt - st.foersteSynligt) : '—'} ms)`)
    const næste = i + 1 < runder.length ? T(runder[i + 1] + ':tool-start') : null
    console.log(`    5 naeste arbejdsrunde overtager  : ${næste == null ? '—' : r0(næste)}`)
    console.log(`    6 runtime afslutter turen        : ${T('message_stop') == null ? '—' : r0(T('message_stop'))}`)
    console.log(`    7 paceren afslutter hele turen   : ${T('onAnswerPaced') == null ? '—' : r0(T('onAnswerPaced'))}`)
    console.log(`    8 live-besked overdrages         : ${T('onAnswerPaced') == null ? '—' : r0(T('onAnswerPaced'))}`)
    console.log(`    ── GEOMETRI ──`)
    console.log(`    tegn i kilden / synligt maks     : ${st.maksLen} / ${st.maksSynligt}  ${st.maksLen > 0 ? '(' + Math.round(100 * st.maksSynligt / st.maksLen) + '% af teksten blev synlig)' : ''}`)
    console.log(`    container kollapset til 0 px     : ${st.kollaps == null ? 'nej' : 'JA @ ' + r0(st.kollaps) + ' ms'}`)
  }
}
