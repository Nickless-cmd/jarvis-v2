/** Bundled opt-in client, not a third-party plugin installer or a new permission grant. */
export const nexusManifest = Object.freeze({
  id: 'nexus',
  version: '0.2.10',
  entry: 'surface:nexus',
  authentication: 'host-account',
  mode: 'read-only',
  activation: 'account-opt-in-while-panel-open',
  capabilities: ['nexus.self', 'nexus.read', 'nexus.inbox.read', 'nexus.peer.read', 'nexus.task.read', 'nexus.workspace.read', 'nexus.shared.read', 'nexus.review.read', 'nexus.evidence.read'],
})
export const NEXUS_OPEN_EVENT = 'jarvis:nexus-open'
