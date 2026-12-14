#!/usr/bin/env node

/** Live PWA-layoutdom. Registry-kontrakten testes i tests/pwa/. */
import crypto from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const args = process.argv.slice(2)
const value = (name, fallback = '') => {
  const index = args.indexOf(name)
  return index >= 0 ? (args[index + 1] ?? '') : fallback
}

if (args.includes('--help')) {
  console.log(`Usage: node apps/jarvis-desk/maal-pwa-layout.mjs \\
  --url https://api.srvlab.dk [--session ID] [--token-file PATH] \\
  [--dist-dir apps/jarvis-desk/dist-web] [--min-fill 0.80] \\
  [--force-container-width PX] [--timeout-ms 60000]`)
  process.exit(0)
}

const url = value('--url')
if (!url) {
  console.error('--url is required (use https://api.srvlab.dk for the live PWA)')
  process.exit(2)
}
const session = value('--session')
const tokenFile = value('--token-file')
const distDir = path.resolve(repo, value('--dist-dir', 'apps/jarvis-desk/dist-web'))
const minimum = Number(value('--min-fill', '0.80'))
const forcedWidth = Number(value('--force-container-width', '0')) || null
const timeout = Number(value('--timeout-ms', '60000'))

const md5 = bytes => crypto.createHash('md5').update(bytes).digest('hex')
const token = tokenFile
  ? String(JSON.parse(fs.readFileSync(tokenFile, 'utf8')).token || '').trim()
  : ''
if (tokenFile && !token) throw new Error(`token mangler i ${tokenFile}`)

let exitCode = 2
let browser = null
try {
  browser = await chromium.launch()
  const context = await browser.newContext({
    viewport: { width: 393, height: 851 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
  })
  if (token) {
    const origin = new URL(url).origin
    await context.addInitScript(([authOrigin, authToken]) => {
      localStorage.setItem('jarvis:web-auth', JSON.stringify({ origin: authOrigin, authToken }))
      localStorage.setItem('jarvis-desk:ai-notice-v1', '1')
    }, [origin, token])
  }
  const target = new URL(url)
  if (session && !target.searchParams.has('session')) target.searchParams.set('session', session)
  const page = await context.newPage()
  await page.goto(target.href, { waitUntil: 'domcontentloaded', timeout })
  await page.waitForSelector('.msg-jarvis', { timeout })

  await page.waitForFunction(() => {
    const answer = [...document.querySelectorAll('.msg-jarvis')].at(-1)
    const activeWords = answer?.querySelectorAll('.streaming-word-tail').length ?? 0
    const streamingFlag = document.querySelectorAll('.composer-stop, [data-streaming="true"]').length
    return Boolean(answer) && activeWords === 0 && streamingFlag === 0
  }, { timeout, polling: 200 })
  let stableText = await page.locator('.msg-jarvis').last().innerText()
  for (;;) {
    await page.waitForTimeout(500)
    const next = await page.locator('.msg-jarvis').last().innerText()
    if (next === stableText) break
    stableText = next
  }

  if (forcedWidth) {
    await page.locator('.msg-jarvis').last().locator('.jarvis-body').evaluate((node, width) => {
      node.style.width = `${width}px`
      node.style.maxWidth = `${width}px`
    }, forcedWidth)
  }

  const paragraphs = await page.locator('.msg-jarvis').last().evaluate(answer => {
    const body = answer.querySelector('.jarvis-body') || answer
    const rounded = number => Math.round(number)
    return [...body.querySelectorAll('p')].map((paragraph, index) => {
      const rects = []
      const walker = document.createTreeWalker(paragraph, NodeFilter.SHOW_TEXT)
      let node
      while ((node = walker.nextNode())) {
        if (!node.textContent.trim()) continue
        const range = document.createRange()
        range.selectNodeContents(node)
        for (const rect of range.getClientRects()) {
          if (rect.width > 0 && rect.height > 0) {
            rects.push({ top: rounded(rect.top), left: rect.left, right: rect.right })
          }
        }
      }
      const lines = new Map()
      for (const rect of rects) {
        const line = lines.get(rect.top) || { left: rect.left, right: rect.right }
        line.left = Math.min(line.left, rect.left)
        line.right = Math.max(line.right, rect.right)
        lines.set(rect.top, line)
      }
      const containerWidth = paragraph.getBoundingClientRect().width
      const widths = [...lines.values()].map(line => line.right - line.left)
      const widest = widths.length ? Math.max(...widths) : 0
      const text = paragraph.textContent || ''
      return {
        index,
        text: text.slice(0, 100),
        word_count: (text.trim().match(/\S+/gu) || []).length,
        span_count: paragraph.querySelectorAll(
          'jarvis-stream-word, span.streaming-word-tail, span.streaming-word-settled',
        ).length,
        line_tops_y: [...lines.keys()].sort((a, b) => a - b),
        line_count: lines.size,
        line_widths_px: widths.map(rounded),
        container_width_px: rounded(containerWidth),
        widest_line_px: rounded(widest),
        fill_ratio: containerWidth ? Number((widest / containerWidth).toFixed(4)) : 0,
      }
    })
  })

  const assetRefs = await page.evaluate(() => [
    ...[...document.scripts].filter(item => item.src).map(item => ({ kind: 'script', url: item.src })),
    ...[...document.querySelectorAll('link[rel~="stylesheet"]')]
      .filter(item => item.href).map(item => ({ kind: 'stylesheet', url: item.href })),
  ])
  const assets = []
  for (const item of assetRefs) {
    const parsed = new URL(item.url)
    let loadedBytes = null
    if (parsed.protocol === 'file:') {
      loadedBytes = fs.readFileSync(fileURLToPath(parsed))
    } else {
      const response = await context.request.get(item.url, { timeout })
      if (response.ok()) loadedBytes = await response.body()
    }
    const localPath = path.join(distDir, decodeURIComponent(parsed.pathname).replace(/^\/+/, ''))
    const localBytes = fs.existsSync(localPath) ? fs.readFileSync(localPath) : null
    const loadedMd5 = loadedBytes ? md5(loadedBytes) : null
    const localMd5 = localBytes ? md5(localBytes) : null
    assets.push({
      ...item,
      loaded_md5: loadedMd5,
      dist_web_path: localPath,
      dist_web_md5: localMd5,
      matches_dist_web: Boolean(loadedMd5 && localMd5 && loadedMd5 === localMd5),
    })
  }

  const eligible = paragraphs.filter(paragraph => paragraph.word_count > 8)
  const failures = eligible.filter(paragraph => paragraph.fill_ratio < minimum)
  const verdict = {
    status: eligible.length && !failures.length ? 'pass' : 'fail',
    minimum_fill_ratio: minimum,
    eligible_paragraphs: eligible.length,
    failed_paragraph_indexes: failures.map(paragraph => paragraph.index),
  }
  const serviceWorker = await page.evaluate(() => ({
    controlled: Boolean(navigator.serviceWorker?.controller),
    script_url: navigator.serviceWorker?.controller?.scriptURL || null,
  }))
  console.log(JSON.stringify({
    url: target.href,
    completion: { streaming_flag: false, active_word_spans: 0, stable_ms: 500 },
    service_worker: serviceWorker,
    assets,
    paragraphs,
    verdict,
  }, null, 2))
  exitCode = verdict.status === 'pass' ? 0 : 1
  await context.close()
} catch (error) {
  console.error(error instanceof Error ? error.stack : String(error))
  exitCode = 2
} finally {
  if (browser) await browser.close()
}
process.exit(exitCode)
