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

it('renders only the current tab and generation and waits for a real stop acknowledgement', async () => {
  vi.stubGlobal('WebSocket', Socket)
  render(<JarvisBrowserPanel aaben config={{ apiBaseUrl: 'https://test.invalid', authToken: null }} />)
  const socket = Socket.latest
  const post = (v: object) => act(() => socket.onmessage({ data: JSON.stringify(v) }))
  post({ type: 'tabs', tabs: [{ id: 2, aktiv: true, url: 'https://test.invalid', titel: 'Fane' }] })
  post({ type: 'control', mode: 'agent', version: 'a', canStop: true })
  const event = { type: 'activity', version: 'a', phase: 'busy', kind: 'click', point: { x: .6, y: .2, tab: 2 } }
  post({ ...event, version: 'old' })
  post({ ...event, kind: 'constructor' })
  post({ ...event, point: { ...event.point, x: -1 } })
  expect(screen.getByText('Jarvis styrer')).toBeTruthy()
  post({ ...event, point: { ...event.point, tab: 3 } })
  expect(document.querySelector('[data-jarvis-pointer]')).toBeNull()
  post(event)
  expect(screen.getByText('Jarvis arbejder · Klikker')).toBeTruthy()
  expect(document.querySelector<HTMLElement>('[data-jarvis-pointer]')?.style.left).toBe('60%')
  fireEvent.click(screen.getByRole('button', { name: 'Stop browseren' }))
  expect(document.querySelector('[data-jarvis-pointer]')).toBeNull()
  expect(screen.getByText('Stopper browseren …')).toBeTruthy()
  expect(JSON.parse(socket.send.mock.lastCall![0])).toEqual({ t: 'control', action: 'stop', version: 'a' })
  post({ type: 'control', mode: 'stopped', version: 'b', canStop: true })
  post(event)
  expect(screen.getByText('Browser stoppet')).toBeTruthy()
  expect(screen.queryByText('Giv Jarvis styringen')).toBeNull()
  fireEvent.click(screen.getByText('Overtag'))
  expect(JSON.parse(socket.send.mock.lastCall![0])).toEqual({ t: 'control', action: 'take', version: 'b' })
})

function touchPanel() {
  vi.stubGlobal('WebSocket', Socket)
  render(<JarvisBrowserPanel aaben config={{ apiBaseUrl: 'https://test.invalid', authToken: null }} />)
  const socket = Socket.latest
  const canvas = screen.getByTestId('jbrowser-canvas')
  canvas.getBoundingClientRect = () => new DOMRect(10, 20, 200, 300)
  Object.assign(canvas, { setPointerCapture: vi.fn() })
  const touch = (type: string, y: number, id = 1) => {
    const event = new MouseEvent('pointer' + type, { bubbles: true, cancelable: true, clientX: 90, clientY: y })
    Object.assign(event, { pointerType: 'touch', pointerId: id, isPrimary: id === 1 })
    return fireEvent(canvas, event)
  }
  const mouse = () => socket.send.mock.calls.map(([s]) => JSON.parse(s)).filter(m => m.t === 'mouse')
  return { socket, touch, mouse }
}

it('scrolls a touch swipe without clicking, even if the finger returns to its starting point', () => {
  const { socket, touch, mouse } = touchPanel()
  socket.state('user', 'b')
  expect(touch('down', 210)).toBe(false)
  touch('move', 207)
  expect(mouse()).toHaveLength(0)
  touch('move', 150)
  touch('up', 120)
  expect(mouse().map(m => m.kind)).toEqual(['wheel'])
  expect(mouse()[0]).toMatchObject({ version: 'b', dy: 90, dx: 0 })
  touch('down', 210)
  touch('move', 130)
  touch('up', 210)
  expect(mouse().some(m => m.kind !== 'wheel')).toBe(false)
})

it('only sends one tap after lift, never on cancellation, pinch or a change of control', () => {
  const { socket, touch, mouse } = touchPanel()
  socket.state('agent', 'a')
  touch('down', 80)
  socket.state('user', 'b')
  touch('up', 80)
  touch('down', 80)
  touch('cancel', 80)
  touch('up', 80)
  touch('down', 80)
  touch('down', 150, 2)
  touch('up', 80)
  touch('up', 150, 2)
  touch('down', 80)
  socket.state('agent', 'c')
  socket.state('user', 'd')
  touch('up', 80)
  touch('down', 80)
  expect(mouse()).toHaveLength(0)
  touch('up', 82)
  expect(mouse().map(m => [m.kind, m.button, m.version])).toEqual([['down','left','d'], ['up','left','d']])
})

it('drops queued movement before it can scroll another tab or a new handoff', async () => {
  const { socket, touch, mouse } = touchPanel()
  socket.state('user', 'a')
  const tab = (id: number) => act(() => socket.onmessage({ data: JSON.stringify({
    type: 'tabs', tabs: [{ id, aktiv: true, url: 'https://test.invalid', titel: 'Fane' }],
  }) }))
  tab(1)
  touch('down', 210)
  touch('move', 100)
  tab(2)
  touch('up', 100)
  touch('down', 210)
  touch('move', 100)
  socket.state('agent', 'b')
  socket.state('user', 'c')
  touch('up', 100)
  await act(async () => new Promise<void>(resolve => requestAnimationFrame(() => resolve())))
  expect(mouse()).toHaveLength(0)
})
