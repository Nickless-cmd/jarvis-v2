import { afterEach, expect, it, vi } from 'vitest'
import { mountNexusWorkspace } from '../../../../packages/nexus-client/view.js'
import { nexusLinkFor, parseNexusLink } from '../../../../packages/nexus-client/links.js'
import type { NexusReadClient } from '../../../../packages/nexus-client/client.js'
let dispose: (() => void) | undefined
const tick = () => new Promise(resolve => setTimeout(resolve, 0))
afterEach(() => { dispose?.(); dispose = undefined; document.body.replaceChildren(); history.replaceState(null, '', '/'); vi.restoreAllMocks() })
function mount(hash: string, handler?: (op: string) => Promise<object>) {
  history.replaceState(null, '', '/' + hash)
  const root = document.createElement('div'); document.body.append(root)
  const client = { close: vi.fn(), read: vi.fn(handler ?? (async (op: string) =>
    op === 'inbox.read' ? { message: { body: 'Scoped message' } } : { messages: [], comments: [] })) }
  dispose = mountNexusWorkspace(root, { client: client as unknown as NexusReadClient, identity: { principal: 'human-a' }, onDisconnect: vi.fn() })
  return { root, client }
}
it('round-trips only whitelisted reads and bounded opaque identifiers', () => {
  for (const hash of ['#nexus/message/nxm_a', '#nexus/thread/thr-a', '#nexus/room/room_a', '#nexus/task/side-a', '#nexus/workspace/ws_a', '#nexus/shared-workspace/ws-b']) {
    const r = parseNexusLink(hash)!
    expect(nexusLinkFor(r.operation, r.params)).toBe(hash)
  }
  for (const hash of ['#nexus/task.read/side-a', '#nexus/constructor/x', '#nexus/message/a?token=x', '#nexus/message/../x', '#nexus/message/%61', '#nexus/message/' + 'a'.repeat(161), 'https://other.test/#nexus/message/a']) expect(parseNexusLink(hash)).toBeNull()
  expect(nexusLinkFor('workspace.write', { workspace_id: 'a' })).toBeNull()
})
it('opens a message under the existing authenticated client and provides its fragment link', async () => {
  const { root, client } = mount('#nexus/message/nxm_a'); await tick()
  expect(client.read).toHaveBeenCalledWith('inbox.read', { message_id: 'nxm_a' })
  expect(root.textContent).toContain('Scoped message')
  expect(root.querySelector('a')?.getAttribute('href')).toBe('#nexus/message/nxm_a')
})
it('task links request shared discussion, never ownership-only task details', async () => {
  const { client } = mount('#nexus/task/side-a'); await tick()
  expect(client.read).toHaveBeenCalledWith('task.comments', { side_task_id: 'side-a', limit: 30, order: 'desc' })
  expect(client.read.mock.calls.some(([op]) => op === 'task.read')).toBe(false)
})
it('keeps denied entities out of the DOM without bypass or alternate credentials', async () => {
  const { root, client } = mount('#nexus/message/private', async op => {
    if (op === 'inbox.read') throw new Error('Access refused')
    return { messages: [] }
  }); await tick()
  expect(root.querySelector('[role=alert]')?.textContent).toBe('Access refused')
  expect(client.read).toHaveBeenCalledTimes(2)
})
it('hash navigation is disposed with the private view', async () => {
  const { root, client } = mount('#nexus/message/one'); await tick()
  history.replaceState(null, '', '/#nexus/message/two'); window.dispatchEvent(new HashChangeEvent('hashchange')); await tick()
  expect(client.read).toHaveBeenLastCalledWith('inbox.read', { message_id: 'two' })
  dispose!(); const count = client.read.mock.calls.length
  history.replaceState(null, '', '/#nexus/message/three'); window.dispatchEvent(new HashChangeEvent('hashchange')); await tick()
  expect(client.read).toHaveBeenCalledTimes(count); expect(root.textContent).toBe('')
})
it('disposal during list loading cannot follow a pending deep link', async () => {
  let release!: (v: object) => void
  const { client } = mount('#nexus/message/late', () => new Promise(resolve => { release = resolve }))
  dispose!(); release({ messages: [] }); await tick()
  expect(client.read).toHaveBeenCalledTimes(1)
})
