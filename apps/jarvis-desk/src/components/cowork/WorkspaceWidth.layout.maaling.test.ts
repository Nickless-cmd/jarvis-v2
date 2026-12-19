// @vitest-environment node
import { readFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { describe, expect, it } from 'vitest'

// Read App's actual import order: changing stylesheet order must not silently
// bring back the centred, narrow Agent or Rutiner panes.
describe.skipIf(process.env.RUN_BROWSER_LAYOUT_MEASUREMENT !== '1')('Arbejde-sidernes bredde i Chromium', () => {
  it('giver Agent og Rutiner hele den tilgængelige sidebredde', async () => {
    const app = readFileSync(new URL('../../App.tsx', import.meta.url), 'utf8')
    const imports = [...app.matchAll(/import '\.\/styles\/([^']+\.css)'/g)]
    const css = imports.map((m) => readFileSync(new URL(`../../styles/${m[1]}`, import.meta.url), 'utf8')).join('\n')
    const browser = await chromium.launch({ headless: true })
    try {
      const page = await browser.newPage({ viewport: { width: 1920, height: 900 } })
      await page.setContent(`<style>${css}</style><main style="width:1630px"><div class="arbejde-side category-page category-page--wide category-page--workspace-wide"><div class="category-page-content"><div class="mc agentpool">Agent</div></div></div><div class="arbejde-side category-page category-page--wide category-page--workspace-wide"><div class="category-page-content"><div class="cowork-rutiner"><section class="routines-view"><aside>Rutiner</aside><main>Detaljer</main></section></div></div></div></main>`)
      const widths = await page.evaluate(() => Object.fromEntries(['.category-page', '.agentpool', '.cowork-rutiner'].map((selector) => [selector, document.querySelector(selector)!.getBoundingClientRect().width])))
      expect(widths['.category-page']).toBeGreaterThan(1500)
      expect(widths['.agentpool']).toBeGreaterThan((widths['.category-page'] ?? 0) - 35)
      expect(widths['.cowork-rutiner']).toBeGreaterThan((widths['.category-page'] ?? 0) - 35)
    } finally { await browser.close() }
  })
})
