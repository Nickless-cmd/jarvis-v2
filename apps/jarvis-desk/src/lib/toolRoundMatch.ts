import type { ContentBlock } from './sseProtocol'

// Et kald-id kan genbruges i en senere runde. Ældre servere sender kun id.
// undefined = endnu intet kald, null = modstrid eller flere mulige kald.
// Historikken har allerede et indeks pr. id. Liveblokke kan indeholde huller.
export function matchToolIndex(
  blocks: readonly ContentBlock[], id: string, round: unknown, indices?: readonly number[],
): number | null | undefined {
  if (!id || (round != null && typeof round !== 'string')) return null
  let exact: number | undefined
  let unique: number | null | undefined
  for (let i = 0; i < (indices ?? blocks).length; i++) {
    const index = indices ? indices[i]! : i
    const block = blocks[index]
    if (block?.type !== 'tool_use' || block.id !== id || block.anomali === 'uden-kald') continue
    unique = unique === undefined && (!round || !block.roundKey) ? index : null
    if (round && block.roundKey === round) {
      if (exact !== undefined) return null
      exact = index
    }
  }
  return exact ?? unique
}
