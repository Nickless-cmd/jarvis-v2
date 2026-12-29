import { expect, it, vi } from 'vitest'

const { handlers, navigate, input } = vi.hoisted(() => ({
  handlers: new Map<string, (...args: unknown[]) => unknown>(),
  navigate: vi.fn(),
  input: vi.fn(),
}))

vi.mock('electron', () => ({ ipcMain: { handle: handlers.set.bind(handlers) } }))
vi.mock('./jarvisBrowser', () => ({ naviger: navigate, saetBrugerInput: input }))
import { registerBrowserIpc } from './browserIpc'
import type { BrowserWindow } from 'electron'
import type { ControlState } from './browserControl'

it('requires the trusted top frame even for metadata and rejects delayed navigation after release', async () => {
  const sender = { mainFrame: {}, send: vi.fn() }
  const main = { sender, senderFrame: sender.mainFrame }
  const child = { sender, senderFrame: {} }
  const host = { webContents: sender, isDestroyed: () => false }
  registerBrowserIpc(() => host as unknown as BrowserWindow)
  const control = handlers.get('browser:control')!
  const go = handlers.get('browser:naviger')!
  const agent = await control(main) as ControlState
  await expect(control(child, 'take', agent.version)).rejects.toThrow('wrong_window')
  expect(() => handlers.get('browser:faner')!(child)).toThrow('wrong_window')
  expect(() => go(main, agent.version, 'about:blank')).toThrow('browser_paused')
  const held = await control(main, 'take', agent.version) as ControlState
  expect(input).toHaveBeenLastCalledWith(true)
  expect(() => go(child, held.version, 'about:blank')).toThrow('wrong_window')
  go(main, held.version, 'about:blank')
  await control(main, 'release', held.version)
  expect(input).toHaveBeenLastCalledWith(false)
  expect(() => go(main, held.version, 'about:blank')).toThrow('browser_paused')
  expect(navigate).toHaveBeenCalledTimes(1)
})
