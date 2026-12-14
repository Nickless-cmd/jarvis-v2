/** Bounded polling of scoped durable message hints. No persistent cache or notifications outside this view. */
export function watchInboxChanges(client, { onChanges, onStatus, isPaused = () => false }) {
  let stopped = false, timer, cursor, failures = 0;
  const seen = new Set();
  const kinds = new Set(['nexus.message_received', 'nexus.message_sent', 'nexus.peer_message_sent',
    'nexus.message_read', 'nexus.message_acknowledged']);
  async function poll() {
    if (stopped) return;
    if (isPaused()) { onStatus('Message activity paused.'); schedule(); return; }
    onStatus('Checking message activity…');
    try {
      const result = await client.read('inbox.changes', { ...(cursor ? { cursor } : {}), limit: 50 });
      if (stopped || isPaused()) return;
      if (typeof result.cursor !== 'string' || !/^v1:(0|[1-9][0-9]{0,18}):([a-f0-9]{24}|empty)$/.test(result.cursor)
          || !Array.isArray(result.changes) || result.changes.length > 100
          || typeof result.resync_required !== 'boolean' || typeof result.has_more !== 'boolean')
        throw new Error('Unsupported activity response.');
      // Validate the entire batch before advancing the cursor or notifying.
      for (const change of result.changes) {
        if (!change || typeof change.event_id !== 'string' || !/^[1-9][0-9]{0,18}$/.test(change.event_id)
            || typeof change.message_id !== 'string' || !/^[A-Za-z0-9_-]{1,120}$/.test(change.message_id)
            || !kinds.has(change.kind)) throw new Error('Unsupported activity change.');
      }
      const initial = cursor === undefined;
      const fresh = [];
      for (const change of result.changes) {
        if (seen.has(change.event_id)) continue;
        seen.add(change.event_id); fresh.push(change);
      }
      while (seen.size > 256) seen.delete(seen.values().next().value);
      cursor = result.cursor; failures = 0;
      if (fresh.length || result.resync_required)
        onChanges({ initial, count: fresh.length, resyncRequired: result.resync_required });
      onStatus(result.has_more ? 'More message activity is pending; checking every 30 seconds.'
        : 'Message activity checked every 30 seconds. Other views refresh every minute.');
    } catch {
      if (!stopped) {
        failures++;
        onStatus('Message activity unavailable. Ordinary minute refresh remains active.');
      }
    } finally { if (!stopped) schedule(); }
  }
  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(poll, Math.min(120000, 30000 * 2 ** Math.min(failures, 2)));
  }
  void poll();
  return () => { stopped = true; clearTimeout(timer); seen.clear(); cursor = undefined; };
}
