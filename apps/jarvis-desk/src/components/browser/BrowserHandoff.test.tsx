import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { JarvisBrowserPanel } from './JarvisBrowserPanel'
import type { BrowserControl } from '../../lib/browserStream'

afterEach(() => vi.unstubAllGlobals())

it('Desk waits for confirmation, reopens paused and releases only on request', async () => {
  let current: BrowserControl = { mode: 'agent', version: 'a' }
  let finish!: () => void
  const control = vi.fn(async (action?: string) => {
    if (action === 'take') {
      await new Promise<void>(resolve => { finish = resolve })
      current = { mode: 'user', version: 'b' }
    }
    if (action === 'release') current = { mode: 'agent', version: 'c' }
    return current
  })
  vi.stubGlobal('jarvisDesk', { browser: { control, faner: async () => [], saetRect: vi.fn(), saetSynlig: vi.fn() } })
  const { unmount } = render(<JarvisBrowserPanel aaben />)
  await screen.findByText('Jarvis styrer')
  fireEvent.click(screen.getByText('Overtag'))
  expect(control).toHaveBeenLastCalledWith('take', 'a')
  expect(screen.getByText('Overtag')).toBeDisabled()
  expect(screen.queryByText('Giv Jarvis styringen')).toBeNull()
  await act(async () => finish())
  unmount()
  render(<JarvisBrowserPanel aaben />)
  fireEvent.click(await screen.findByText('Giv Jarvis styringen'))
  await screen.findByText('Jarvis styrer')
  expect(control).toHaveBeenLastCalledWith('release', 'b')
})

class Socket {
  static OPEN = 1
  static latest: Socket
  readyState = 1
  onmessage!: (msg: { data: string }) => void
  onclose!: () => void
  send = vi.fn()
  close = vi.fn()
  constructor() { Socket.latest = this }
  state(mode: string, version: string) {
    act(() => this.onmessage({ data: JSON.stringify({ type: 'control', mode, version }) }))
  }
}

it('PWA drops input outside the confirmed interval and rejects events from a closed socket', async () => {
  vi.stubGlobal('WebSocket', Socket)
  const { unmount } = render(<JarvisBrowserPanel aaben config={{ apiBaseUrl: 'https://test.invalid', authToken: null }} />)
  const socket = Socket.latest
  socket.state('agent', 'a')
  const key = () => fireEvent.keyDown(screen.getByTestId('jbrowser-canvas'), { key: 'Enter' })
  key()
  expect(socket.send).not.toHaveBeenCalled()
  fireEvent.click(screen.getByText('Overtag'))
  key()
  expect(socket.send.mock.calls.map(([s]) => JSON.parse(s))).toEqual([{ t: 'control', action: 'take', version: 'a' }])
  socket.state('user', 'b')
  key()
  expect(JSON.parse(socket.send.mock.lastCall![0])).toMatchObject({ t: 'key', version: 'b' })
  fireEvent.click(screen.getByText('Giv Jarvis styringen'))
  key()
  expect(JSON.parse(socket.send.mock.lastCall![0])).toEqual({ t: 'control', action: 'release', version: 'b' })
  act(() => socket.onclose())
  fireEvent.click(screen.getByText('Forbind igen'))
  await waitFor(() => expect(Socket.latest).not.toBe(socket))
  Socket.latest.state('user', 'c')
  socket.state('agent', 'old')
  expect(screen.getByText('Giv Jarvis styringen')).toBeEnabled()
  unmount()
  expect(Socket.latest.send.mock.calls.some(([s]) => JSON.parse(s).action === 'release')).toBe(false)
})
