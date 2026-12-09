/** Bundled opt-in client, not a third-party plugin installer or a new permission grant. */
export const nexusManifest = Object.freeze({
  id: 'nexus',
  version: '0.1.0',
  entry: 'surface:nexus',
  authentication: 'host-account',
  mode: 'read-only',
  activation: 'explicit-while-panel-open',
  capabilities: ['nexus.inbox.read', 'nexus.peer.read', 'nexus.task.read', 'nexus.workspace.read', 'nexus.shared.read'],
})
export const NEXUS_OPEN_EVENT = 'jarvis:nexus-open'
