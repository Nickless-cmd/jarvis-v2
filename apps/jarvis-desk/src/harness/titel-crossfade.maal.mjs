/**
 * MÅLING: working-step-crossfaden, original mod finjusteret, under identisk scenarie (`working-steps`, H 80 %) i normal samtalebredde.
 *   node titel-crossfade.maal.mjs <original|organisk> <ud.json>      (vite --config vite.proeve.config.ts --port 5400)
 * Pr. kørsel: antal tekstskift, animationer der starter, nodeudskiftninger, frames med nedtonet titel (opacity < 0,95), og
 * stabiliteten af ikon, ur og titlens position (maks. flytning i px mens runden er aktiv).
 */
import { chromium } from 'playwright'
import { writeFileSync } from 'node:fs'
const [, , variant, ud] = process.argv
const b = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const p = await b.newPage({ viewport: { width: 1000, height: 900 } })
await p.addInitScript(() => {
  window.__titel = { skift: [], anim: [], noder: 0, frames: [], pos: [] }
  const T0 = performance.now()
  document.addEventListener('animationstart', (e) => { if (e.target?.classList?.contains('rv-titelCrossfadeTekst')) window.__titel.anim.push({ t: Math.round(performance.now() - T0), navn: e.animationName }) }, true)
  let sidsteTekst = '', sidsteNode = null
  const tik = () => {
    const el = document.querySelector('.rv-arbejdsrunde[data-aktiv-runde] .rv-titelCrossfadeTekst')
    if (el) {
      const t = el.textContent ?? '', t1 = Math.round(performance.now() - T0)
      if (t !== sidsteTekst) { window.__titel.skift.push({ t: t1, tekst: t }); sidsteTekst = t }
      if (sidsteNode && sidsteNode !== el) window.__titel.noder++
      sidsteNode = el
      const o = parseFloat(getComputedStyle(el).opacity)
      window.__titel.frames.push({ t: t1, o })
      const r = el.getBoundingClientRect(), rund = el.closest('.rv-arbejdsrunde'), ik = rund.querySelector('.rv-arbejdsikon')?.getBoundingClientRect(), ur = rund.querySelector('.rv-rundeur')?.getBoundingClientRect()
      window.__titel.pos.push({ t: t1, tx: r.left, ty: r.top, ix: ik?.left ?? null, iy: ik?.top ?? null, ux: ur?.left ?? null, uy: ur?.top ?? null })
    }
    requestAnimationFrame(tik)
  }
  requestAnimationFrame(tik)
})
await p.goto(`http://127.0.0.1:5400/src/harness/visuel-proeve.html?pace=h80&crossfade=${variant}&rk=1&laes=1&kor=working-steps&h=800&hist=0`, { waitUntil: 'networkidle' })
await p.waitForFunction(() => document.querySelector('#kontrol')?.textContent?.includes('færdig'), null, { timeout: 90000 })
const d = await p.evaluate(() => window.__titel)
const res = {
  variant, tekstskift: d.skift.length, animationer: d.anim.length, nodeudskiftninger: d.noder,
  nedtonedeFrames: d.frames.filter((f) => f.o < 0.95).length, laveste: Math.min(...d.frames.map((f) => f.o)),
  // Absolut flytning skyldes siden (nyt indhold over linjen) og er ens i begge varianter; STABILITETEN måles relativt: titel mod ikon og ur.
  relativTitelModIkon: [Math.min(...d.pos.filter((x) => x.iy != null).map((x) => x.ty - x.iy)), Math.max(...d.pos.filter((x) => x.iy != null).map((x) => x.ty - x.iy))],
  relativXTitelModIkon: [Math.min(...d.pos.filter((x) => x.ix != null).map((x) => x.tx - x.ix)), Math.max(...d.pos.filter((x) => x.ix != null).map((x) => x.tx - x.ix))],
  relativTitelModUr: d.pos.some((x) => x.uy != null) ? [Math.min(...d.pos.filter((x) => x.uy != null).map((x) => x.uy - x.ty)), Math.max(...d.pos.filter((x) => x.uy != null).map((x) => x.uy - x.ty))] : null,
  skift: d.skift.map((s) => `${s.t}:${s.tekst.slice(0, 28)}`), anim: d.anim.map((a) => a.t),
}
writeFileSync(ud, JSON.stringify({ ...res, rå: d }))
console.log(JSON.stringify(res))
await b.close()
