import { readFileSync } from 'node:fs'
const [,, fil] = process.argv
if (!fil) { console.error('brug: kontinuitet.analyse.mjs <data.json>'); process.exit(2) }
const d = JSON.parse(readFileSync(fil))
const t0 = d.t0
const ms = (t) => Math.round(t - t0)
const F = d.frames.map((f) => ({ ...f, t: ms(f.t), items: f.items.map((i) => (i.state != null ? { ...i, aktiv: i.state === 'active' } : i)) }))
const marks = d.log.filter((x) => x.mark).map((x) => ({ t: ms(x.t), m: x.mark }))
const mt = (m) => marks.find((x) => x.m === m)?.t
const near = (t) => { let b = null; for (const x of marks) if (x.t <= t + 20 && (!b || x.t > b.t)) b = x; return b ? `${b.m}+${t - b.t}ms` : '-' }
const out = []
const P = (...a) => out.push(a.join(' '))

P(`\n=== ${d.spec} / pace=${d.pace} — ${F.length} frames, fejl=${d.fejl.length} ===`)
if (d.meta) P(`    commit ${d.meta.commit?.slice(0, 9)}${d.meta.commitDirty ? '+' : ''} · klient ${d.meta.klientVersion} · ${d.meta.browser} · scroll h=${d.meta.viewport.h} hist=${d.meta.viewport.hist} · ${d.meta.maalt}`)

// ── Identitet: runder og synteser i første-set-orden ──
const rundeIds = [], synIds = [], svarIds = []
for (const f of F) for (const i of f.items) {
  const L = i.k === 'runde' ? rundeIds : i.k === 'syntese' ? synIds : svarIds
  if (!L.includes(i.id)) L.push(i.id)
}
const nRunder = marks.filter((x) => /^R\d+:tool-start$/.test(x.m)).length
P(`IDENTITET  runde-noder set: ${rundeIds.length} (runder i turen: ${nRunder}) · syntese-noder: ${synIds.length} · svar-noder: ${svarIds.length}`)
// ── Pr. runde: aktiv-livscyklus ──
const first = (pred, from = 0) => F.find((f) => f.t >= from && pred(f))
const rundeFor = (f, n) => f.items.find((i) => i.k === 'runde' && i.id === rundeIds[n])
const synFor = (f, n) => f.items.find((i) => i.k === 'syntese' && i.id === synIds[n])
P('\nRUNDE-LIVSCYKLUS (ms fra tur-start; Δ = relativt til round_complete)')
P('r | først tegnet | nogensinde aktiv (synlig ms) | tool-start | tool-færdig | round_complete | aktiv→false (Δ) | o ved aktiv→false | h før→efter | 1.delta | 1.synligt tegn (Δ delta) | sidste delta | sidste tegn vist (Δ sidste delta) | næste aktiv (Δ sidste tegn)')
for (let r = 0; r < nRunder; r++) {
  const forste = first((f) => !!rundeFor(f, r))
  const aktivMs = F.reduce((s, f, i) => s + ((rundeFor(f, r)?.aktiv && rundeFor(f, r).o > 0.3 && i > 0) ? f.t - F[i - 1].t : 0), 0)
  const rc = mt(`R${r}:round_complete`), ts = mt(`R${r}:tool-start`), tf = mt(`R${r}:tool-faerdig`)
  const fa = first((f) => { const x = rundeFor(f, r); return x && !x.aktiv }, ts)
  const xa = fa && rundeFor(fa, r)
  const d1 = mt(`S${r}:foerste-delta`), dl = mt(`S${r}:sidste-delta`)
  const fv = first((f) => { const s = synFor(f, r); return s && s.len > 0 }, d1 ?? 0)
  const maxLen = Math.max(0, ...F.map((f) => synFor(f, r)?.len ?? 0))
  const fl = first((f) => (synFor(f, r)?.len ?? 0) >= maxLen && maxLen > 0, fv?.t ?? 0)
  // Næste aktive linje der er synlig EFTER syntesens sidste tegn
  const fn = first((f) => f.items.some((i) => i.k === 'runde' && i.aktiv && i.o > 0.5), fl?.t ?? dl ?? 0)
  const h0 = F.find((f) => f.t >= (rc ?? 0))
  const hh = (n) => rundeFor(h0 ?? F[0], n)?.h
  P(`${r} | ${forste?.t} (${forste ? forste.t - mt(`R${r}:tool-start`) : '-'} efter tool-start) | ${aktivMs ? 'ja ' + aktivMs : 'NEJ'} | ${ts} | ${tf} | ${rc} | ${fa ? fa.t + ' (' + (fa.t - rc) + ')' : 'aldrig'} | ${xa ? xa.o : '-'} | ${hh(r) ?? '-'}→${xa?.h ?? '-'} | ${d1} | ${fv ? fv.t + ' (' + (fv.t - d1) + ')' : '-'} | ${dl} | ${fl ? fl.t + ' (' + (fl.t - dl) + ')' : '-'} | ${fn ? fn.t + ' (' + (fn.t - (fl?.t ?? 0)) + ')' : 'ingen'}`)
}

