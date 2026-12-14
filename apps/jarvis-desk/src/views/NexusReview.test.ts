import { afterEach, expect, it, vi } from 'vitest'
import { mountNexusWorkspace } from '../../../../packages/nexus-client/view.js'
import { nexusLinkFor, parseNexusLink } from '../../../../packages/nexus-client/links.js'
import type { NexusReadClient } from '../../../../packages/nexus-client/client.js'
let dispose: (() => void) | undefined
const tick = () => new Promise(resolve => setTimeout(resolve, 0))
afterEach(() => { dispose?.(); document.body.replaceChildren(); history.replaceState(null, '', '/') })
async function mount(route: string, result: object) {
  history.replaceState(null, '', '/' + route)
  const root = document.createElement('div'); document.body.append(root)
  const read = vi.fn(async (op: string) => op.endsWith('.list') ? { reviews: [], evidence: [] } : result)
  dispose = mountNexusWorkspace(root, { client: { read, close: vi.fn() } as unknown as NexusReadClient, identity: { principal: 'human-a' }, onDisconnect: vi.fn() })
  await tick(); return { root, read }
}
it('renders a blocked version-bound review as read-only, with unknown delivery explicit', async () => {
  const { root, read } = await mount('#nexus/review/nrv_a', { found: true,
    review: { review_id: 'nrv_a', status: 'decided', decision: 'blocked', target_ref: 'commit-a', base_commit: 'base-a', rationale: '<img src=x onerror=alert(1)>' },
    delivery: { found: false, reason: 'No verified delivery' } })
  expect(root.textContent).toContain('Decision: blocked')
  expect(root.textContent).toContain('No verified delivery')
  expect(root.textContent).toContain('<img src=x onerror=alert(1)>')
  expect(root.querySelector('img')).toBeNull()
  expect([...root.querySelectorAll('button')].some(b => /submit|approve|accept/i.test(b.textContent!))).toBe(false)
  expect(read).toHaveBeenLastCalledWith('review.read', { review_id: 'nrv_a' })
})
it('does not present a foreign or missing review as an empty successful review', async () => {
  const { root } = await mount('#nexus/review/foreign', { found: false })
  expect(root.textContent).toContain('Review unavailable to this identity.')
  expect(root.textContent).not.toContain('Decision:')
})
it('evidence references remain inert and missing bodies remain explicit', async () => {
  const { root, read } = await mount('#nexus/evidence/nxm_a', { evidence: {
    summary: 'Measured evidence', body_available: false, body: 'must not appear',
    evidence_refs: ['javascript:alert(1)'], processing_status: 'pending' } })
  expect(root.textContent).toContain('Evidence body unavailable.')
  expect(root.textContent).not.toContain('must not appear')
  expect(root.textContent).toContain('javascript:alert(1)')
  expect(root.querySelector('a[href^="javascript:"]')).toBeNull()
  expect(read).toHaveBeenLastCalledWith('evidence.read', { evidence_id: 'nxm_a' })
})
it('shows actual artifact integrity and assignment status without leaking host paths', async () => {
  const { root } = await mount('#nexus/review/nrv_a', { found: true, review: { decision: 'insufficient_evidence' },
    delivery: { found: true, artifact_integrity: 'corrupt', artifact_status: 'partial', artifact_path: '/private/host/path', assignment: { found: true, status: 'failed' } } })
  expect(root.textContent).toContain('Artifact integrity: corrupt')
  expect(root.textContent).toContain('Assignment status: failed')
  expect(root.textContent).not.toContain('/private/host/path')
})
it('review and evidence links round-trip only to their read operations', () => {
  for (const hash of ['#nexus/review/nrv_a', '#nexus/evidence/nxm_a']) {
    const parsed = parseNexusLink(hash)!
    expect(nexusLinkFor(parsed.operation, parsed.params)).toBe(hash)
  }
  expect(nexusLinkFor('review.submit', { review_id: 'nrv_a' })).toBeNull()
})
