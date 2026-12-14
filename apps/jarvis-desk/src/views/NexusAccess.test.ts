import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { mountNexusWorkspace } from '../../../../packages/nexus-client/view.js'
import type { NexusReadClient } from '../../../../packages/nexus-client/client.js'
let dispose: (() => void) | undefined
beforeEach(() => vi.useFakeTimers())
afterEach(() => { dispose?.(); dispose = undefined; document.body.replaceChildren(); vi.useRealTimers() })
async function mount() {
  const root = document.createElement('div'); document.body.append(root)
  const disconnect = vi.fn(), identity = { principal: 'human-a', mandate_revision: 'rev-a' }
  const client = {
    close: vi.fn(), verifyIdentity: vi.fn(async () => identity),
    read: vi.fn(async (operation: string) => operation === 'inbox.read'
      ? { message: { body: 'Private message body' } }
      : { messages: [{ message_id: 'm', summary: 'Private subject' }] }),
  }
  dispose = mountNexusWorkspace(root, { client: client as unknown as NexusReadClient, identity, onDisconnect: disconnect })
  await vi.advanceTimersByTimeAsync(0)
  return { root, client, disconnect }
}
it('clears private content and aborts when periodic identity validation is refused', async () => {
  const { root, client, disconnect } = await mount()
  expect(root.textContent).toContain('Private subject')
  client.verifyIdentity.mockRejectedValueOnce(new Error('revoked'))
  await vi.advanceTimersByTimeAsync(60000)
  expect(root.textContent).toBe('')
  expect(client.close).toHaveBeenCalled()
  expect(disconnect).toHaveBeenCalledWith(expect.stringContaining('access could not be verified'))
})
it('rechecks the selected object ACL even while reading pauses list refresh', async () => {
  const { root, client, disconnect } = await mount()
  const button = [...root.querySelectorAll('button')].find(b => b.textContent === 'Read message')!
  button.click(); await vi.advanceTimersByTimeAsync(0)
  expect(root.textContent).toContain('Private message body')
  client.read.mockImplementation(async operation => {
    if (operation === 'inbox.read') throw new Error('membership removed')
    return { messages: [] }
  })
  await vi.advanceTimersByTimeAsync(60000)
  expect(client.read).toHaveBeenCalledWith('inbox.read', { message_id: 'm' })
  expect(root.textContent).toBe(''); expect(disconnect).toHaveBeenCalledTimes(1)
})
it('a changed mandate requires reconnect and does not retain prior scoped content', async () => {
  const { root, client } = await mount()
  client.verifyIdentity.mockResolvedValueOnce({ principal: 'human-a', mandate_revision: 'rev-b' })
  await vi.advanceTimersByTimeAsync(60000)
  expect(root.textContent).toBe('')
})
it('disposing while validation is pending cannot revive the view or invoke disconnect later', async () => {
  const { root, client, disconnect } = await mount()
  let reject!: (e: Error) => void
  client.verifyIdentity.mockImplementationOnce(() => new Promise((_resolve, r) => { reject = r }))
  await vi.advanceTimersByTimeAsync(60000)
  dispose!(); reject(new Error('late refusal')); await vi.advanceTimersByTimeAsync(0)
  expect(root.textContent).toBe(''); expect(disconnect).not.toHaveBeenCalled()
})
