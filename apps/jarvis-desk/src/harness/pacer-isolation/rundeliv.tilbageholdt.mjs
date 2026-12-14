/**
 * Hvornår når en blok transkriptet? Pr. blok i kilden (værktøjskald `t`, tænkning `k`, tekst `s`): hvornår den ankom,
 * hvornår `codeVisibleBlocks` slap den igennem til RaekkeTranskript, og — for værktøjskald — hvilken tilstand den havde dér
 * (`r` kører · `d` færdig men ikke round_complete · `D` round_complete). Er tilstanden `D` ved frigivelsen, har transkriptet aldrig
 * set kaldet køre: livscyklussen gik tabt for visningen, selvom runtime havde den hele tiden.
 *   node rundeliv.tilbageholdt.mjs <data.json> [...]   (kræver pace-telemetri: code eller h80)
 */
import { readFileSync } from 'node:fs'
for (const fil of process.argv.slice(2)) {
  const d = JSON.parse(readFileSync(fil))
  if (!d.paceFrames.length || d.paceFrames[0].kilde == null) {
    console.log(fil.split('/').pop(), '— ingen kilde/synlig-telemetri')
    continue
  }
  const t0 = d.t0,
    pf = d.paceFrames.map((p) => ({ ...p, t: p.t - t0 }))
  const ank = [],
    syn = [],
    tilst = []
  for (const p of pf) {
    for (let i = 0; i < p.kilde.length; i++) if (ank[i] == null) ank[i] = { t: p.t, k: p.kilde[i] }
    for (let i = 0; i < p.synlig.length; i++)
      if (syn[i] == null) {
        syn[i] = p.t
        tilst[i] = p.synlig[i]
      }
  }
  const navn = { t: 'kald', k: 'tænkning', s: 'tekst' }
  console.log(`\n### ${fil.split('/').pop()}`)
  ank.forEach((a, i) => {
    const art = /[rdD]/.test(a.k) ? 't' : a.k
    const synt = syn[i]
    console.log(
      `  blok ${i} ${navn[art].padEnd(8)} ankom ${String(Math.round(a.t)).padStart(6)} · nåede transkriptet ${synt != null ? String(Math.round(synt)).padStart(6) : '     —'}${synt != null ? ` (+${Math.round(synt - a.t)} ms)` : ''}${art === 't' ? ` · tilstand ved frigivelse: ${tilst[i] === 'D' ? 'round_complete (aldrig set køre)' : tilst[i] === 'd' ? 'færdig' : tilst[i] === 'r' ? 'kører' : '—'}` : ''}`,
    )
  })
}
