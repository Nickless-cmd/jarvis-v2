import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { mountNexusWorkspace } from '../../../../packages/nexus-client/view.js'
import type { NexusReadClient } from '../../../../packages/nexus-client/client.js'
let dispose: (() => void) | undefined
beforeEach(() => {vi.useFakeTimers(); history.replaceState(null, '', '/')})
afterEach(() => {dispose?.(); dispose=undefined; document.body.replaceChildren(); vi.useRealTimers()})
const flush=()=>vi.advanceTimersByTimeAsync(0)
async function mount() {
 const root=document.createElement('div'); document.body.append(root)
 const identity={principal:'human-a',mandate_revision:'rev-a'}
 const disconnect=vi.fn()
 const client={close:vi.fn(),read:vi.fn(async()=>({messages:[]})),verifyIdentity:vi.fn(async():Promise<Record<string,unknown>>=>({...identity,state:'active',mandate_expires_at:'',
  capabilities:['nexus.inbox.read','nexus.inbox.read','<script>inert</script>'],allowed_recipients:['jarvis'],registry_revision:'registry-a',
  credential:{status:'verified',principal:'human-a',kind:'jwt',issued_at:'2026-12-01T10:00:00Z',expires_at:'2027-12-01T10:00:00Z',token:'PRIVATE FIXTURE VALUE'}, // noqa: literal-credential — isolated redaction fixture, not a credential
  token:'PRIVATE FIXTURE VALUE',private_workspace:'/private/fixture'}))} // noqa: literal-credential — isolated redaction fixture, not a credential
 dispose=mountNexusWorkspace(root,{client:client as unknown as NexusReadClient,identity,onDisconnect:disconnect})
 await flush();return {root,client,disconnect}
}
const click=(root:HTMLElement,text:string)=>[...root.querySelectorAll('button')].find(b=>b.textContent===text)!.click()
it('reads current own authority, distinguishes unknown mandate expiry and excludes secret fields',async()=>{
 const {root,client}=await mount();click(root,'My access');await flush()
 expect(client.verifyIdentity).toHaveBeenCalledTimes(1)
 expect(root.textContent).toContain('Acting principal: human-a');expect(root.textContent).toContain('Mandate expiry: Not reported')
 expect(root.textContent).toContain('2027');expect(root.textContent).toContain('rev-a')
 expect(root.textContent).not.toContain('PRIVATE FIXTURE VALUE');expect(root.textContent).not.toContain('/private/fixture')
 expect(root.querySelectorAll('script')).toHaveLength(0)
 expect([...root.querySelectorAll('li')].filter(n=>n.textContent==='nexus.inbox.read')).toHaveLength(1)
 expect(root.querySelector('label')?.hidden).toBe(true)
 click(root,'Inbox');await flush();expect(root.querySelector('label')?.hidden).toBe(false)
})
it('never presents lifetime from another credential principal',async()=>{
 const {root,client}=await mount()
 client.verifyIdentity.mockResolvedValue({principal:'human-a',mandate_revision:'rev-a',credential:{status:'verified',principal:'other',expires_at:'2099-01-01T00:00:00Z'}})
 click(root,'My access');await flush()
 expect(root.textContent).toContain('lifetime is not available');expect(root.textContent).not.toContain('2099')
})
for(const changed of [{principal:'human-b',mandate_revision:'rev-a'},{principal:'human-a',mandate_revision:'rev-b'}]){
 it('clears and disconnects on changed authority '+JSON.stringify(changed),async()=>{
  const {root,client,disconnect}=await mount();client.verifyIdentity.mockResolvedValue(changed)
  click(root,'My access');await flush();expect(root.textContent).toBe('');expect(client.close).toHaveBeenCalled();expect(disconnect).toHaveBeenCalledTimes(1)
 })
}
it('refused verification clears all content without displaying a private error',async()=>{
 const {root,client,disconnect}=await mount();client.verifyIdentity.mockRejectedValue(new Error('PRIVATE FIXTURE VALUE'))
 click(root,'My access');await flush();expect(root.textContent).toBe('')
 expect(disconnect).toHaveBeenCalledWith(expect.not.stringContaining('PRIVATE FIXTURE VALUE'))
})
it('pending authority data cannot appear after navigation or disposal',async()=>{
 const {root,client}=await mount();let release!:(v:Record<string,unknown>)=>void
 client.verifyIdentity.mockImplementation(()=>new Promise(resolve=>{release=resolve}))
 click(root,'My access');await flush();click(root,'Inbox');await flush()
 release({principal:'human-a',mandate_revision:'rev-a',state:'OBSOLETE'});await flush()
 expect(root.textContent).not.toContain('OBSOLETE')
 click(root,'My access');await flush();dispose!();release({principal:'human-a',mandate_revision:'rev-a',state:'LATE'});await flush()
 expect(root.textContent).toBe('')
})
it('accepts the real server contract whose credential metadata is already bound to the top-level principal',async()=>{
 const {root,client}=await mount()
 client.verifyIdentity.mockResolvedValue({principal:'human-a',mandate_revision:'rev-a',credential:{status:'verified',kind:'jwt',expires_at:'2028-01-01T00:00:00Z'}})
 click(root,'My access');await flush()
 expect(root.textContent).toContain('2028')
 expect(root.textContent).not.toContain('lifetime is not available')
})
