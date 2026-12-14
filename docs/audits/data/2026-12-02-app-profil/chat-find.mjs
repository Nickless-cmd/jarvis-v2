import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
const n = await page.evaluate(() => document.querySelectorAll('.session-item').length)
const res = []
for (let i = 0; i < Math.min(n, 30); i++) {
  const t = await page.evaluate((i) => { const r = document.querySelectorAll('.session-item')[i]; (r.querySelector('button, a') ?? r).click(); return r.textContent.trim().slice(0, 40) }, i)
  await page.waitForTimeout(1800)
  const x = await page.evaluate(() => ({ noder: document.querySelectorAll('*').length, beskeder: document.querySelectorAll('.transcript > .msg-block').length, knap: document.querySelector('.vis-aeldre-knap')?.textContent ?? null }))
  res.push({ i, t, ...x })
}
res.sort((a, b) => (parseInt((b.knap ?? '').replace(/\D/g, '')) || 0) - (parseInt((a.knap ?? '').replace(/\D/g, '')) || 0))
for (const r of res.slice(0, 4)) console.log(JSON.stringify(r))
await b.close()
