import { largePaste } from './nativePasteStore'
/** Native TextInput exposes replacement text, not a paste event. Recognize only large insertion deltas. */
export function nativePasteInsertion(previous: string, next: string): { inserted: string; remaining: string; prefix: string; suffix: string } | null {
  let start = 0
  while (start < previous.length && start < next.length && previous[start] === next[start]) start++
  let oldEnd = previous.length, newEnd = next.length
  while (oldEnd > start && newEnd > start && previous[oldEnd - 1] === next[newEnd - 1]) { oldEnd--; newEnd-- }
  const inserted = next.slice(start, newEnd)
  return largePaste(inserted) ? { inserted, remaining: next.slice(0, start) + next.slice(newEnd), prefix: next.slice(0, start), suffix: next.slice(newEnd) } : null
}
