import { EventEmitter } from 'node:events'
import type { BrowserWindow, WebContents } from 'electron'
import { afterEach, expect, it, vi } from 'vitest'
import { cancelBrowserArea, layoutBrowserArea, selectBrowserArea } from './browserArea'

const createView = vi.hoisted(() => vi.fn())
vi.mock('electron', () => ({ WebContentsView: createView }))

const rect = { x: 4, y: 80, width: 400, height: 600 }
const mark = { x: 32, y: 48, w: 60, h: 90, width: 400, height: 600 }

function open(result: Promise<typeof mark | null> = Promise.resolve(mark)) {
  const page = Object.assign(new EventEmitter(), { executeJavaScript: vi.fn() })
  const toolbar = Object.assign(new EventEmitter(), { focus: vi.fn(), isDestroyed: () => false })
  const host = {
    webContents: toolbar, isDestroyed: () => false,
    contentView: { addChildView: vi.fn(), removeChildView: vi.fn() },
  }
  const wc = Object.assign(new EventEmitter(), {
    loadURL: vi.fn().mockResolvedValue(undefined), close: vi.fn(), focus: vi.fn(),
    setWindowOpenHandler: vi.fn(), isDestroyed: () => false,
    executeJavaScript: vi.fn().mockResolvedValueOnce(result).mockResolvedValue(undefined),
  })
  const view = { webContents: wc, setBackgroundColor: vi.fn(), setBounds: vi.fn() }
  createView.mockImplementationOnce(function () { return view })
  const selection = selectBrowserArea(host as unknown as BrowserWindow, page as unknown as WebContents, rect)
  return { page, toolbar, host, view, wc, selection }
}

afterEach(() => {
  cancelBrowserArea()
  vi.useRealTimers()
})

it('keeps review input away from the site until dismissal, including after the pick timeout', async () => {
  vi.useFakeTimers()
  const { selection, wc, toolbar, page, host } = open()
  expect(await selection).toEqual(mark)
  expect(wc.loadURL).toHaveBeenCalledWith('about:blank')
  expect(wc.executeJavaScript.mock.calls[1][0]).toContain('jarvisPreview')
  vi.advanceTimersByTime(65_000)
  wc.emit('focus')
  expect(toolbar.focus).toHaveBeenCalledTimes(2)
  expect(wc.close).not.toHaveBeenCalled()
  expect(page.executeJavaScript).not.toHaveBeenCalled()
  cancelBrowserArea()
  cancelBrowserArea()
  expect(host.contentView.removeChildView).toHaveBeenCalledOnce()
  expect(wc.close).toHaveBeenCalledOnce()
  expect(toolbar.listenerCount('did-start-navigation')).toBe(0)
  expect(page.listenerCount('did-start-navigation')).toBe(0)
})

it('drops an obsolete outline on reflow while keeping the guard over the new page bounds', async () => {
  const { selection, view, wc } = open()
  await selection
  const next = { ...rect, width: 300 }
  layoutBrowserArea(next)
  expect(view.setBounds).toHaveBeenLastCalledWith(next)
  expect(wc.executeJavaScript.mock.lastCall?.[0]).toContain('remove()')
  expect(wc.close).not.toHaveBeenCalled()
})

it.each(['did-start-navigation', 'render-process-gone'])('frees the overlay when the shell emits %s', async event => {
  const { selection, toolbar, wc } = open()
  await selection
  toolbar.emit(event)
  expect(wc.close).toHaveBeenCalledOnce()
})

it('cancels a pending drag even when the panel only moves', async () => {
  const { selection, wc } = open(new Promise(() => {}))
  layoutBrowserArea({ ...rect, y: 90 })
  expect(await selection).toBeNull()
  expect(wc.close).toHaveBeenCalledOnce()
})

it('releases immediately on Escape and cleans up old listeners before a retry', async () => {
  const a = open(Promise.resolve(null))
  expect(await a.selection).toBeNull()
  expect(a.wc.close).toHaveBeenCalledOnce()
  const b = open()
  await b.selection
  const c = open()
  await c.selection
  expect(b.wc.close).toHaveBeenCalledOnce()
  b.toolbar.emit('did-start-navigation')
  expect(c.wc.close).not.toHaveBeenCalled()
})
