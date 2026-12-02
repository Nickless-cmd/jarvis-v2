import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
const r = await page.evaluate(() => {
  const LAYOUT = /^(width|height|min-|max-|margin|padding|top|left|right|bottom|font|line-height|flex|gap|border-(top|left|right|bottom)?-?width|inset|grid|display|position|letter-spacing|word-spacing|translate$)/
  const grupper = new Map()
  for (const a of document.getAnimations()) {
    const e = a.effect, t = e?.target; if (!t) continue
    const props = new Set(); try { for (const k of e.getKeyframes()) for (const p of Object.keys(k)) if (!['offset', 'easing', 'composite', 'computedOffset'].includes(p)) props.add(p) } catch {}
    const navn = a.animationName || a.transitionProperty || '(web-animation)'
    const sti = (n) => { const c = (n.className && n.className.baseVal === undefined ? String(n.className) : '').trim().split(/\s+/).slice(0, 2).join('.'); return n.tagName.toLowerCase() + (c ? '.' + c : '') }
    const nøgle = `${navn} | ${[...props].join(',')} | ${sti(t)} < ${t.parentElement ? sti(t.parentElement) : ''}`
    const g = grupper.get(nøgle) ?? { antal: 0, layout: [...props].some((p) => LAYOUT.test(p)), tilstand: a.playState, iter: String(e.getComputedTiming().iterations) }
    g.antal++; grupper.set(nøgle, g)
  }
  return [...grupper].map(([k, v]) => ({ k, ...v })).sort((a, b) => b.antal - a.antal)
})
console.log('kørende animationer:', r.reduce((s, x) => s + x.antal, 0))
for (const x of r.slice(0, 30)) console.log(String(x.antal).padStart(4), x.layout ? 'LAYOUT ' : '       ', x.tilstand.padEnd(8), 'iter=' + x.iter, x.k)
await b.close()
