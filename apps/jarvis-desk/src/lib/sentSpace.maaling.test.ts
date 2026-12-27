// @vitest-environment node
import { readFile } from 'node:fs/promises'
import { build } from 'esbuild'
import { chromium } from 'playwright'
import { expect, it } from 'vitest'

// En fast højde på bund-anker giver korrekt placering efter afsendelse,
// men browseren klemmer scrollTop før ResizeObserver ved lukning af kortet.
it.runIf(process.env.RUN_BROWSER_LAYOUT_MEASUREMENT === '1')(
  'bevarer læsepositionen når pausekort og mobiltastatur forsvinder', async () => {
    const bundle = await build({
      entryPoints: ['src/lib/sentSpace.ts'], write: false, bundle: true,
      format: 'iife', globalName: 'space',
    })
    const css = await Promise.all(['chat-viewport', 'transcript-ydelse'].map(name =>
      readFile('src/styles/' + name + '.css', 'utf8')))
    const browser = await chromium.launch()
    try {
      const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
      await page.setContent(`<style>${css.join('\n')}
        body { margin: 0; display: flex; flex-direction: column; height: 100dvh }
        footer { flex: none; height: 80px }
      </style><body class="chatview">
      <main class="transcript">
        <div class="msg-block" style="height:600px"></div>
        <div class="msg-block" style="height:48px" data-user-row></div>
        <div class="msg-block" style="height:56px"></div>
        <div class="bund-anker"></div>
      </main><footer></footer></body>`)
      await page.addScriptTag({ content: bundle.outputFiles[0]!.text })
      await page.addScriptTag({ content: `
        const list = document.querySelector('main')
        const row = list.querySelector('[data-user-row]')
        space.sentSpace(list, row, list.lastElementChild).measure()
        list.scrollTop = list.scrollHeight
      ` })
      for (const [height, panel] of [[844, 80], [480, 250], [844, 80]] as const) {
        await page.setViewportSize({ width: 390, height })
        await page.locator('footer').evaluate((node, h) => { node.style.height = h + 'px' }, panel)
        await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
        const rect = await page.locator('[data-user-row]').boundingBox()
        expect(rect?.y).toBe(16)
      }
    } finally { await browser.close() }
  }, 15_000,
)
