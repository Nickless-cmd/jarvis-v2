import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { PermissionProvider } from '../../contexts/PermissionContext'
import { Composer } from '../shell/Composer'
import { JarvisBrowserPanel } from './JarvisBrowserPanel'
import { asBrowserMark, browserMarkText, useBrowserDraft } from './BrowserMark'

const upload = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', async importOriginal => ({
  ...await importOriginal<typeof import('../../lib/api')>(),
  apiFetch: vi.fn().mockResolvedValue({}),
  getVisibleProviders: vi.fn().mockResolvedValue([]),
  uploadAttachment: upload,
}))

const area = { x: 10, y: 30, w: 80, h: 60, width: 400, height: 600 }
const pickArea = vi.fn()
const cancelArea = vi.fn(async () => {})
const send = vi.fn()
const pageSentinel = 'fixture-sensitive'
const button = (name: string) => screen.getByRole('button', { name })

function Fixture({ scope = 'owner/chat/one', open = true, onClose = vi.fn() } = {}) {
  const draft = useBrowserDraft(scope)
  return <PermissionProvider>
    <JarvisBrowserPanel aaben={open} onClose={onClose} browserDraft={draft} />
    <Composer model="m" onSend={send} onStop={vi.fn()} streaming={false} sessionId="one"
      config={{ apiBaseUrl: 'http://x', authToken: 'test' }} showPermissions={false}
      getSessionId={async () => 'one'} browserDraft={draft} />
  </PermissionProvider>
}

beforeEach(() => {
  localStorage.clear()
  vi.stubGlobal('URL', class extends URL { static createObjectURL = () => 'blob:fixture'; static revokeObjectURL = vi.fn() })
  vi.clearAllMocks()
  let mode = 'user'
  pickArea.mockResolvedValue({ ...area, html: pageSentinel, url: pageSentinel })
  vi.stubGlobal('jarvisDesk', { browser: {
    pickArea, cancelArea,
    saetSynlig: vi.fn(), saetRect: vi.fn(),
    control: async (action?: string) => {
      if (action) mode = action === 'release' ? 'agent' : 'user'
      return { mode, version: mode }
    },
    faner: async () => [{ id: 8, aktiv: true, url: 'https://test.invalid/?key='+pageSentinel, titel: pageSentinel }],
  } })
})
afterEach(() => vi.unstubAllGlobals())

async function choose() {
  fireEvent.click(await screen.findByText('Vis Jarvis'))
  fireEvent.click(await screen.findByText('Føj til kladde'))
}

it('previews before approval, preserves existing text and sends the mark exactly once after handback', async () => {
  const ui = render(<Fixture />)
  fireEvent.change(document.querySelector('textarea')!, { target: { value: 'Se her' } })
  fireEvent.click(await screen.findByText('Vis Jarvis'))
  expect((await screen.findByLabelText('Forhåndsvisning af browserområde')).textContent).not.toContain(pageSentinel)
  expect(screen.queryByLabelText('Fjern browserområde')).toBeNull()
  fireEvent.click(button('Føj til kladde'))
  fireEvent.click(button('Giv Jarvis styringen'))
  await screen.findByText('Jarvis styrer')
  expect(send).not.toHaveBeenCalled()
  expect(screen.queryByText('Vis Jarvis')).toBeNull()
  ui.rerender(<Fixture open={false} />)
  expect(document.querySelector('textarea')!).toHaveValue('Se her')
  fireEvent.click(button('Send'))
  expect(send).toHaveBeenCalledOnce()
  expect(send.mock.calls[0]?.[0]).toBe('Se her\n\n'+browserMarkText({ ...area, tab: 8, source: 'Desk' }))
  expect(JSON.stringify(send.mock.calls)).not.toContain(pageSentinel)
  expect(screen.queryByLabelText('Fjern browserområde')).toBeNull()
  expect(JSON.stringify(localStorage)).not.toContain('Desk-browseren')
})

it('allows removal, explicit send without text and no transfer between scopes', async () => {
  const ui = render(<Fixture />)
  await choose()
  fireEvent.click(button('Fjern browserområde'))
  expect(screen.queryByLabelText('Fjern browserområde')).toBeNull()
  await choose()
  ui.rerender(<Fixture scope="owner/code/two" />)
  expect(screen.queryByLabelText('Fjern browserområde')).toBeNull()
  await choose()
  fireEvent.click(button('Send'))
  expect(send).toHaveBeenCalledOnce()
  expect(send.mock.calls[0]?.[0]).toContain('fane-id 8')
  ui.rerender(<Fixture scope="" />)
  expect(screen.queryByText('Vis Jarvis')).toBeNull()
})

it('drops an unfinished selection after a session change', async () => {
  let finish!: (value: typeof area) => void
  pickArea.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  const ui = render(<Fixture />)
  fireEvent.click(await screen.findByText('Vis Jarvis'))
  ui.rerender(<Fixture scope="other" />)
  expect(cancelArea).toHaveBeenCalledOnce()
  await act(async () => finish(area))
  expect(screen.queryByText('Føj til kladde')).toBeNull()
})

