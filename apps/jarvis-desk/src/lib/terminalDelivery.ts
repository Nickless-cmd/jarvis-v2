import type { ContentBlock } from './sseProtocol'

/** The runtime owns terminal intent. The pacer owns first visible content.
 * Explicit delivery metadata prevents an older partial answer from opening
 * this gate while the new terminal block is still empty in paced output. */
export function terminalContentVisible(
  blocks: readonly ContentBlock[], started: boolean,
): boolean {
  if (!started) return false
  const terminal = blocks.filter((b) => b.type === 'text' && b.delivery === 'terminal')
  return terminal.length
    ? terminal.some((b) => b.type === 'text' && b.text.trim().length > 0)
    : true // Older relays provide the boundary without a content slot.
}
