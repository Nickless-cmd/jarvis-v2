import type { ContentBlock } from './sseProtocol'

/** The runtime owns terminal intent. The pacer owns first visible content.
 * Explicit delivery metadata prevents an older partial answer from opening
 * this gate while the new terminal block is still empty in paced output. */
export function terminalContentVisible(
  blocks: readonly ContentBlock[], started: boolean,
): boolean {
  if (!started) return false
  const terminal = blocks.filter((b) => b.type === 'text' && b.delivery === 'terminal')
  if (terminal.length) return terminal.some((b) => b.type === 'text' && b.text.trim().length > 0)
  // Ingen terminal-slot erklæret. Ældre relays giver grænsen UDEN nogen
  // indholds-slot — så er der intet at skjule. Findes der derimod tekst, er
  // den en tidligere delvis besvarelse, og den må ikke vises som svaret.
  return !blocks.some((b) => b.type === 'text')
}
