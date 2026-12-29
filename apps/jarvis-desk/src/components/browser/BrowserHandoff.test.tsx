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
  onmessage!: (msg: { data: string | Blob }) => void
  onclose!: () => void
  send = vi.fn()
  close = vi.fn()
  constructor() { Socket.latest = this }
  state(mode: string, version: string) {
    act(() => this.onmessage({ data: JSON.stringify({ type: 'control', mode, version, fieldInput: true }) }))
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

it.each(['tab', 'url', 'control', 'return'])('drops a touch across a %s change before React renders', change => {
  const { socket, touch, mouse } = touchPanel()
  const tab = (id: number, url = 'https://test.invalid') => socket.onmessage({ data: JSON.stringify({
    type: 'tabs', tabs: [{ id, aktiv: true, url, titel: 'Fane' }],
  }) })
  socket.state('user', 'a')
  act(() => tab(1))
  touch('down', 80)
  act(() => {
    if (change === 'control') socket.onmessage({ data: JSON.stringify({ type: 'control', mode: 'user', version: 'b' }) })
    else if (change === 'url') tab(1, 'https://next.invalid')
    else {
      tab(2)
      if (change === 'return') tab(1)
    }
    touch('up', 80)
  })
  expect(mouse()).toHaveLength(0)
  touch('down', 80)
  touch('up', 80)
  expect(mouse().map(m => m.kind)).toEqual(['down', 'up'])
})

it('keeps touch scrolling through title updates but drops the last swipe on a tab switch', () => {
  const { socket, touch, mouse } = touchPanel()
  const tab = (id: number, titel: string) => socket.onmessage({ data: JSON.stringify({
    type: 'tabs', tabs: [{ id, aktiv: true, url: 'https://test.invalid', titel }],
  }) })
  socket.state('user', 'a')
  act(() => tab(1, 'Loading'))
  touch('down', 210)
  act(() => {
    tab(1, 'Ready')
    touch('up', 120)
  })
  expect(mouse().map(m => m.kind)).toEqual(['wheel'])
  touch('down', 210)
  touch('move', 150)
  act(() => {
    tab(2, 'Other')
    touch('up', 120)
  })
  expect(mouse()).toHaveLength(1)
})

function keyboardPanel() {
  vi.stubGlobal('WebSocket', Socket)
  render(<JarvisBrowserPanel aaben config={{ apiBaseUrl: 'https://test.invalid', authToken: null }} />)
  const socket = Socket.latest
  const tab = (id: number, url = 'https://test.invalid') => act(() => socket.onmessage({
    data: JSON.stringify({ type: 'tabs', tabs: [{ id, aktiv: true, url, titel: 'Fane' }] }),
  }))
  const reply = (status: string, request = 1, version = 'b') => act(() => socket.onmessage({
    data: JSON.stringify({ type: 'field', request, status, version }),
  }))
  const edits = () => socket.send.mock.calls.map(([s]) => JSON.parse(s)).filter(m => m.text != null)
  const open = (confirm = true) => {
    fireEvent.click(screen.getByRole('button', { name: 'Åbn tastatur' }))
    const field = screen.getByLabelText('Tekst til det valgte felt')
    fireEvent.change(field, { target: { value: 'Rødgrød 🍓' } })
    if (confirm) {
      const current = JSON.parse(socket.send.mock.lastCall![0])
      reply('ready', current.request, current.version)
    }
    return field
  }
  tab(1)
  socket.state('agent', 'a')
  expect(screen.queryByLabelText('Åbn tastatur')).toBeNull()
  socket.state('user', 'b')
  return { tab, socket, open, reply, edits }
}

it('inserts text once on explicit request, without submitting the remote page', () => {
  const { open, reply, edits } = keyboardPanel()
  const field = open(false)
  expect(screen.getByText('Indsæt')).toBeDisabled()
  reply('ready', 99)
  reply('ready', 1, 'stale')
  expect(screen.getByText('Indsæt')).toBeDisabled()
  reply('ready')
  expect(field).toHaveFocus()
  fireEvent.keyDown(field, { key: 'Enter', isComposing: true })
  expect(edits()).toEqual([])
  fireEvent.click(screen.getByText('Indsæt'))
  fireEvent.keyDown(field, { key: 'Enter' })
  expect(edits()).toEqual([
    { t: 'field', action: 'insert', request: 1, text: 'Rødgrød 🍓', version: 'b' },
  ])
  expect(field).toBeInTheDocument()
  reply('inserted')
  expect(screen.queryByLabelText('Tekst til det valgte felt')).toBeNull()
})

it('discards local typing on cancel, context changes and disconnect', () => {
  const { tab, socket, open, edits } = keyboardPanel()
  const input = () => screen.queryByLabelText('Tekst til det valgte felt')
  open()
  fireEvent.click(screen.getByText('Annullér'))
  expect(input()).toBeNull()
  open()
  tab(1)
  expect(input()).toHaveValue('Rødgrød 🍓')
  tab(2)
  expect(input()).toBeNull()
  open()
  tab(2, 'https://another.invalid')
  expect(input()).toBeNull()
  open()
  socket.state('user', 'c')
  expect(input()).toBeNull()
  open()
  socket.state('agent', 'd')
  expect(input()).toBeNull()
  socket.state('user', 'e')
  open()
  act(() => socket.onclose())
  expect(input()).toBeNull()
  expect(edits()).toEqual([])
})

it('rejects a stale insertion before React has rendered a tab or ownership update', () => {
  const { open, socket, edits } = keyboardPanel()
  open()
  const insert = screen.getByText('Indsæt')
  act(() => {
    socket.onmessage({ data: JSON.stringify({ type: 'control', mode: 'user', version: 'new' }) })
    insert.click()
  })
  expect(edits()).toEqual([])
})


it('rejects a tab change before React dismisses the keyboard and limits long input', () => {
  const { open, reply, edits, socket } = keyboardPanel()
  const field = open(false)
  expect(screen.getByText('Indsæt')).toBeDisabled()
  reply('ready', 99)
  reply('ready', 1, 'stale')
  expect(screen.getByText('Indsæt')).toBeDisabled()
  reply('ready')
  const insert = screen.getByText('Indsæt')
  fireEvent.change(field, { target: { value: 'x'.repeat(2001) } })
  expect(insert).toBeDisabled()
  fireEvent.keyDown(field, { key: 'Enter' })
  fireEvent.change(field, { target: { value: 'x'.repeat(2000) } })
  expect(insert).toBeEnabled()
  act(() => {
    socket.onmessage({ data: JSON.stringify({ type: 'tabs', tabs: [{ id: 2, aktiv: true, url: 'https://test.invalid' }] }) })
    insert.click()
  })
  expect(edits()).toEqual([])
})

it('does not retry a refused or unconfirmed insertion', () => {
  const { open, edits, reply } = keyboardPanel()
  const field = open()
  fireEvent.keyDown(field, { key: 'Enter' })
  reply('unknown')
  fireEvent.keyDown(field, { key: 'Enter' })
  expect(screen.getByText('Indsæt')).toBeDisabled()
  expect(edits()).toHaveLength(1)
  fireEvent.click(screen.getByText('Luk'))
  open(false)
  reply('invalid', 2)
  expect(screen.getByText('Indsæt')).toBeDisabled()
  expect(edits()).toHaveLength(1)
})

it('never paints a delayed older frame over the page the user is editing', async () => {
  const { socket } = keyboardPanel()
  const canvas = screen.getByTestId('jbrowser-canvas')
  const drawImage = vi.fn()
  Object.assign(canvas, { getContext: () => ({ drawImage }) })
  const decodes: Array<(bmp: object) => void> = []
  vi.stubGlobal('createImageBitmap', () => new Promise(resolve => decodes.push(resolve)))
  function frame() {
    socket.onmessage({ data: new Blob() })
    return { width: 360, height: 640, close: vi.fn() }
  }
  const old = frame()
  const newer = frame()
  const next = frame()
  await act(async () => decodes[1]!(newer))
  await act(async () => decodes[0]!(old))
  expect(drawImage).toHaveBeenCalledTimes(1)
  expect(drawImage).toHaveBeenCalledWith(newer, 0, 0)
  expect(old.close).toHaveBeenCalledOnce()
  expect(newer.close).toHaveBeenCalledOnce()
  await act(async () => decodes[2]!(next))
  expect(drawImage).toHaveBeenCalledTimes(2)
})

it('hides typing on older servers without field confirmation', () => {
  const { socket } = keyboardPanel()
  act(() => socket.onmessage({ data: JSON.stringify({ type: 'control', mode: 'user', version: 'legacy' }) }))
  expect(screen.queryByLabelText('Åbn tastatur')).toBeNull()
})

it('does not send the same text twice on timeout and ignores late replies', () => {
  vi.useFakeTimers()
  try {
    const { open, edits, reply } = keyboardPanel()
    const field = open()
    fireEvent.click(screen.getByText('Indsæt'))
    act(() => { vi.advanceTimersByTime(15000) })
    reply('inserted')
    expect(screen.getByText(/Ingen bekræftelse/)).toBeInTheDocument()
    fireEvent.keyDown(field, { key: 'Enter' })
    expect(edits()).toHaveLength(1)
  } finally {
    vi.useRealTimers()
  }
})

it('binds PWA navigation and tab actions to the tab list shown when clicking', () => {
  vi.stubGlobal('WebSocket', Socket)
  render(<JarvisBrowserPanel aaben config={{ apiBaseUrl: 'https://test.invalid', authToken: null }} />)
  const socket = Socket.latest
  socket.state('user', 'held')
  const tabs = (tabsVersion?: number) => act(() => socket.onmessage({ data: JSON.stringify({
    type: 'tabs', tabs: [{ id: 0, aktiv: true, url: 'https://test.invalid', titel: 'Fane', henter: false, tabsVersion }],
  }) }))
  tabs(1)
  fireEvent.click(screen.getByLabelText('Genindlæs'))
  expect(JSON.parse(socket.send.mock.lastCall![0])).toEqual({ t: 'nav', action: 'reload', version: 'held', tabsVersion: 1 })
  tabs(2)
  fireEvent.click(screen.getByLabelText('Luk Fane'))
  expect(JSON.parse(socket.send.mock.lastCall![0])).toEqual({ t: 'tab', action: 'close', index: 0, version: 'held', tabsVersion: 2 })
  tabs()
  fireEvent.click(screen.getByLabelText('Genindlæs'))
  expect(JSON.parse(socket.send.mock.lastCall![0])).toEqual({ t: 'nav', action: 'reload', version: 'held' })
})
