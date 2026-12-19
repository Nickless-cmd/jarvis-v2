import type { ChatMessage } from './types'

/** Replace scoped routine snapshots by ID without touching other messages. */
export function mergeRoutineMessages<T extends ChatMessage>(
  local: T[], incoming: ChatMessage[], previousIds: Set<string>,
): ChatMessage[] {
  const byId = new Map(incoming.filter((item) => item?.id && item.role === 'assistant').map((item) => [item.id, item]))
  const result: ChatMessage[] = []
  for (const item of local) {
    const replacement = byId.get(item.id)
    if (replacement) { result.push(replacement); byId.delete(item.id) }
    else if (!previousIds.has(item.id) && !item.id.startsWith('message-routine-')) result.push(item)
  }
  result.push(...byId.values())
  return result
}
