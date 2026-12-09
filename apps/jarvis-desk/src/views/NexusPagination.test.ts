import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { mountNexusWorkspace } from '../../../../packages/nexus-client/view.js'
import type { NexusReadClient } from '../../../../packages/nexus-client/client.js'
let dispose: (() => void) | undefined
beforeEach(() => { vi.useFakeTimers(); history.replaceState(null, '', '/') })
afterEach(() => { dispose?.(); dispose = undefined; document.body.replaceChildren(); vi.useRealTimers(); history.replaceState(null, '', '/') })
const flush = () => vi.advanceTimersByTimeAsync(0)
const click = (root: HTMLElement, label: string) => [...root.querySelectorAll('button')].find(b => b.textContent === label)!.click()
async function mount(route: string, handler: (op: string, p: Record<string, unknown>) => Promise<object>) {
 history.replaceState(null, '', '/' + route)
 const root = document.createElement('div'); document.body.append(root)
 const identity = { principal: 'human', mandate_revision: 'rev' }
 const client = { read: vi.fn(handler), close: vi.fn(), verifyIdentity: vi.fn(async () => identity) }
 dispose = mountNexusWorkspace(root, { client: client as unknown as NexusReadClient, identity, onDisconnect: vi.fn() })
 await flush(); return {root, client}
}
for (const [route, op, key] of [['#nexus/thread/thr-a', 'thread.read', 'messages'], ['#nexus/task/side-a', 'task.comments', 'comments']]) {
 it(op + ' opens newest first and navigates cursors without accumulating duplicate cards', async () => {
  const {root, client} = await mount(route!, async (operation, p) => operation === op
   ? { [key!]: [{ body: p.cursor ? 'Older body' : 'Newest body' }], has_more: !p.cursor, next_cursor: 'cursor-one', total: 45, message_count: 45 }
   : { messages: [], tasks: [] })
  expect(client.read).toHaveBeenLastCalledWith(op, expect.objectContaining({ limit: 30, order: 'desc' }))
  expect(root.textContent).toContain('Newest body')
  click(root, 'Older messages'); await flush()
  expect(client.read).toHaveBeenLastCalledWith(op, expect.objectContaining({ cursor: 'cursor-one' }))
  expect(root.textContent).toContain('Older body'); expect(root.textContent).not.toContain('Newest body')
  click(root, 'Newer messages'); await flush()
  expect(root.textContent).toContain('Newest body')
  expect(client.read.mock.calls.at(-1)![1]).not.toHaveProperty('cursor')
 })
}
it('task list older pages retain their cursor during verification, and navigation resets it', async () => {
 const {root, client} = await mount('', async (op, p) => op === 'tasks.list'
  ? { tasks: [{ side_task_id: 'side-a', title: p.cursor ? 'Older task' : 'Newest task' }], has_more: !p.cursor, next_cursor: 'tasks-one' }
  : { messages: [] })
 click(root, 'Tasks'); await flush(); click(root, 'Older tasks'); await flush()
 expect(root.textContent).toContain('Older task')
 const count = client.read.mock.calls.length
 await vi.advanceTimersByTimeAsync(60000)
 expect(client.read).toHaveBeenCalledTimes(count)
 click(root, 'Inbox'); await flush(); click(root, 'Tasks'); await flush()
 expect(client.read).toHaveBeenLastCalledWith('tasks.list', {limit: 50})
})
it('a late conversation page cannot restore content after navigation or disposal', async () => {
 let release!: (v: object) => void
 const {root} = await mount('#nexus/thread/thr-a', async (op, p) => {
  if (op !== 'thread.read') return {messages: [], tasks: []}
  if (p.cursor) return new Promise(resolve => { release = resolve })
  return {messages: [{body:'Initial'}], has_more:true, next_cursor:'next'}
 })
 click(root, 'Older messages'); await flush(); click(root, 'Tasks'); await flush()
 release({messages:[{body:'STALE PRIVATE'}]}); await flush()
 expect(root.textContent).not.toContain('STALE PRIVATE')
 dispose!(); expect(root.textContent).toBe('')
})
it('revoked page access replaces the old conversation with refusal', async () => {
 const {root} = await mount('#nexus/task/side-a', async (op, p) => {
  if (op !== 'task.comments') return {tasks: []}
  if (p.cursor) throw new Error('Access refused')
  return {comments:[{body:'Original private'}], has_more:true, next_cursor:'next'}
 })
 click(root, 'Older messages'); await flush()
 expect(root.querySelector('[role=alert]')?.textContent).toBe('Access refused')
 expect(root.textContent).not.toContain('Original private')
})
it('offline resync retains the selected cursor and its return-to-newest controls', async () => {
 const {root, client} = await mount('#nexus/thread/thr-a', async (op, p) => op === 'thread.read'
  ? {messages:[{body:p.cursor ? 'Older body' : 'Newest body'}], has_more:!p.cursor, next_cursor:'next'}
  : {messages:[]})
 click(root, 'Older messages'); await flush()
 window.dispatchEvent(new Event('offline')); await flush()
 expect(root.textContent).not.toContain('Older body')
 window.dispatchEvent(new Event('online')); await flush()
 expect(client.read).toHaveBeenLastCalledWith('thread.read', expect.objectContaining({cursor:'next'}))
 expect(root.textContent).toContain('Older body')
 click(root, 'Newest messages'); await flush()
 expect(root.textContent).toContain('Newest body')
})
