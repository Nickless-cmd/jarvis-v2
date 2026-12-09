/**
 * OVERDRAGELSE-MÅLING — otte tidspunkter pr. runde mod dens EGEN syntese.
 *
 * ## Retttet 9/12-2026 (Bjørn, tre semantiske fejl)
 *
 * 1. `fuldt` blev sat første gang `vis >= it.len`. Men `it.len` er den
 *    AKTUELLE længde i noden, som vokser med pacen — så betingelsen var sand
 *    i den allerførste frame med tekst. Målt blev «første synlige tegn» og
 *    «hele syntesen færdigpræsenteret» derfor det samme tidspunkt.
 *    Nu beregnes den ENDELIGE længde (maks over alle frames for noden), og
 *    `fuldt` er første frame hvor det synlige antal når den.
 *
 * 2. Begivenhed 7 og 8 læste begge `onAnswerPaced` — de var ét kald, ikke to
 *    begivenheder. Nu er 7 callbacken (pacerens cursor har indhentet kilden)
 *    og 8 den FRAME hvor den persisterede række står i DOM'en og den levende
 *    er væk (`persisteret`/`live` i sampleren). To uafhængige ure.
 *
 * 3. Kollaps krævede `vis > 0` — så en container der klipper alt væk (0
 *    synlige tegn) kunne ikke registreres som kollapset, hvilket er præcis
 *    det tilfælde den skulle fange. Kravet er fjernet.
 *
 * Dertil: kontinuitet. Maksimalt synligt antal beviser ikke at teksten VAR
 * synlig hele vejen. Vi tæller nu frames med nul synlige tegn EFTER første
 * synlige, og det største fald i synligt antal (tekst der forsvinder igen).
 *
 * Knytning: hver runde-node identificeres ved `rid` (autoritativ
 * `<run>:round:<n>` når `rk=1`). Syntesen knyttes til runden ved tidsmæssig
 * nærhed: den syntese-node hvis len først bliver > 0 EFTER rundens
 * `round_complete` og FØR næste rundes start.
 *
 * Præcision: DOM samples pr. requestAnimationFrame (~16,7 ms); loggen er
 * performance.now() i reduceren.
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

  // ── Overdragelsen: live → persisteret, observeret i DOM'en ────────────
  const sidsteLive = [...d.frames].reverse().find((f) => f.live)?.t
  const foerstePersisteret = d.frames.find((f) => f.persisteret)?.t
  const overdragDOM = foerstePersisteret != null ? foerstePersisteret - t0 : null
  const liveSlut = sidsteLive != null ? sidsteLive - t0 : null

  // Per runde-node: saml dens tilstandsforløb (ikon/ur) over tid.
  const rundeNodes = new Map()
  for (const f of d.frames) {
    const ft = f.t - t0
    for (const it of f.items) {
      if (it.k !== 'runde') continue
      const rid = it.rid
      let n = rundeNodes.get(rid)
      if (!n) { n = { rid, foerst: ft, afvikStart: null, afvikSlut: null }; rundeNodes.set(rid, n) }
      const ikon = it.ikonO, ur = it.urO
      const fader = (ikon != null && ikon < 0.9) || (ur != null && ur < 0.9)
      if (fader && n.afvikStart == null) n.afvikStart = ft
      const ferdig = (ikon == null || ikon < 0.05) && (ur == null || ur < 0.05)
      if (ferdig && n.afvikStart != null && n.afvikSlut == null) n.afvikSlut = ft
    }
  }

  // ── Syntese-noder: PER DOM-NODE, ikke per frame ──────────────────────
  const noder = new Map()
  for (const f of d.frames) {
    const ft = f.t - t0
    for (const it of f.items) {
      if (it.k !== 'syntese' && it.k !== 'svar') continue
      if (it.id == null) continue
      let n = noder.get(it.id)
      if (!n) {
        n = { id: it.id, k: it.k, foerst: ft, foersteLen: null, foersteSynligt: null,
              maksLen: 0, maksSynligt: 0, kollaps: null, kollapsVedSynligt: null,
              serie: [], huller: 0, stoersteFald: 0, forrigeVis: null }
        noder.set(it.id, n)
      }
      const vis = it.synligt ?? 0
      if (it.len > 0 && n.foersteLen == null) n.foersteLen = ft
      if (vis > 0 && n.foersteSynligt == null) n.foersteSynligt = ft
      // Kollaps: containeren klipper alt væk. Intet krav om synlige tegn —
      // netop 0 synlige er det tilfælde der skal fanges.
      if (it.len > 0 && (it.vh ?? 0) <= 1 && n.kollaps == null) {
        n.kollaps = ft
        n.kollapsVedSynligt = vis
      }
      if (it.len > n.maksLen) n.maksLen = it.len
      if (vis > n.maksSynligt) n.maksSynligt = vis
      // Kontinuitet: huller (nul synlige efter første synlige) og fald.
      if (n.foersteSynligt != null && vis === 0) n.huller++
      if (n.forrigeVis != null && vis < n.forrigeVis) n.stoersteFald = Math.max(n.stoersteFald, n.forrigeVis - vis)
      n.forrigeVis = vis
      n.serie.push({ t: ft, vis, len: it.len })
    }
  }
  // `fuldt` mod den ENDELIGE længde — ikke den aktuelle.
  for (const n of noder.values()) {
    n.fuldt = null
    if (n.maksLen <= 0) continue
    const slut = n.serie.find((s) => s.vis >= n.maksLen)
    if (slut) n.fuldt = slut.t
  }
  const nodeListe = [...noder.values()].sort((a, b) => a.foerst - b.foerst)

  // Et remount er et NYT DOM-id for SAMME logiske node. Den persisterede
  // række er derimod en frossen KOPI der fødes ved overdragelsen — den er
  // ikke et remount, og må ikke tælles som et. Noder født efter
  // overdragelsen holdes derfor ude af remount-regnskabet.
  const levende = nodeListe.filter((n) => overdragDOM == null || n.foerst < overdragDOM - 60)
  const levendeSyn = levende.filter((n) => n.k === 'syntese').length
  const levendeSvar = levende.filter((n) => n.k === 'svar').length
  console.log(`\nDOM-IDENTITET: ${nodeListe.length} noder i alt — ${levende.length} før overdragelsen (${levendeSyn} syntese + ${levendeSvar} svar), ${nodeListe.length - levende.length} efter (den persisterede række er en frossen kopi, ikke en remount)`)
  console.log(`  ${levendeSyn === syn.length ? 'OK — ingen remount i den levende række' : 'AFVIGELSE — ' + (levendeSyn - syn.length) + ' ekstra syntese-node-id(er), altså remount'}`)

  for (let i = 0; i < runder.length; i++) {
    const r = runder[i]
    const s = syn[i]
    if (!s) continue
    const st = nodeListe[i] ?? { foersteLen: null, foersteSynligt: null, fuldt: null, kollaps: null, maksLen: 0, maksSynligt: 0, huller: 0, stoersteFald: 0 }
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
    console.log(`    4 syntese faerdigpraesenteret    : ${fmt(st.fuldt)}   (Δ fra synligt tegn ${st.fuldt != null && st.foersteSynligt != null ? r0(st.fuldt - st.foersteSynligt) : '—'} ms)  [hele ${st.maksLen} tegn synlige]`)
    const næste = i + 1 < runder.length ? T(runder[i + 1] + ':tool-start') : null
    console.log(`    5 naeste arbejdsrunde overtager  : ${næste == null ? '—' : r0(næste)}`)
    console.log(`    6 runtime afslutter turen        : ${T('message_stop') == null ? '—' : r0(T('message_stop'))}`)
    console.log(`    7 paceren afslutter hele turen   : ${T('onAnswerPaced') == null ? '—' : r0(T('onAnswerPaced'))}  [callback]`)
    console.log(`    8 live→historik overdraget (DOM) : ${fmt(overdragDOM)}  [foerste frame med persisteret raekke; live sidst set ${fmt(liveSlut)}]`)
    console.log(`    ── GEOMETRI ──`)
    console.log(`    tegn i kilden / synligt maks     : ${st.maksLen} / ${st.maksSynligt}  ${st.maksLen > 0 ? '(' + Math.round(100 * st.maksSynligt / st.maksLen) + '% af teksten blev synlig)' : ''}`)
    console.log(`    container kollapset til 0 px     : ${st.kollaps == null ? 'nej' : 'JA @ ' + r0(st.kollaps) + ' ms (synlige tegn netop da: ' + st.kollapsVedSynligt + ')'}`)
    console.log(`    kontinuitet                      : ${st.huller} frames med 0 synlige efter foerste · stoerste fald ${st.stoersteFald} tegn`)
  }
}
