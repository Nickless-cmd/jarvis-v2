import { useLayoutEffect, useRef } from 'react'
import { Alert } from 'react-native'
import { gemIndstillinger, tilStreamFelter, type ChatIndstillinger } from '../lib/chatSettings'
import type { ApiConfig, ChatSession } from '../lib/types'
import { useVoiceConversation } from '../lib/useVoiceConversation'
import type { useSessions } from '../state/SessionContext'
import { voiceText, type useStream } from '../state/StreamContext'

type Options = {
  config: ApiConfig | null
  sessions: ReturnType<typeof useSessions>
  stream: ReturnType<typeof useStream>
  mode: 'chat' | 'code'
  settings: ChatIndstillinger
  create: () => Promise<ChatSession>
  busy: boolean
  offline: boolean
  blocked: boolean
  draft: (text: string) => void
}

type Receipt = { runId: string } | { draft: true; reason: string }

// Et afbrudt talesvar stopper oplæsningen, aldrig Desk-opgaven. Kun en
// kvittering fra vores egen POST må starte oplæsning af næste svar.
export function useVoiceTurn(options: Options) {
  const { config, sessions, stream, settings, mode } = options
  const latest = useRef(options)
  useLayoutEffect(() => { latest.current = options })
  const owns = !!sessions.activeId && sessions.activeId === stream.ejerSession
  const sendMessage = async (text: string, signal?: AbortSignal): Promise<Receipt> => {
    const draft = (reason: string): Receipt => {
      options.draft(text)
      Alert.alert('Din besked ligger i skrivefeltet', reason)
      return { draft: true, reason }
    }
    const blocked = () => {
      const current = latest.current
      if (signal?.aborted || current.config !== config || current.mode !== mode) throw new Error('Afbrudt')
      if (current.offline) return 'Forbindelsen mangler. Send selv beskeden, når du er online.'
      if (current.busy || stream.hasPendingSend()) return 'Jarvis arbejder stadig. Du kan sende beskeden, når du er klar.'
      if (current.blocked || current.sessions.sessionLoadError) return 'Tjek samtalen, inden du sender beskeden.'
    }
    if (!config || latest.current.sessions.activeId !== sessions.activeId) throw new Error('Samtalen er skiftet')
    const reason = blocked()
    if (reason) return draft(reason)
    if (mode === 'code' && (!sessions.activeId || sessions.activeSession?.kind !== 'code')) {
      return draft('Åbn en delt samtale fra Desk, før du sender beskeden.')
    }
    let id = sessions.activeId
    if (!id) {
      const session = await options.create()
      id = session.id
      if (!id || (latest.current.sessions.activeId && latest.current.sessions.activeId !== id)) {
        throw new Error('Samtalen er skiftet')
      }
      const changed = blocked()
      if (changed) return draft(changed)
      void gemIndstillinger(id, settings)
    }

    return new Promise<Receipt>((resolve, reject) => {
      const clear = () => { clearTimeout(timer); signal?.removeEventListener('abort', abort) }
      const fail = (error: Error) => { clear(); reject(error) }
      const abort = () => fail(new Error('Afbrudt'))
      const timer = setTimeout(() => fail(new Error('Mangler kvittering fra Jarvis')), 15000)
      signal?.addEventListener('abort', abort)
      try {
        stream.send(config, id, text, {
          ...tilStreamFelter(settings, mode === 'code'),
          onAccepted: runId => { clear(); resolve({ runId }) },
          onRejected: fail,
        })
      } catch { fail(new Error('Kunne ikke sende beskeden')) }
    })
  }
  return useVoiceConversation(config, {
    scope: mode,
    status: owns ? stream.state.status : 'idle',
    blocks: owns ? stream.state.blocks : [],
    runId: owns ? stream.state.activeRunId : null,
    completed: owns ? stream.completed : null,
    sendMessage,
    extractText: voiceText,
    readAllResponses: settings.stemme,
  })
}
