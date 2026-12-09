import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { mountNexusWorkspace } from '../../../../packages/nexus-client/view.js'
import type { NexusReadClient } from '../../../../packages/nexus-client/client.js'
let dispose: (() => void) | undefined
beforeEach(() => vi.useFakeTimers())
afterEach(() => { dispose?.(); dispose = undefined; document.body.replaceChildren(); vi.useRealTimers() })
const tick = () => vi.advanceTimersByTimeAsync(0)
async function mount() {
  const root = document.createElement('div'); document.body.append(root)
  const identity = { principal: 'human-a', mandate_revision: 'rev-a' }, disconnect = vi.fn()
  const client = { close: vi.fn(), verifyIdentity: vi.fn(async () => identity),
    read: vi.fn(async (op: string) => op === 'inbox.read' ? { message: { body: 'Old body' } }
      : { messages: [{ message_id: 'm', summary: 'Old subject' }] }) }
  dispose = mountNexusWorkspace(root, { client: client as unknown as NexusReadClient, identity, onDisconnect: disconnect })
  await tick(); return { root, client, disconnect }
}
it('offline clears private data, labels unavailable updates and pauses network polling', async () => {
  const { root, client } = await mount()
  window.dispatchEvent(new Event('offline')); await tick()
  expect(root.textContent).not.toContain('Old subject'); expect(root.textContent).toContain('Offline')
  client.read.mockClear(); await vi.advanceTimersByTimeAsync(120000)
  expect(client.read).not.toHaveBeenCalled(); expect(client.verifyIdentity).not.toHaveBeenCalled()
})
it('online verifies authority and refreshes the selected detail without another login', async () => {
  const { root, client } = await mount()
  ;[...root.querySelectorAll('button')].find(b => b.textContent === 'Read message')!.click(); await tick()
  window.dispatchEvent(new Event('offline')); await tick()
  client.read.mockImplementation(async op => op === 'inbox.read' ? { message: { body: 'Fresh body' } }
    : { messages: [{ message_id: 'm', summary: 'Fresh subject' }] })
  window.dispatchEvent(new Event('online')); await tick()
  expect(client.verifyIdentity).toHaveBeenCalledTimes(1)
  expect(root.textContent).toContain('Fresh body'); expect(root.textContent).toContain('Fresh subject')
  expect(root.textContent).not.toContain('Old body')
})
it('a different principal on reconnect clears the view without fetching data', async () => {
  const { root, client, disconnect } = await mount()
  window.dispatchEvent(new Event('offline')); client.read.mockClear()
  client.verifyIdentity.mockResolvedValueOnce({ principal: 'human-b', mandate_revision: 'rev-a' })
  window.dispatchEvent(new Event('online')); await tick()
  expect(root.textContent).toBe(''); expect(client.read).not.toHaveBeenCalled(); expect(disconnect).toHaveBeenCalledTimes(1)
})
it('repeated online events share validation, and disposal fences its late result', async () => {
  const { root, client } = await mount()
  let release!: (v: {principal: string; mandate_revision: string}) => void
  client.verifyIdentity.mockImplementationOnce(() => new Promise(resolve => { release = resolve }))
  window.dispatchEvent(new Event('offline')); client.read.mockClear()
  window.dispatchEvent(new Event('online')); window.dispatchEvent(new Event('online')); await tick()
  expect(client.verifyIdentity).toHaveBeenCalledTimes(1)
  dispose!(); release({ principal: 'human-a', mandate_revision: 'rev-a' }); await tick()
  window.dispatchEvent(new Event('online')); await tick()
  expect(root.textContent).toBe(''); expect(client.read).not.toHaveBeenCalled()
})
it('a read completing after offline cannot restore private content', async () => {
  const { root, client } = await mount()
  let release!: (v: object) => void
  client.read.mockImplementationOnce(() => new Promise(resolve => { release = resolve as typeof release }))
  ;[...root.querySelectorAll('button')].find(b => b.textContent === 'Refresh')!.click()
  window.dispatchEvent(new Event('offline')); await tick()
  release({ messages: [{ message_id: 'late', summary: 'Late private data' }] }); await tick()
  expect(root.textContent).not.toContain('Late private data'); expect(root.textContent).toContain('Offline')
})
it('offline-online flapping during validation retries once after the obsolete result', async () => {
  const { root, client } = await mount()
  let release!: (v: {principal: string; mandate_revision: string}) => void
  client.verifyIdentity.mockImplementationOnce(() => new Promise(resolve => { release = resolve }))
  window.dispatchEvent(new Event('offline')); window.dispatchEvent(new Event('online')); await tick()
  window.dispatchEvent(new Event('offline')); window.dispatchEvent(new Event('online')); await tick()
  release({ principal: 'human-a', mandate_revision: 'rev-a' }); await tick()
  expect(client.verifyIdentity).toHaveBeenCalledTimes(2)
  expect(root.textContent).toContain('Old subject'); expect(root.textContent).not.toContain('Offline')
})
it('navigation while reconnect validation is pending cannot fetch before authority is verified', async () => {
  const { root, client } = await mount()
  let release!: (v: {principal: string; mandate_revision: string}) => void
  client.verifyIdentity.mockImplementationOnce(() => new Promise(resolve => { release = resolve }))
  window.dispatchEvent(new Event('offline')); window.dispatchEvent(new Event('online')); await tick()
  client.read.mockClear()
  ;[...root.querySelectorAll('button')].find(b => b.textContent === 'Rooms')!.click(); await tick()
  expect(client.read).not.toHaveBeenCalled()
  release({ principal: 'human-a', mandate_revision: 'rev-a' }); await tick()
  expect(client.read).toHaveBeenLastCalledWith('room.list', {limit:50})
})
