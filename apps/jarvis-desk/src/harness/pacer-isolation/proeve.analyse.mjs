/**
 * Code Mode-prøven: er pacingens rytme uafhængig af de visuelle overgange?
 * Læser JSON fra `kontinuitet.kor.mjs` og sammenligner pacer-telemetri (rate, vist, mål pr. frame) med milepælene
 * (rundelinje færdig, ny værktøjsrække, final_answer_start, message_stop, fold). Registrerer; erklærer ikke noget bestået.
 *   node proeve.analyse.mjs <data.json> [...]
 */
import { readFileSync } from 'node:fs'
const pct = (a, p) => {
  const s = [...a].sort((x, y) => x - y)
  return s.length ? s[Math.min(s.length - 1, Math.floor(p * s.length))] : NaN
}
for (const fil of process.argv.slice(2)) {
  const d = JSON.parse(readFileSync(fil))
  const t0 = d.t0
  const pf = d.paceFrames.map((p) => ({ ...p, t: p.t - t0 }))
  const marks = d.log
    .filter((l) => l.name === 'mark' || (l.name === 'sse' && /^(system:(round_complete|working_step|final_answer_start)|message_stop)$/.test(l.kind)))
    .map((l) => ({ t: l.t - t0, m: l.mark ?? l.kind }))
  console.log(`\n=== ${fil.split('/').pop()} — ${d.spec} / ${d.pace} — pace-frames ${pf.length}, fejl ${d.fejl.length} ===`)
  // 1. Monotoni og nulstillinger
  let ned = 0,
    mal = 0
  for (let i = 1; i < pf.length; i++) {
    if (pf[i].shown < pf[i - 1].shown) ned++
    if (pf[i].target < pf[i - 1].target) mal++
  }
  console.log(`vist faldt ${ned}× · mål faldt ${mal}×`)
  // 2. Rate-skridt pr. frame mens der er backlog (relative)
  const akt = pf.filter((p) => p.target > p.shown && p.rate > 0)
  const skridt = []
  for (let i = 1; i < akt.length; i++) if (akt[i].t - akt[i - 1].t < 60) skridt.push(Math.abs(akt[i].rate / akt[i - 1].rate - 1))
  console.log(
    `rate (tegn/s) med backlog: min ${Math.min(...akt.map((p) => p.rate)).toFixed(0)} · median ${pct(
      akt.map((p) => p.rate),
      0.5,
    ).toFixed(
      0,
    )} · max ${Math.max(...akt.map((p) => p.rate)).toFixed(0)} · størst skridt pr. frame ${(100 * Math.max(0, ...skridt)).toFixed(1)} %, p99 ${(100 * pct(skridt, 0.99)).toFixed(1)} %`,
  )
  // 3. Rate omkring milepæle (±300 ms, kun frames med backlog)
  const gns = (a) => (a.length ? (a.reduce((s, v) => s + v, 0) / a.length).toFixed(0) : '–')
  const seen = new Set()
  for (const m of marks) {
    if (!/round_complete|final_answer_start|message_stop|onAnswerPaced|tool-start|tool-faerdig/.test(m.m) || seen.has(m.m + Math.round(m.t / 100)))
      continue
    seen.add(m.m + Math.round(m.t / 100))
    const pre = akt.filter((p) => p.t >= m.t - 300 && p.t < m.t).map((p) => p.rate),
      post = akt.filter((p) => p.t >= m.t && p.t < m.t + 300).map((p) => p.rate)
    if (pre.length && post.length)
      console.log(
        `  ${m.m.padEnd(26)} @${String(Math.round(m.t)).padStart(6)} ms: ${gns(pre)} → ${gns(post)} tegn/s (${pre.length}/${post.length} frames)`,
      )
  }
  // 4. Største tegn pr. DOM-frame i teksten (hug) og hul i fremvisningen, pr. tekstnode
  const F = d.frames.map((f) => ({ t: f.t - t0, it: f.items }))
  const ids = new Set()
  for (const f of F) for (const i of f.it) if (i.k === 'syntese' || i.k === 'svar') ids.add(i.id)
  let hug = 0,
    hugNode = ''
  for (const id of ids) {
    let sidst = 0
    for (const f of F) {
      const n = f.it.find((i) => i.id === id)?.len ?? 0
      if (n - sidst > hug && sidst > 0) {
        hug = n - sidst
        hugNode = id
      }
      if (n > 0) sidst = n
    }
  }
  console.log(`største vækst i én DOM-frame i en tekstnode (efter første frame): ${hug} tegn`)
  // 5. Fold: findes der en gruppe, og hvad sker der med teksttakten ±500 ms omkring at gruppen dukker op/lukker
  const iFold = F.filter((f) => f.it.some((i) => i.iFold)).map((f) => f.t)
  if (iFold.length) console.log(`  rækker i fold: fra ${Math.round(iFold[0])} ms til ${Math.round(iFold.at(-1))} ms`)
}
