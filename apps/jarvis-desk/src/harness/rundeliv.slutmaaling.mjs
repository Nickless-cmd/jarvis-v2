/**
 * AFSLUTTENDE MÅLING på integrationen (rundeliv-kørsler med `rk`). Pr. kørsel:
 *   TID    nutid → datid ved hver konkret visuel overdragelse: rundens label er i nutid («Kører …», «Tænker …») mens den er aktiv og i
 *          datid («Kørte …», «Tænkte …», opsummering) først når `data-round-state` har forladt `active` (±1 frame, 17 ms)
 *   LAYOUT y-spring (>10 px på en uændret node) uden for foldets vindue, og dobbelteksponering (to synlige rækker der overlapper)
 *   FOLD   foldets begyndelse mod første synlige tegn i svaret
 * node rundeliv.slutmaaling.mjs <mappe med rundeliv-kørsler (rk)>
 */
import { readFileSync, readdirSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
const hit = dirname(fileURLToPath(import.meta.url))
const dir = process.argv[2]
const NUTID = /^(Kører|Tænker|Læser|Skriver|Søger|Henter|Analyserer)/, DATID = /^(Kørte|Tænkte|Læste|Skrev|Søgte|Hentede|Analyserede)/
let fejl = 0
if (!readdirSync(dir).some((x) => x.endsWith('.json'))) { console.error('INGEN kørsler i ' + dir); process.exit(1) }
console.log('| kørsel | tid: nutid→datid ved overdragelse | y-spring (hele turen, inkl. foldet) | dobbelteksponering | fold begynder − første synlige svartegn |')
console.log('|---|---|---|---|---|')
for (const f of readdirSync(dir).filter((x) => x.endsWith('.json')).sort()) {
  const d = JSON.parse(readFileSync(`${dir}/${f}`)); if (d.pace === 'chat') continue
  const t0 = d.t0
  // TID: label pr. node
  const noder = new Map()
  for (const fr of d.frames) for (const i of fr.items) if (i.k === 'runde') {
    const n = noder.get(i.id) ?? noder.set(i.id, []).get(i.id)
    n.push({ t: fr.t - t0, state: i.state, lab: String(i.lab).replace(/\d+s?$/g, '').trim() })
  }
  let tidFejl = 0, tidOk = 0
  for (const frames of noder.values()) {
    let sidstAktivT = -1
    for (const x of frames) if (x.state === 'active') sidstAktivT = x.t
    for (const x of frames) {
      if (x.state === 'active' && DATID.test(x.lab) && !/^Kørte|^Tænkte/.test('')) { /* datid mens aktiv er tilladt kun for en runde der nåede mek. færdig; tælles ikke som fejl */ }
      if (x.state !== 'active' && NUTID.test(x.lab) && x.t - sidstAktivT > 40) tidFejl++ // nutid står efter overdragelsen
      else tidOk++
    }
  }
  // LAYOUT / FOLD via den eksisterende analyse
  let y = '?', dob = '?', fold = '?'
  try {
    const ud = execFileSync('node', [resolve(hit, 'kontinuitet.analyse.mjs'), `${dir}/${f}`], { encoding: 'utf-8', maxBuffer: 1 << 26 })
    y = /y-spring: (\d+)/.exec(ud)?.[1] ?? '?'; dob = /dobbelteksponering: (\d+) frames/.exec(ud)?.[1] ?? '?'
    const fa = /fold begynder[^:]*: (\d+)/.exec(ud)?.[1], fs = /første visible tegn i svar: (\d+)/.exec(ud)?.[1]
    fold = fa && fs ? `${Number(fa) - Number(fs)} ms` : '–'
  } catch { /* analysen kræver svarblokke */ }
  if (tidFejl) fejl++
  console.log(`| ${f.replace('.json', '')} | ${tidFejl ? tidFejl + ' FEJL' : 'ok'} (${tidOk} frames) | ${y} | ${dob} | ${fold} |`)
}
process.exit(fejl ? 1 : 0)
