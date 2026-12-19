import { useEffect, useRef } from 'react'
import { startRoutineUpdatePoll } from './routineUpdatePoll'
import type { ApiConfig, ChatMessage } from './types'

export function useRoutineUpdates(
  config: ApiConfig | null,
  sessionId: string | null,
  foreground: boolean,
  onMessages: (messages: ChatMessage[]) => void,
  onDenied: () => void,
): void {
  const handlers = useRef({ onMessages, onDenied })
  handlers.current = { onMessages, onDenied }
  const scope = `${config?.apiBaseUrl || ''}\0${config?.authToken || ''}\0${sessionId || ''}\0${foreground}`
  const currentScope = useRef(scope)
  currentScope.current = scope
  const previousCredential = useRef('')
  useEffect(() => {
    const credential = config?.authToken ? `${config.apiBaseUrl}\0${config.authToken}` : ''
    if (previousCredential.current && previousCredential.current !== credential) {
      previousCredential.current = credential
      handlers.current.onDenied()
      return
    }
    previousCredential.current = credential
    if (!config?.authToken) return
    if (!foreground || !sessionId?.startsWith('routine-')) return
    return startRoutineUpdatePoll(config, sessionId,
      (messages) => { if (currentScope.current === scope) handlers.current.onMessages(messages) },
      () => { if (currentScope.current === scope) handlers.current.onDenied() })
  }, [config?.apiBaseUrl, config?.authToken, sessionId, foreground])
}
