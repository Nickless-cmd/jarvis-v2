import { useCallback, useLayoutEffect, useRef } from 'react'
import { Alert } from 'react-native'
import { apiFetch } from '../lib/apiClient'
import { gemIndstillinger, tilStreamFelter, type ChatIndstillinger } from '../lib/chatSettings'
import type { ApiConfig, ChatSession } from '../lib/types'
import { activePauseAsk } from '../lib/pauseAsk'
import type { useSessions } from '../state/SessionContext'
import type { useStream } from '../state/StreamContext'

export type Options = {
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
  onDraft?: () => void
}

type Receipt = { runId: string } | { draft: true; reason: string }

export function voiceBusy(options: Options) {
  return options.busy || options.stream.state.status === 'working' || options.stream.hasPendingSend()
}

export function voiceNeedsAttention({ sessions, stream }: Options) {
  const { approval, state } = stream
  if (approval && (!approval.sessionId || approval.sessionId === sessions.activeId)) return true
  const live = stream.ejerSession === sessions.activeId && state.status === 'working'
  return !!activePauseAsk(sessions.messages ?? [], live ? state.blocks : [], live ? state.activeRunId ?? undefined : undefined)
}

export function voiceDraft(options: Options, text: string, reason: string): Receipt {
  options.draft(text)
  options.onDraft?.()
  Alert.alert('Din besked ligger i skrivefeltet', reason)
  return { draft: true, reason }
}

// Begge stemmeveje bruger samme session og tilladelser som en skrevet besked.
// Abort afbryder kun ventetiden på kvitteringen, aldrig et allerede sendt job.
export function useVoiceSender(options: Options) {
  const latest = useRef(options)
  useLayoutEffect(() => { latest.current = options })
  const sendMessage = useCallback(async (
    text: string, signal?: AbortSignal, onVoiceAnswer?: (text:string)=>void,
  ): Promise<Receipt> => {
    const options = latest.current
    const { config, sessions, stream, settings, mode } = options
    const draft = (reason: string) => voiceDraft(options, text, reason)
    const blocked = () => {
      const current = latest.current
      if (signal?.aborted || current.config !== config || current.mode !== mode) throw new Error('Afbrudt')
      if (voiceNeedsAttention(current)) return 'Svar på spørgsmålet i samtalen, inden du sender beskeden.'
      if (current.offline) return 'Forbindelsen mangler. Send selv beskeden, når du er online.'
      if (voiceBusy(current)) return 'Jarvis arbejder stadig. Du kan sende beskeden, når du er klar.'
      if (current.blocked || current.sessions.sessionLoadError || (sessions.activeId && current.sessions.loading)) return 'Tjek samtalen, inden du sender beskeden.'
    }
    if (!config) throw new Error('Samtalen er skiftet')
    const reason = blocked()
    if (reason) return draft(reason)
    if (mode === 'code' && (!sessions.activeId || sessions.activeSession?.kind !== 'code' || sessions.activeSession.id !== sessions.activeId)) {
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
      // The live call owns an abort signal and a terminal callback on the
      // exact SSE request. A slow acknowledgement must not detach the audio.
      const timer = onVoiceAnswer && signal ? undefined :
        setTimeout(() => fail(new Error('Mangler kvittering fra Jarvis')), 15000)
      signal?.addEventListener('abort', abort)
      try {
        stream.send(config, id, text, {
          ...tilStreamFelter(settings, mode === 'code'),
          voiceMode: true,
          ...(onVoiceAnswer ? {onVoiceAnswer} : {}),
          onAccepted: runId => { clear(); resolve({ runId }) },
          onRejected: fail,
        })
      } catch { fail(new Error('Kunne ikke sende beskeden')) }
    })
  }, [])
  const followup = useCallback(async (text: string, runId: string, signal: AbortSignal) => {
    const { config, sessions, mode } = latest.current
    const session = sessions.activeId
    const valid = () => {
      const o = latest.current
      return !signal.aborted && o.config === config && o.mode === mode && o.sessions.activeId === session &&
        !o.blocked && !o.offline && !o.sessions.sessionLoadError && !voiceNeedsAttention(o)
    }
    if (!session || !config || !valid() || latest.current.stream.ejerSession !== session)
      throw new Error('Samtalen skiftede')
    const result = await apiFetch<{session_id:string;run_id:string;text:string}>(config,'/chat/voice/reply',{
      method:'POST', body:{session_id:session,run_id:runId,message:text}, signal,
    })
    if (!valid() || result.session_id !== session || result.run_id !== runId || !result.text?.trim())
      throw new Error('Svaret tilhører en anden tur')
    return result.text
  }, [])
  return { latest, sendMessage, followup }
}
