/** Pr. syntese: tegn, varighed, længste hul og tegn/s pr. 0,5 s — ud fra DOM-data, ikke pacer-intern tilstand.
 *  brug: node kontinuitet.rytme.mjs <data.json> [...] */
import { readFileSync } from 'node:fs'
for (const fil of process.argv.slice(2)) {
  const d = JSON.parse(readFileSync(fil)); const t0 = d.t0
  const F = d.frames.map((f) => ({ t: Math.round(f.t - t0), it: f.items }))
  const ids = []
  for (const f of F) for (const i of f.it) if ((i.k === 'syntese' || i.k === 'svar') && !ids.includes(i.id)) ids.push(i.id)
  console.log(`\n### ${fil.split('/').pop()}`)
  ids.forEach((id, n) => {
    const ser = F.map((f) => [f.t, f.it.find((i) => i.id === id)?.len ?? 0]).filter((x) => x[1] > 0)
    if (!ser.length) return
    const inc = []; for (let i = 1; i < ser.length; i++) if (ser[i][1] > ser[i - 1][1]) inc.push(ser[i])
    const t1 = inc[0][0], t2 = inc.at(-1)[0], tot = inc.at(-1)[1]
    const gaps = []; for (let i = 1; i < inc.length; i++) gaps.push(inc[i][0] - inc[i - 1][0])
    const rate = []
    for (let a = t1; a < t2; a += 500) { const lo = [...inc].reverse().find((x) => x[0] <= a)?.[1] ?? 0, hi = [...inc].reverse().find((x) => x[0] <= a + 500)?.[1] ?? lo; rate.push(Math.round((hi - lo) * 2)) }
    const lab = id && (n < ids.length - 1 ? `syntese ${n}` : 'SVAR')
    console.log(`${lab.padEnd(10)} ${tot} tegn på ${t2 - t1} ms (snit ${Math.round(tot / ((t2 - t1) / 1000))} tegn/s) · længste hul i fremvisningen ${Math.max(...gaps)} ms · huller >100ms: ${gaps.filter((g) => g > 100).length} · tegn/s pr. 0,5 s: [${rate.join(' ')}]`)
  })
}
