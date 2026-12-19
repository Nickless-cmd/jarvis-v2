import { Fragment, useRef, type ComponentProps } from 'react'
import type { CompactionStats } from '../../lib/api'
import type { LocalMessage } from '../../contexts/SessionContext'
import type { StreamState } from '../../lib/streamReducer'
import { liveBlokke } from '../../lib/streamReducer'
import { erLevendeTransport } from '../../lib/svarPacing'
import { withoutPauseAsk } from '../../lib/pauseAsk'
import type { ApiConfig } from '../../lib/api'
import { forsteGodkendelse } from '../../lib/godkendelseIFolden'
import { MessageRow } from '../rich/MessageRow'
import { HistoriskGodkendelse } from '../rich/HistoriskGodkendelse'
import { CompactionNotice } from '../transcript/CompactionNotice'
import { NyeBeskederLinje } from '../transcript/NyeBeskederLinje'

type RowProps = ComponentProps<typeof MessageRow>
export interface LiveCodeRow { id: string; props: RowProps }

/** Project the existing live state without changing its pacing or blocks. */
export function liveCodeRow(stream: Pick<StreamState, 'activeRunId' | 'blocks' | 'skillFlade' | 'status' | 'finalAnswerStarted'
  | 'svarLaast' | 'arbejdeEfterSvar' | 'rundeEtiketter' | 'tankeResumeer' | 'turId' | 'workingStep' | 'workingStepRunde' | 'usage'>
  & { elapsedMs?: number }, config?: ApiConfig, options: {
  onAnswerPaced?: () => void; filterQuestions?: boolean; elapsedMs?: number
} = {}): LiveCodeRow | null {
  if (!stream.activeRunId) return null
  const blocks = liveBlokke(stream)
  return { id: stream.activeRunId, props: {
    presentation: 'code', role: 'assistant', density: 'compact',
    blocks: options.filterQuestions ? withoutPauseAsk(blocks) : blocks,
    streaming: erLevendeTransport(stream.status), finalAnswerStarted: stream.finalAnswerStarted || stream.svarLaast,
    arbejdeEfterSvar: stream.arbejdeEfterSvar, rundeEtiketter: stream.rundeEtiketter,
    tankeResumeer: stream.tankeResumeer, config, runId: stream.activeRunId, turId: stream.turId,
    workingStep: stream.workingStep, workingStepRunde: stream.workingStepRunde, onAnswerPaced: options.onAnswerPaced,
    elapsedMs: options.elapsedMs ?? stream.elapsedMs ?? 0, tokens: stream.usage.output,
  } }
}

/** CodeView's conversation rows, keyed by their run through live → saved.
 * Work-round grouping belongs to the shared round projection. The
 * common wrapper prevents the saved-message handoff from remounting its text.
 */
export function CodeMessageRows({ messages, live, follow, savedProps, compactions = new Map(), nyeFra }: {
  messages: readonly LocalMessage[]
  live?: LiveCodeRow | null
  follow?: LiveCodeRow | null
  savedProps: (message: LocalMessage) => RowProps
  compactions?: Map<string, CompactionStats>
  nyeFra?: string | null
}) {
  const turnKeys = useRef(new Map<string, string>())
  for (const row of [live, follow]) {
    if (row) turnKeys.current.set(row.id, row.props.turId ?? row.id)
  }
  while (turnKeys.current.size > 512) turnKeys.current.delete(turnKeys.current.keys().next().value!)
  const keyForRun = (id: string) => `run:${turnKeys.current.get(id) ?? id}`
  const rows: Array<{ key: string; message?: LocalMessage; live?: LiveCodeRow }> = messages.map((message) => ({
    key: message.role === 'assistant' && message.run_id ? keyForRun(message.run_id) : `message:${message.id}`,
    message,
  }))
  for (const row of [live, follow]) {
    if (!row) continue
    const existing = rows.find((entry) => entry.key === keyForRun(row.id))
    if (existing) existing.live = row
    else rows.push({ key: keyForRun(row.id), live: row })
  }
  return <>{rows.map((row) => {
    const m = row.message
    if (m?.role === 'compact_marker') return <div key={row.key} data-rail-id={m.id} className="msg-block">
      <CompactionNotice stats={compactions.get(m.id)} />
    </div>
    if (m?.role === 'approval_request') return <div key={row.key} data-rail-id={m.id} className="msg-block">
      <HistoriskGodkendelse data={forsteGodkendelse(m.content_json)} />
    </div>
    return <Fragment key={row.key}>
      {m && m.id === nyeFra && <div className="msg-block"><NyeBeskederLinje /></div>}
      <div key="message" data-rail-id={m?.id} className="msg-block"
        data-turn-key={row.key} data-run-id={row.live?.id ?? m?.run_id}
        data-just-completed={m?.clientStatus === 'server_missing_keep_stream' ? '' : undefined}>
        <StableCodeMessage props={row.live ? row.live.props : savedProps(m!)} />
      </div>
    </Fragment>
  })}</>
}

/** The logical turn key must also survive MessageRow's inner transcript key. */
function StableCodeMessage({ props }: { props: RowProps }) {
  const turnId = useRef(props.turId ?? props.runId ?? props.beskedId)
  return <MessageRow {...props} turId={turnId.current} />
}
