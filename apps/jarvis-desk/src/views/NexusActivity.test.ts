import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { watchInboxChanges } from '../../../../packages/nexus-client/activity.js'
import { mountNexusWorkspace } from '../../../../packages/nexus-client/view.js'
import type { NexusReadClient } from '../../../../packages/nexus-client/client.js'
let dispose: (() => void) | undefined
const cursor = (id: number) => `v1:${id}:${'a'.repeat(24)}`
const change = { event_id: '2', kind: 'nexus.message_read', message_id: 'm1' }
const batch = (id: number, changes: object[] = [], resync_required = false) => ({ cursor: cursor(id), changes, resync_required, has_more: false })
const tick = () => vi.advanceTimersByTimeAsync(0)
beforeEach(() => vi.useFakeTimers())
afterEach(() => { dispose?.(); dispose = undefined; document.body.replaceChildren(); vi.useRealTimers() })
function watch(read: ReturnType<typeof vi.fn>, isPaused = () => false) {
  const onChanges = vi.fn(), onStatus = vi.fn()
  dispose = watchInboxChanges({read} as unknown as NexusReadClient, {onChanges,onStatus,isPaused})
  return { onChanges, onStatus }
}
it('bootstraps before replay, requests bounded pages and deduplicates replayed event IDs', async () => {
  const read = vi.fn().mockResolvedValueOnce(batch(1, [], true)).mockResolvedValue(batch(2, [change,change]))
  const { onChanges } = watch(read); await tick()
  expect(read).toHaveBeenNthCalledWith(1,'inbox.changes',{limit:50})
  expect(onChanges).toHaveBeenLastCalledWith({initial:true,count:0,resyncRequired:true})
  await vi.advanceTimersByTimeAsync(30000)
  expect(read).toHaveBeenNthCalledWith(2,'inbox.changes',{limit:50,cursor:cursor(1)})
  expect(onChanges).toHaveBeenLastCalledWith({initial:false,count:1,resyncRequired:false})
  await vi.advanceTimersByTimeAsync(30000)
  expect(onChanges).toHaveBeenCalledTimes(2)
})
it('retention gaps request an explicit resync without claiming new messages', async () => {
  const read = vi.fn().mockResolvedValueOnce(batch(1,[],true)).mockResolvedValue(batch(10,[],true))
  const {onChanges} = watch(read); await tick(); await vi.advanceTimersByTimeAsync(30000)
  expect(onChanges).toHaveBeenLastCalledWith({initial:false,count:0,resyncRequired:true})
})
it('backlogs do not trigger unbounded immediate fetch loops', async () => {
  const read = vi.fn(async () => ({...batch(1),has_more:true}))
  const {onStatus} = watch(read); await tick()
  expect(read).toHaveBeenCalledTimes(1)
  expect(onStatus).toHaveBeenLastCalledWith(expect.stringContaining('pending'))
  await vi.advanceTimersByTimeAsync(29999); expect(read).toHaveBeenCalledTimes(1)
})
it('failures back off to two minutes and keep ordinary polling explicit without raw errors', async () => {
  const read = vi.fn().mockRejectedValue(new Error('private-error-body'))
  const {onStatus,onChanges} = watch(read); await tick()
  expect(onStatus).toHaveBeenLastCalledWith(expect.stringContaining('Ordinary minute refresh'))
  await vi.advanceTimersByTimeAsync(59999);expect(read).toHaveBeenCalledTimes(1)
  await vi.advanceTimersByTimeAsync(1);expect(read).toHaveBeenCalledTimes(2)
  await vi.advanceTimersByTimeAsync(120000);expect(read).toHaveBeenCalledTimes(3)
  expect(onChanges).not.toHaveBeenCalled();expect(JSON.stringify(onStatus.mock.calls)).not.toContain('private-error-body')
})
it('invalid batches cannot advance the cursor or fabricate notifications', async () => {
  const read=vi.fn().mockResolvedValueOnce(batch(1,[],true)).mockResolvedValueOnce(batch(2,[{...change,kind:'private.internal'}])).mockResolvedValue(batch(3))
  const {onChanges}=watch(read);await tick();await vi.advanceTimersByTimeAsync(30000)
  expect(onChanges).toHaveBeenCalledTimes(1)
  await vi.advanceTimersByTimeAsync(60000)
  expect(read).toHaveBeenLastCalledWith('inbox.changes',{limit:50,cursor:cursor(1)})
})
it('pause fences an in-flight batch and resumes from the previous cursor', async () => {
  let paused=false, resolve!: (value: object) => void
  const read=vi.fn().mockResolvedValueOnce(batch(1,[],true)).mockImplementationOnce(()=>new Promise(r=>{resolve=r})).mockResolvedValue(batch(2,[change]))
  const {onChanges}=watch(read,()=>paused);await tick();await vi.advanceTimersByTimeAsync(30000)
  paused=true;resolve(batch(2,[change]));await tick();expect(onChanges).toHaveBeenCalledTimes(1)
  await vi.advanceTimersByTimeAsync(30000);expect(read).toHaveBeenCalledTimes(2)
  paused=false;await vi.advanceTimersByTimeAsync(30000)
  expect(read).toHaveBeenLastCalledWith('inbox.changes',{limit:50,cursor:cursor(1)})
  expect(onChanges).toHaveBeenCalledTimes(2)
})
it('disposal prevents late notifications and stops polling', async () => {
  let resolve!: (value: object) => void
  const read=vi.fn(()=>new Promise(r=>{resolve=r})),{onChanges}=watch(read)
  dispose!();resolve(batch(1,[change],true));await tick();await vi.advanceTimersByTimeAsync(300000)
  expect(onChanges).not.toHaveBeenCalled();expect(read).toHaveBeenCalledTimes(1)
})
it('the actual view coalesces activity into one opt-in refresh and cleans up on disable', async () => {
  const root=document.createElement('div');document.body.append(root)
  let calls=0
  const identity={principal:'human-a',capabilities:['nexus.inbox.read']}
  const read=vi.fn(async(op:string)=>op==='inbox.changes' ? (++calls===1?batch(1,[],true):batch(2,[change])) : {messages:[{message_id:'m1',summary:'Scoped message'}]})
  const client={read,verifyIdentity:vi.fn(async()=>identity),close:vi.fn()}
  dispose=mountNexusWorkspace(root,{client:client as unknown as NexusReadClient,identity,onDisconnect:vi.fn()})
  await tick();await vi.advanceTimersByTimeAsync(30000)
  expect(root.querySelector('#activity-notice')!.querySelectorAll('button')).toHaveLength(1)
  const lists=read.mock.calls.filter(([op])=>op==='inbox.list').length
  await vi.advanceTimersByTimeAsync(1)
  expect(read.mock.calls.filter(([op])=>op==='inbox.list')).toHaveLength(lists)
  ;(root.querySelector('#activity-notice button') as HTMLButtonElement).click();await tick()
  expect(root.querySelector('#activity-notice')!.textContent).toBe('')
  expect(read.mock.calls.filter(([op])=>op==='inbox.list')).toHaveLength(lists+1)
  dispose!();const total=read.mock.calls.length;await vi.advanceTimersByTimeAsync(120000)
  expect(root.textContent).toBe('');expect(read).toHaveBeenCalledTimes(total)
})
it('a principal without inbox capability does not start message activity requests', async () => {
  const root=document.createElement('div');document.body.append(root)
  const read=vi.fn(async()=>({messages:[]}))
  dispose=mountNexusWorkspace(root,{client:{read,close:vi.fn()} as unknown as NexusReadClient,identity:{principal:'human-a',capabilities:[]},onDisconnect:vi.fn()})
  await tick();expect(read.mock.calls).not.toContainEqual(['inbox.changes',{limit:50}])
})
