import { afterEach, expect, it } from 'vitest'
import { inspectVisualSurface, reportVisualDiagnostics } from './visualDiagnostics'
import { RenderAckCoordinator } from './renderAck'
function box(width = 300, height = 120) {
  const el = document.createElement('div')
  Object.defineProperties(el, {
    clientWidth: { value: width, configurable: true }, clientHeight: { value: height, configurable: true },
    scrollWidth: { value: width, configurable: true }, scrollHeight: { value: height, configurable: true },
  })
  el.getBoundingClientRect = () => ({ width, height, x: 0, y: 0, top: 0, left: 0, right: width, bottom: height, toJSON: () => ({}) })
  document.body.append(el)
  return el
}
afterEach(() => document.body.replaceChildren())
it('distinguishes unobserved, deliberately hidden, and definitively missing mounts', () => {
  expect(inspectVisualSurface(null).outcome).toBe('unknown')
  expect(inspectVisualSurface(null, { mountExpected: true }).issues).toEqual(['missing_mount'])
  const hidden = box(); hidden.hidden = true
  expect(inspectVisualSurface(hidden).outcome).toBe('unknown')
  expect(inspectVisualSurface(box(0, 0)).outcome).toBe('unknown')
})
it('reports geometry without claiming paint or working controls', () => {
  expect(inspectVisualSurface(box(300.4, 120.8))).toMatchObject({ outcome: 'rendered', width: 300, height: 121, paint: 'unknown', control: 'unknown', issues: [] })
})
it('detects clipped content while ignoring intentional scrolling and hidden tabs', () => {
  const root = box(); const child = box(); root.append(child)
  Object.defineProperty(child, 'scrollWidth', { value: 500 })
  child.style.overflowX = 'hidden'
  expect(inspectVisualSurface(root).issues).toEqual(['clipping'])
  child.style.overflowX = 'auto'
  expect(inspectVisualSurface(root).outcome).toBe('rendered')
  child.style.overflowX = 'hidden'; child.hidden = true
  expect(inspectVisualSurface(root).issues).toEqual([])
})
it('accepts explicit invalid data and broken control evidence without private strings', () => {
  const root = box(); root.textContent = 'PRIVATE VALUE'; root.id = 'SECRET'
  const result = inspectVisualSurface(root, { data: 'invalid', control: 'failed' })
  expect(result.issues).toEqual(['invalid_data', 'control_failure'])
  expect(JSON.stringify(result)).not.toMatch(/PRIVATE|SECRET/)
})
it('bounds traversal and reports unknown for an incomplete clean inspection', () => {
  const root = box()
  for (let i = 0; i < 300; i++) root.append(document.createElement('span'))
  const result = inspectVisualSurface(root)
  expect(result.inspected).toBe(256)
  expect(result.truncated).toBe(true)
  expect(result.outcome).toBe('unknown')
})
it('uses existing offer authority for deduplication and never reports unknown as success', async () => {
  const bodies: string[] = []
  const ack = new RenderAckCoordinator('https://example.test', 'token', 'session', async (_url, init) => {
    bodies.push(String(init?.body)); return new Response(null, { status: 204 })
  }, () => 10, 'turn')
  ack.offer({ type: 'flade_ack_offer', session_id: 'session', run_id: 'run', connection_id: 'connection', surface_id: 'surface', revision: 1, nonce: 'nonce', block_index: 0, start: 0, end: 9 })
  const source = { blockIndex: 0, start: 0, end: 9, turn: 'turn' }
  reportVisualDiagnostics(ack, source, inspectVisualSurface(null))
  expect(bodies).toHaveLength(0)
  const failure = inspectVisualSurface(box(), { control: 'failed' })
  reportVisualDiagnostics(ack, source, failure)
  reportVisualDiagnostics(ack, source, failure)
  await Promise.resolve()
  expect(bodies).toHaveLength(1)
  expect(JSON.parse(bodies[0]!)).toMatchObject({ outcome: 'render_failed', surface_id: 'surface', revision: 1, run_id: 'run' })
  ack.close()
})
it('distinguishes a clipped map viewport from clipped controls inside it', () => {
  const root=box(), map=box();root.append(map)
  map.dataset.visualViewport='map';map.style.overflow='hidden'
  Object.defineProperty(map,'scrollWidth',{value:600})
  expect(inspectVisualSurface(root).issues).toEqual([])
  const control=box();map.append(control);control.style.overflow='hidden'
  Object.defineProperty(control,'scrollWidth',{value:600})
  expect(inspectVisualSurface(root).issues).toEqual(['clipping'])
})
