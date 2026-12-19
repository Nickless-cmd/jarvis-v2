/** Test fixtures render the same presentation as the application. */
import type { ContentBlock } from '../lib/sseProtocol'
import type { ApiConfig } from '../lib/api'
import { ChatFlowPresentation } from '../components/rich/ChatFlowPresentation'

export function FoldScenarie({ blocks, streaming, arbejdeEfterSvar, beskedId, runId, turId,
  config, rundeEtiketter, varighedSekunder, tokens, workingStep, workingStepRunde, svarRuller, elapsedMs }: {
  blocks: ContentBlock[]; streaming: boolean; arbejdeEfterSvar?: boolean
  beskedId?: string; runId?: string | null; turId?: string | null; config?: ApiConfig
  rundeEtiketter?: Record<string, string>; varighedSekunder?: number | null; tokens?: number
  workingStep?: string | null; svarRuller?: boolean; elapsedMs?: number
  skjulAktivRunde?: boolean; workingStepRunde?: string | null; runtimeBlokke?: ContentBlock[]
}) {
  return <ChatFlowPresentation blocks={blocks} streaming={streaming} density="compact"
    status={streaming ? 'working' : 'done'} finalAnswerStarted={false}
    arbejdeEfterSvar={arbejdeEfterSvar} beskedId={beskedId} runId={runId} turId={turId}
    config={config} rundeEtiketter={rundeEtiketter} varighedSekunder={varighedSekunder ?? (elapsedMs != null ? Math.floor(elapsedMs / 1000) : undefined)}
    tokens={tokens} workingStep={workingStep} workingStepRunde={workingStepRunde} paceFinalAnswer={svarRuller} />
}
