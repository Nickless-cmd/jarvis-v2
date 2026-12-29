import { expect, it, vi } from 'vitest'
import type { BrowserWindow } from 'electron'
import { aabnFane, genindlaes, saetVaert } from './jarvisBrowser'

const page = vi.hoisted(() => ({
  on: vi.fn(), loadURL: vi.fn(async () => {}), setWindowOpenHandler: vi.fn(),
  isDestroyed: () => false, getURL: () => 'https://test.invalid/', isLoading: vi.fn(() => false),
  stop: vi.fn(), reload: vi.fn(),
}))

vi.mock('electron', () => ({
  WebContentsView: class { webContents = page; setBounds = vi.fn() },
}))

it('respects the displayed action even if loading completes or the active tab changes before dispatch', () => {
  saetVaert({ once: vi.fn(), contentView: { addChildView: vi.fn() } } as unknown as BrowserWindow)
  const { id, url } = aabnFane(page.getURL())
  const stop = { id, url, henter: true }
  const reload = { id, url, henter: false }
  genindlaes(stop)
  expect(page.reload).not.toHaveBeenCalled()
  genindlaes(reload)
  expect(page.reload).toHaveBeenCalledTimes(1)
  page.isLoading.mockReturnValue(true)
  genindlaes(reload)
  expect(page.stop).not.toHaveBeenCalled()
  genindlaes(stop)
  expect(page.stop).toHaveBeenCalledTimes(1)
  genindlaes({ ...stop, url: 'https://test.invalid/foer' })
  aabnFane(url)
  genindlaes(stop)
  expect(page.stop).toHaveBeenCalledTimes(1)
  expect(page.reload).toHaveBeenCalledTimes(1)
})
