import type { ContentBlock } from './sseProtocol'

type Annotation = Record<string, string>
type Tool = Pick<Extract<ContentBlock, { type: 'tool_use' }>, 'id' | 'roundKey'>

// Bevar tidligere opslag på rent id. Det reserverede præfiks kan aldrig være et råt id.
export function annotationKey(id: string, round?: string): string {
  return round ? '\0' + JSON.stringify([round, id]) : id
}

export function validToolId(id: unknown): id is string {
  return typeof id === 'string' && !!id.trim() && !id.includes('\0')
}

export function annotationFor(labels: Annotation | undefined, tool: Tool): string | undefined {
  if (!labels || !validToolId(tool.id)) return
  const key = annotationKey(tool.id, tool.roundKey)
  if (Object.hasOwn(labels, key)) return labels[key]
  return Object.hasOwn(labels, tool.id) ? labels[tool.id] : undefined
}

// Slå sene eller genafspillede etiketter op i hele beskeden, før grupperne tegnes.
export function mergeAnnotations(blocks: ContentBlock[], saved: Annotation, live?: Annotation): Annotation {
  const values = { ...saved, ...live }
  const seen = new Set<string>()
  for (const b of blocks) {
    if (b?.type !== 'tool_use' || !validToolId(b.id) || !Object.hasOwn(values, b.id)) continue
    if (seen.has(b.id)) delete values[b.id]
    else seen.add(b.id)
  }
  return values
}

export function addAnnotation(current: Annotation | undefined, keys: string[], text: string) {
  if (!text || keys.every(k => current?.[k] === text)) return current
  return { ...current, ...Object.fromEntries(keys.map(k => [k, text])) }
}