it('keeps new marks out of messages already waiting for file upload', async () => {
  let finish!: (reply: { id: string }) => void
  upload.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  const { container } = render(<Fixture />)
  const file = new File(['x'], 'image.png', { type: 'image/png' })
  await act(async () => { fireEvent.change(container.querySelector('input[type=file]')!, { target: { files: [file] } }) })
  const field = document.querySelector('textarea')!
  fireEvent.change(field, { target: { value: 'Tidligere besked' } })
  fireEvent.keyDown(field, { key: 'Enter' })
  expect(send).not.toHaveBeenCalled()
  await choose()
  await act(async () => finish({ id: 'one' }))
  await waitFor(() => expect(send).toHaveBeenCalledOnce())
  expect(send.mock.calls[0]?.[0]).toBe('Tidligere besked')
  expect(button('Fjern browserområde')).toBeVisible()
})

it('rejects invalid regions and strips additional page data', () => {
  for (const w of [0, -1, 391, 0.1, NaN, Infinity]) expect(asBrowserMark({ ...area, w }, 8, 'Desk')).toBeNull()
  expect(asBrowserMark({ ...area, x: -1 }, 8, 'Desk')).toBeNull()
  expect(asBrowserMark(area, -1, 'PWA')).toBeNull()
  const extra = { ...area, url: pageSentinel }
  expect(asBrowserMark(extra, 0, 'PWA')).toEqual({ ...area, tab: 0, source: 'PWA' })
})

it('lets the owner inspect the exact text, cancel with Escape and reselect before attaching', async () => {
  render(<Fixture />)
  fireEvent.click(await screen.findByText('Vis Jarvis'))
  const inspect = await screen.findByRole('button', { name: 'Vis besked' })
  const text = browserMarkText({ ...area, tab: 8, source: 'Desk' })
  expect(screen.queryByText(text)).toBeNull()
  fireEvent.click(inspect)
  expect(screen.getByText(text)).toBeVisible()
  fireEvent.keyDown(inspect, { key: 'Escape' })
  expect(screen.queryByText(text)).toBeNull()
  expect(screen.queryByLabelText('Fjern browserområde')).toBeNull()
  fireEvent.click(button('Vis Jarvis'))
  fireEvent.click(await screen.findByText('Markér igen'))
  fireEvent.click(await screen.findByText('Føj til kladde'))
  expect(button('Fjern browserområde')).toBeVisible()
  expect(send).not.toHaveBeenCalled()
})

it('returns from a marked browser to the same draft without sending or releasing control', async () => {
  const close = vi.fn()
  const ui = render(<Fixture onClose={close} />)
  const field = document.querySelector('textarea')!
  fireEvent.change(field, { target: { value: 'Min kladde' } })
  expect(screen.queryByText('Åbn kladde')).toBeNull()
  await choose()
  const go = button('Åbn kladde')
  expect(screen.getByText('Ikke sendt')).toBeVisible()
  expect(go).toHaveAccessibleDescription(/ikke sendt/i)
  expect(go.closest('[role=tablist]')).toBeNull()
  fireEvent.click(go)
  expect(close).toHaveBeenCalledOnce()
  expect(button('Giv Jarvis styringen')).toBeEnabled()
  ui.rerender(<Fixture open={false} onClose={close} />)
  await waitFor(() => expect(field).toHaveFocus())
  expect(field).toHaveValue('Min kladde')
  expect(send).not.toHaveBeenCalled()
  fireEvent.click(button('Fjern browserområde'))
  expect(screen.queryByText('Åbn kladde')).toBeNull()
})

it('removes the shortcut and any pending focus on a conversation change', async () => {
  const ui = render(<Fixture />)
  await choose()
  fireEvent.click(button('Giv Jarvis styringen'))
  await screen.findByText('Jarvis styrer')
  fireEvent.click(button('Åbn kladde'))
  ui.rerender(<Fixture scope="owner/code/other" />)
  expect(screen.queryByText('Åbn kladde')).toBeNull()
  await act(async () => new Promise<void>(resolve => requestAnimationFrame(() => resolve())))
  expect(document.querySelector('textarea')).not.toHaveFocus()
  expect(send).not.toHaveBeenCalled()
})

it('holds the Desk shield through review, then releases it on retry, dismissal or closing', async () => {
  const ui = render(<Fixture />)
  fireEvent.click(await screen.findByText('Vis Jarvis'))
  await screen.findByText('Føj til kladde')
  expect(cancelArea).not.toHaveBeenCalled()
  fireEvent.click(button('Markér igen'))
  await screen.findByText('Føj til kladde')
  expect(cancelArea).toHaveBeenCalledTimes(1)
  fireEvent.click(button('Annullér'))
  expect(cancelArea).toHaveBeenCalledTimes(2)
  await choose()
  expect(cancelArea).toHaveBeenCalledTimes(3)
  fireEvent.click(button('Vis Jarvis'))
  await screen.findByText('Erstat i kladde')
  ui.unmount()
  expect(cancelArea).toHaveBeenCalledTimes(4)
  expect(send).not.toHaveBeenCalled()
})