// ── Døde intervaller: ingen aktiv linje, ingen tekst-vækst, intet kørende værktøj ──
P('\nSTILHED  (ingen synlig aktiv linje OG ingen tekst-vækst i ≥ 250 ms, mens turen kører)')
const slut = mt('message_stop') ?? F.at(-1).t
let lastLen = -1, lastGrow = 0, segStart = null
const stille = []
for (const f of F) {
  if (f.t > slut) break
  const len = f.items.filter((i) => i.k !== 'runde').reduce((s, i) => s + i.len, 0)
  if (len !== lastLen) { lastGrow = f.t; lastLen = len }
  const aktivSynlig = f.items.some((i) => i.k === 'runde' && i.aktiv && i.o > 0.3)
  const ro = !aktivSynlig && f.t - lastGrow >= 250 && !f.venter
  if (ro && segStart == null) segStart = f.t
  if (!ro && segStart != null) { stille.push([segStart, f.t]); segStart = null }
}
if (segStart != null) stille.push([segStart, slut])
let sum = 0
for (const [a, b] of stille) if (b - a >= 600) { sum += b - a; P(`  ${a}→${b} (${b - a} ms) efter ${near(a)}`) }
P(`  I alt ≥600 ms-stilhed: ${sum} ms af ${slut} ms (${Math.round(100 * sum / slut)} %)`)

// ── Fremvisning: tekst-rytme gennem DOM (alle synteser + svar) ──
P('\nFREMVISNING (DOM-tegn, mens en syntese vises)')
const serie = F.filter((f) => f.t <= slut + 4000).map((f) => [f.t, f.items.filter((i) => i.k !== 'runde').reduce((s, i) => s + i.len, 0)])
const spring = []
for (let i = 1; i < serie.length; i++) if (serie[i][1] > serie[i - 1][1]) spring.push([serie[i][0], serie[i][1] - serie[i - 1][1]])
const gaps = []
for (let i = 1; i < spring.length; i++) gaps.push(spring[i][0] - spring[i - 1][0])
const pct = (a, p) => { const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(p * s.length))] }
P(`  tegn-hop: ${spring.length} · gap mellem hop: median ${pct(gaps, .5)} ms, p95 ${pct(gaps, .95)} ms, max ${Math.max(...gaps)} ms`)
P(`  største hop i ÉN frame: ${Math.max(...spring.map((s) => s[1]))} tegn (median ${pct(spring.map((s) => s[1]), .5)})`)
// Vinduer à 500 ms: tegn/sek — variation (CV) og catch-up
const vin = []
for (let a = mt('S0:foerste-delta') ?? 0; a < slut; a += 500) {
  const n = spring.filter((s) => s[0] >= a && s[0] < a + 500).reduce((s, x) => s + x[1], 0)
  vin.push(n * 2)
}
const aktiveVin = vin.filter((v) => v > 0)
const mean = aktiveVin.reduce((s, v) => s + v, 0) / Math.max(1, aktiveVin.length)
const sd = Math.sqrt(aktiveVin.reduce((s, v) => s + (v - mean) ** 2, 0) / Math.max(1, aktiveVin.length))
P(`  tegn/sek i 500 ms-vinduer (kun vinduer med tekst): median ${pct(aktiveVin, .5)}, p95 ${pct(aktiveVin, .95)}, max ${Math.max(0, ...aktiveVin)}, CV ${(sd / mean).toFixed(2)}`)
// Pacer-telemetri (kun hvis en pacer-observer findes — ikke på main)
if (d.paceFrames.length) {
  const pf = d.paceFrames.map((p) => ({ t: ms(p.t), ...p }))
  let resetShown = 0, targetNed = 0, stallMs = 0, stallMax = 0, run = 0
  for (let i = 1; i < pf.length; i++) {
    if (pf[i].shown < pf[i - 1].shown) resetShown++
    if (pf[i].target < pf[i - 1].target) targetNed++
    const staar = pf[i].target > pf[i].shown && pf[i].shown === pf[i - 1].shown
    if (staar) { run += pf[i].t - pf[i - 1].t; stallMax = Math.max(stallMax, run); stallMs += pf[i].t - pf[i - 1].t } else run = 0
  }
  const rates = pf.filter((p) => p.target > p.shown).map((p) => p.rate)
  P(`  PACER: frames ${pf.length} · shown faldt ${resetShown}× · target faldt ${targetNed}× · stilstand med backlog: ${stallMs} ms i alt, længste ${stallMax} ms`)
  P(`  PACER rate (tegn/s) når backlog: median ${pct(rates, .5)?.toFixed?.(1)}, p95 ${pct(rates, .95)?.toFixed?.(1)}, max ${Math.max(0, ...rates).toFixed(1)}`)
  // Rate-spring omkring milepæle
  P('  PACER omkring milepæle (rate før → efter, ±300 ms):')
  for (const m of marks.filter((x) => /round_complete|final_answer_start|message_stop|onAnswerPaced/.test(x.m))) {
    const f = (a, b) => pf.filter((p) => p.t >= a && p.t < b).map((p) => p.rate)
    const pre = f(m.t - 300, m.t), post = f(m.t, m.t + 300)
    const avg = (a) => a.length ? (a.reduce((s, v) => s + v, 0) / a.length).toFixed(1) : '-'
    P(`    ${m.m} @${m.t}: ${avg(pre)} → ${avg(post)}  (frames ${pre.length}/${post.length})`)
  }
}

