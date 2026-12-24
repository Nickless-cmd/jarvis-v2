import { expect, it } from 'vitest'
import { nexusManifest } from './manifest'

it('locks the manifest scalar fields exactly', () => {
  expect(Object.isFrozen(nexusManifest)).toBe(true)
  expect(nexusManifest.mode).toBe('read-only')
  expect(nexusManifest.authentication).toBe('host-account')
  expect(nexusManifest.activation).toBe('account-opt-in-while-panel-open')
})

it('locks the exact capability list (any addition, removal or change fails)', () => {
  expect([...nexusManifest.capabilities].sort()).toEqual([
    'nexus.evidence.read',
    'nexus.inbox.read',
    'nexus.peer.read',
    'nexus.read',
    'nexus.review.read',
    'nexus.self',
    'nexus.shared.read',
    'nexus.task.read',
    'nexus.workspace.read',
  ])
  expect(nexusManifest.capabilities).toHaveLength(9)
})

it('locks the manifest key set so new grant fields cannot appear silently', () => {
  expect(Object.keys(nexusManifest).sort()).toEqual(['activation', 'authentication', 'capabilities', 'entry', 'id', 'mode', 'version'])
})
