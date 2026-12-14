import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
import { PNG } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/pngjs/lib/png.js'
const port = process.argv[2] ?? '9333'
const b = await chromium.connectOverCDP(`http://127.0.0.1:${port}`)
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url())) ?? b.contexts()[0].pages()[0]
const bas = `-webkit-mask-image: linear-gradient(#000,#000); -webkit-mask-clip: text;`
const varianter = {
  A_statisk_bånd: [bas, `content:'';position:absolute;inset:0;background:#fff`],
  B_will_change_transform: [bas, `content:'';position:absolute;inset:0;background:#fff;will-change:transform`],
  C_animeret_transform: [bas, `content:'';position:absolute;top:0;bottom:0;left:0;width:50%;background:#fff;will-change:transform;animation:__s 1.8s linear infinite`],
  D_animeret_uden_will_change: [bas, `content:'';position:absolute;top:0;bottom:0;left:0;width:50%;background:#fff;animation:__s 1.8s linear infinite`],
  E_med_contain_paint: [bas + 'contain:paint;', `content:'';position:absolute;top:0;bottom:0;left:0;width:50%;background:#fff;will-change:transform;animation:__s 1.8s linear infinite`],
}
console.log('CSS.supports:', JSON.stringify(await page.evaluate(() => ({ webkitMaskClipText: CSS.supports('-webkit-mask-clip', 'text'), maskClipText: CSS.supports('mask-clip', 'text'), webkitMaskImage: CSS.supports('-webkit-mask-image', 'linear-gradient(#000,#000)'), ua: navigator.userAgent.match(/Chrome\/[\d.]+/)?.[0] }))))
for (const [navn, [css, bånd]] of Object.entries(varianter)) {
  await page.evaluate(({ css, bånd }) => {
    document.getElementById('__t')?.remove()
    const d = document.createElement('div'); d.id = '__t'; d.setAttribute('style', 'position:fixed;left:20px;top:20px;z-index:99999;background:#111;padding:10px')
    d.innerHTML = `<style>@keyframes __s{0%{transform:translateX(-100%)}100%{transform:translateX(200%)}} .tt{position:relative;display:inline-block;color:#555;font:20px sans-serif;${css}} .tt::after{${bånd}}</style><span class="tt">Kører testsuiten</span>`
    document.body.appendChild(d)
  }, { css, bånd })
  await page.waitForTimeout(300)
  const box = await page.evaluate(() => { const r = document.querySelector('.tt').getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height } })
  const cdp = await page.context().newCDPSession(page)
  let mx = 0
  for (let q = 0; q < 14; q++) {
    const buf = Buffer.from((await cdp.send('Page.captureScreenshot', { clip: { x: box.x, y: box.y, width: box.w, height: box.h, scale: 1 } })).data, 'base64')
    const png = PNG.sync.read(buf); let hvid = 0; for (let k = 0; k < png.data.length; k += 4) if (png.data[k] > 235 && png.data[k + 1] > 235) hvid++
    mx = Math.max(mx, hvid / (png.width * png.height)); await page.waitForTimeout(130)
  }
  console.log(navn.padEnd(30), 'maks andel hvide pixels:', mx.toFixed(2), '  → ', mx > 0.5 ? 'FIRKANT (ingen klip)' : 'klippet til glyffer')
}
await page.evaluate(() => document.getElementById('__t')?.remove())
await b.close()