// ── Layout-spring og dobbelteksponering ──
P('\nLAYOUT  (y-spring > 10 px i ÉN frame på en uændret node; dobbelteksponering = to synlige rækker der overlapper delvist)')
const spr = []
for (let i = 1; i < F.length; i++) {
  const a = new Map(F[i - 1].items.map((x) => [x.id, x])), b = F[i].items
  for (const x of b) { const p = a.get(x.id); if (p && Math.abs(x.y - p.y) > 10 && x.o > 0.15) spr.push({ t: F[i].t, k: x.k, lab: x.lab, dy: +(x.y - p.y).toFixed(1), dh: +(x.h - p.h).toFixed(1) }) }
}
P(`  y-spring: ${spr.length}`)
for (const s of spr.slice(0, 14)) P(`    @${s.t} ${s.k} "${s.lab}" Δy=${s.dy} Δh=${s.dh}  [${near(s.t)}]`)
const ov = F.filter((f) => f.overlap > 0)
const eps = []
for (const f of ov) { const l = eps.at(-1); if (l && f.t - l.b <= 40) { l.b = f.t; l.n++ } else eps.push({ a: f.t, b: f.t, n: 1, par: f.par }) }
P(`  dobbelteksponering: ${ov.length} frames i ${eps.length} episoder`)
for (const e of eps.slice(0, 10)) P(`    ${e.a}→${e.b} (${e.n} frames) ${e.par}  [${near(e.a)}]`)

// ── Scroll ──
P('\nSCROLL')
const c0 = F[0].scroll.c
const sc = F.map((f) => ({ t: f.t, top: f.scroll.top, bund: f.scroll.h - f.scroll.top - f.scroll.c, h: f.scroll.h }))
const rulbar = sc.filter((s) => s.h > c0 + 2)
P(`  indhold højere end viewport fra ${rulbar[0]?.t ?? 'aldrig'} ms · max scrollHeight ${Math.max(...sc.map((s) => s.h))}`)
const sj = []
for (let i = 1; i < sc.length; i++) if (Math.abs(sc[i].top - sc[i - 1].top) > 4) sj.push({ t: sc[i].t, d: +(sc[i].top - sc[i - 1].top).toFixed(1), bund: sc[i].bund })
const bundAfv = rulbar.filter((s) => Math.abs(s.bund) > 2)
P(`  scrollTop-spring > 4 px: ${sj.length} · frames hvor bunden ikke holdes (|afstand til bund| > 2 px): ${bundAfv.length}/${rulbar.length}`)
for (const s of sj.slice(0, 8)) P(`    @${s.t} Δtop=${s.d} bund=${s.bund} [${near(s.t)}]`)
const hj = []
for (let i = 1; i < sc.length; i++) if (Math.abs(sc[i].h - sc[i - 1].h) > 30) hj.push({ t: sc[i].t, d: sc[i].h - sc[i - 1].h })
P(`  scrollHeight-spring > 30 px i én frame: ${hj.length}` + hj.slice(0, 6).map((s) => ` @${s.t}(${s.d})[${near(s.t)}]`).join(''))

// ── Fold ──
P('\nFOLD')
const fa = mt('finale:final_answer_start')
const g = F.filter((f) => f.gruppe)
const gStart = g.find((f) => f.t >= (fa ?? 0) && (f.gruppe.o < 0.99 || f.gruppe.inert))
const gSlut = g.find((f) => gStart && f.t >= gStart.t && f.gruppe.h < 1)
const hv = F.find((f) => f.head && f.t >= (fa ?? 0))
P(`  final_answer_start ${fa} · første visible tegn i svar: ${F.find((f) => f.t >= fa && f.items.some((i) => i.k === 'svar' && i.len > 0))?.t}`)
P(`  fold begynder (gruppe o<1 / inert): ${gStart?.t} · gruppe h<1: ${gSlut?.t} · hoved-aria-expanded ved fa: ${hv?.head?.exp}`)
const traj = g.filter((f) => f.t >= (gStart?.t ?? 1e9) - 40 && f.t <= (gSlut?.t ?? 0) + 40)
if (traj.length) P(`  fold-forløb: ${traj.length} frames · gruppe-h ${traj[0].gruppe.h}→${traj.at(-1).gruppe.h} · o ${traj[0].gruppe.o}→${traj.at(-1).gruppe.o} · scrollTop ${traj[0].scroll.top}→${traj.at(-1).scroll.top} · scrollH ${traj[0].scroll.h}→${traj.at(-1).scroll.h}`)
const hoved = F.filter((f) => f.head)
P(`  hoved: første frame ${hoved[0]?.t} "${hoved[0]?.head.txt}" · sidste "${hoved.at(-1)?.head.txt}"`)

console.log(out.join('\n'))
