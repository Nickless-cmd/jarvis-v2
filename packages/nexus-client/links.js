/** Fragment-only entity references. Links carry no server, credential or authority. */
const routes = {
  review: ['reviews', 'review.read', 'review_id', {}],
  evidence: ['evidence', 'evidence.read', 'evidence_id', {}],
  message: ['inbox', 'inbox.read', 'message_id', {}],
  thread: ['inbox', 'thread.read', 'thread_id', { include_bodies: true, limit: 30, order: 'desc' }],
  room: ['rooms', 'room.read', 'room_id', { limit: 30, order: 'desc', include_bodies: true }],
  task: ['tasks', 'task.comments', 'side_task_id', { limit: 30, order: 'desc' }],
  workspace: ['privateFiles', 'workspace.list', 'workspace_id', { depth: 1 }],
  'shared-workspace': ['sharedFiles', 'shared.file.list', 'workspace_id', {}],
};
const safeId = /^[a-zA-Z0-9_-]{1,160}$/;
export function parseNexusLink(hash) {
  if (typeof hash !== 'string' || hash.length > 200) return null;
  const match = /^#nexus\/([a-z-]+)\/([a-zA-Z0-9_-]+)$/.exec(hash);
  if (!match || !Object.hasOwn(routes, match[1]) || !safeId.test(match[2])) return null;
  const [tab, operation, key, defaults] = routes[match[1]];
  return { tab, operation, params: { ...defaults, [key]: match[2] } };
}
export function nexusLinkFor(operation, params) {
  for (const [kind, [, op, key]] of Object.entries(routes)) {
    if (operation === op && typeof params[key] === 'string' && safeId.test(params[key]))
      return '#nexus/' + kind + '/' + params[key];
  }
  return null;
}
