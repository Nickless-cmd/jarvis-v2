import { useMemo } from 'react'
import type { ChatMessage } from '../lib/apiTypes'
import type { ContentBlock } from '../lib/sseProtocol'
import { buildEnvironmentEvidence, mergeEnvironmentEvidence } from '../lib/environmentEvidence'
import { recordedSources } from '../lib/recordedSources'

type Stream = { status: string; activeRunId?: string | null; blocks: ContentBlock[] }
const empty = mergeEnvironmentEvidence()
const none: ChatMessage[] = []

export function messageEvidence(messages: readonly ChatMessage[], base: string) {
  const groups = []
  const records = []
  for (const m of messages) {
    if (!m?.id || !Array.isArray(m.content)) continue
    if (m.role === 'assistant') {
      groups.push(buildEnvironmentEvidence([m.content], { message: m.id, run: m.run_id, at: m.created_at }))
    }
    records.push(...recordedSources(m, base))
  }
  return { history: mergeEnvironmentEvidence(...groups), records: records.reverse() }
}

// The transcript owns suppression during streaming and final drain. Its array
// can change every tick even when the visible set is unchanged. Cache against
// the original history and the few excluded message IDs, never the text clock.
export function useConversationEvidence(
  messages: readonly ChatMessage[], visible: readonly ChatMessage[], base: string,
  enabled: boolean, local: Stream, followed: Stream, follow: boolean,
) {
  const excluded = useMemo(() => {
    if (!enabled || messages.length === visible.length) return '[]'
    const shown = new Set(visible)
    return JSON.stringify(messages.filter(m => !shown.has(m)).map(m => m.id))
  }, [enabled, messages, visible])
  const { history, records } = useMemo(() => {
    if (!enabled) return messageEvidence(none, base)
    const omit = new Set<string>(JSON.parse(excluded))
    return messageEvidence(omit.size ? messages.filter(m => !omit.has(m.id)) : messages, base)
  }, [enabled, base, messages, excluded])

  const current = useMemo(() => enabled && local.status === 'working'
    ? buildEnvironmentEvidence([local.blocks], { run: local.activeRunId || undefined }) : empty,
  [enabled, local.blocks, local.status, local.activeRunId])
  const remote = useMemo(() => enabled && follow && followed.status === 'working'
    ? buildEnvironmentEvidence([followed.blocks], { run: followed.activeRunId || undefined }) : empty,
  [enabled, follow, followed.blocks, followed.status, followed.activeRunId])
  return useMemo(() => ({ ...mergeEnvironmentEvidence(history, current, remote), records }),
    [history, current, remote, records])
}
