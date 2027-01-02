import { useVoiceConversation } from '../lib/useVoiceConversation'
import { voiceText } from '../state/StreamContext'
import { useVoiceSender, voiceNeedsAttention, type Options } from './useVoiceSender'

export type { Options } from './useVoiceSender'

// Et afbrudt talesvar stopper oplæsningen, aldrig Desk-opgaven. Kun en
// kvittering fra vores egen POST må starte oplæsning af næste svar.
export function useVoiceTurn(options: Options) {
  const { config, sessions, stream, settings, mode } = options
  const { sendMessage, followup } = useVoiceSender(options)
  const owns = !!sessions.activeId && sessions.activeId === stream.ejerSession
  return useVoiceConversation(config, {
    scope: mode,
    session: sessions.activeId,
    followup,
    toolBusy: owns && !voiceNeedsAttention(options) && stream.state.status === 'working' &&
      (!!stream.state.workingStep || stream.state.blocks.some(b => b?.type === 'tool_use')),
    status: owns ? stream.state.status : 'idle',
    blocks: owns ? stream.state.blocks : [],
    runId: owns ? stream.state.activeRunId : null,
    completed: owns ? stream.completed : null,
    sendMessage,
    extractText: voiceText,
    readAllResponses: settings.stemme,
  })
}
