/**
 * Oversigt over alle rundeliv-kørsler (markdown). Pr. kørsel og pr. DOM-rundenode: fødselstilstand, forsinkelse fra
 * sandhedens første relevante hændelse til første frame, og tid som synlig aktiv linje.
 *   node rundeliv.oversigt.mjs <mappe med <script>-<variant>.json>
 */
import { readFileSync, readdirSync } from 'node:fs'
const dir = process.argv[2]
const filer = readdirSync(dir)
  .filter((f) => f.endsWith('.json'))
  .sort()
const varianter = ['ingen', 'code', 'h80', 'chat']
const scripts = [...new Set(filer.map((f) => f.replace(/-(ingen|code|h80|chat)\.json$/, '')))]
const r0 = Math.round
console.log(
  '| script | variant | rundenoder / kald | fødselstilstand | aktiv synlig (ms) | første synlig efter sandhedens start (ms) | tænkning uden aktiv linje | længste stilhed |',
)
console.log('|---|---|---|---|---|---|---|---|')
for (const sc of scripts)
  for (const v of varianter) {
    let d
    try {
      d = JSON.parse(readFileSync(`${dir}/${sc}-${v}.json`))
    } catch {
      continue
    }
    const t0 = d.t0,
      mk = d.log.filter((l) => l.mark).map((l) => ({ t: l.t - t0, m: l.mark }))
    const T = (m) => mk.find((x) => x.m === m)?.t
    const F = d.frames.map((f) => ({ t: f.t - t0, it: f.items, venter: f.venter }))
    const kald = mk.filter((x) => /^R\d+:tool-start$/.test(x.m)).length
    // sandhedens start pr. node: første hændelse (tænkning eller kald) efter forrige nodes sandhed — approximeres af rækkefølgen af
    // [tanke-start | tool-start] hvor et kald lige efter et kald uden tekst imellem hører til samme node
    const haend = mk.filter((x) => /(:tool-start|:tanke-start|:blok-start)$/.test(x.m)).sort((a, b) => a.t - b.t)
    const starter = []
    let forrigeArt = null
    for (const h of haend) {
      const art = h.m.endsWith(':blok-start') ? 'tekst' : 'arbejde'
      if (art === 'arbejde' && forrigeArt !== 'arbejde') starter.push(h.t)
      forrigeArt = art
    }
    const noder = new Map()
    for (const f of F)
      for (const i of f.it) {
        if (i.k !== 'runde') continue
        let n = noder.get(i.id)
        if (!n) {
          n = { foerst: f.t, foedt: i.state, aktiv: 0, sidst: f.t }
          noder.set(i.id, n)
        }
        if (i.state === 'active' && i.o > 0.5) n.aktiv += f.t - n.sidst
        n.sidst = f.t
      }
    const liste = [...noder.values()]
    const tanker = [...new Set(mk.filter((x) => /^T\d+:tanke-start$/.test(x.m)).map((x) => x.m.split(':')[0]))]
    const iv = tanker.map((t) => [T(t + ':tanke-start'), T(t + ':tanke-slut')])
    const aktivNu = (f) => f.it.some((i) => i.k === 'runde' && i.state === 'active' && i.o > 0.5) || f.venter
    let tu = 0,
      tt = 0
    for (let k = 1; k < F.length; k++)
      if (iv.some(([a, b]) => F[k].t >= a && F[k].t <= b)) {
        tt += F[k].t - F[k - 1].t
        if (!aktivNu(F[k])) tu += F[k].t - F[k - 1].t
      }
    const len = (f) => f.it.reduce((s, i) => s + (i.k === 'syntese' || i.k === 'svar' ? (i.len ?? 0) : 0), 0)
    const slut = T('message_stop') ?? F.at(-1).t
    let sv = 0,
      svT = F[0].t,
      run = 0,
      max = 0
    for (let k = 1; k < F.length && F[k].t <= slut; k++) {
      const l = len(F[k])
      if (l > sv) {
        sv = l
        svT = F[k].t
      }
      if (!(aktivNu(F[k]) || F[k].t - svT < 250)) {
        run += F[k].t - F[k - 1].t
        max = Math.max(max, run)
      } else run = 0
    }
    console.log(
      `| ${sc} | ${v} | ${liste.length} / ${kald} | ${liste.map((n) => n.foedt).join(', ')} | ${liste.map((n) => r0(n.aktiv)).join(', ')} | ${liste.map((n, i) => r0(n.foerst - (starter[i] ?? n.foerst))).join(', ')} | ${tanker.length ? `${r0(tu)} af ${r0(tt)} ms` : '–'} | ${r0(max)} ms |`,
    )
  }
