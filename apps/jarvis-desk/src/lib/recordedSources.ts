import type { ChatMessage } from './apiTypes'
import { collectAnswerProof } from './answerProof'
import { detectArtifacts, type Artifact } from './artifacts'
import type { FilReference } from './inspectorTargets'
import { recordedExcerpt, type FileExcerpt } from './workPlan'

type Proof = ReturnType<typeof collectAnswerProof>
type Item =
  | { kind: 'test'; log: Proof['tests'][number] }
  | { kind: 'change'; change: Proof['changes'][number] }
  | { kind: 'read'; file: FileExcerpt; call: string }
  | { kind: 'attachment'; file: FilReference }
  | { kind: 'code'; artifact: Artifact }

export interface RecordedSource {
  key: string
  message: string
  run?: string
  at: string
  item: Item
}

function attachmentPath(url: string | undefined, base: string) {
  if (!url || !base) return
  try {
    const target = new URL(url, base)
    if (target.origin !== new URL(base).origin || target.username || target.password ||
      !/^https?:$/.test(target.protocol) || target.search || target.hash) return
    if (/^\/(?:files|attachments)\/[^/]/.test(target.pathname)) return target.pathname
  } catch { /* malformed or unavailable attachment */ }
  return undefined
}

// Only evidence the client received in a displayed message. No journal,
// workspace lookup or request for a newer file to fill historical gaps.
export function recordedSources(m: ChatMessage, base: string): RecordedSource[] {
  const rows: RecordedSource[] = []
  if (!m.id || (m.role !== 'assistant' && m.role !== 'user')) return rows
  const add = (item: Item, id: string | number) => rows.push({
    item, key: JSON.stringify([m.id, m.run_id, item.kind, id]),
    message: m.id, run: m.run_id, at: m.created_at,
  })
  const seen = new Set<string>()
  for (const [index, b] of m.content.entries()) {
    if (!b) continue
    if (b.type === 'file' && !b.mcp_app && b.filename) {
      const attachment_id = typeof b.attachment_id === 'string' ? b.attachment_id.trim() : ''
      const url = attachment_id ? undefined : attachmentPath(b.url, base)
      const key = attachment_id || url
      if (!key || seen.has(key)) continue
      seen.add(key)
      add({ kind: 'attachment', file: {
        navn: b.filename, attachment_id: attachment_id || undefined, url, mime_type: b.mime_type, size_bytes: b.size_bytes,
      } }, key)
    }
    if (m.role !== 'assistant') continue
    if (b.type === 'tool_use' && b.name === 'read_file' && b.id && m.run_id) {
      const file = recordedExcerpt(b)
      if (file) add({ kind: 'read', file, call: b.id }, index)
    }
    if (b.type === 'text' && b.text?.includes('```')) {
      detectArtifacts([b]).forEach((artifact, i) => add({ kind: 'code', artifact }, index + '-' + i))
    }
  }
  if (m.role === 'assistant') {
    const { tests, changes } = collectAnswerProof(m.content)
    for (const log of tests) add({ kind: 'test', log }, log.id)
    for (const change of changes) add({ kind: 'change', change }, change.id)
  }
  return rows
}
