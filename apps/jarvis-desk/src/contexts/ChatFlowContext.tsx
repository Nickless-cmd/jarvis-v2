import { createContext, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { ApiConfig, WhoAmI } from '../lib/api'
import {
  DEFAULT_CHAT_FLOW_STATE,
  getChatFlowState,
  patchChatFlowState,
  type ChatFlowState,
} from '../lib/chatFlowApi'

export interface ChatFlowContextValue {
  state: ChatFlowState
  setMessageReactionsEnabled: (enabled: boolean) => Promise<void>
  setPresencePreferences: (value: { presence_enabled?: boolean; presence_timezone?: string; quiet_start?: number; quiet_end?: number }) => Promise<void>
  setFollowupsEnabled: (enabled: boolean) => Promise<void>
  setReactionLearningEnabled: (enabled: boolean) => Promise<void>
}

const FALLBACK: ChatFlowContextValue = {
  state: DEFAULT_CHAT_FLOW_STATE,
  setMessageReactionsEnabled: async () => undefined,
  setReactionLearningEnabled: async () => undefined,
  setFollowupsEnabled: async () => undefined,
  setPresencePreferences: async () => undefined,
}

export const ChatFlowContext = createContext<ChatFlowContextValue>(FALLBACK)

function identityKey(identity: WhoAmI): string {
  return identity.user_id || (identity.role === 'owner' ? 'native-owner' : '')
}

function cacheKey(key: string): string { return `jarvis-desk:chat-flow:${key}` }

function readCached(key: string): ChatFlowState {
  if (!key) return DEFAULT_CHAT_FLOW_STATE
  try {
    const parsed = JSON.parse(localStorage.getItem(cacheKey(key)) || 'null') as ChatFlowState | null
    return parsed?.preference ? { ...DEFAULT_CHAT_FLOW_STATE, ...parsed } : DEFAULT_CHAT_FLOW_STATE
  } catch { return DEFAULT_CHAT_FLOW_STATE }
}

export function ChatFlowProvider({ config, identity, children }: {
  config: ApiConfig
  identity: WhoAmI
  children: ReactNode
}) {
  const key = identityKey(identity)
  const [state, setState] = useState<ChatFlowState>(() => readCached(key))
  const keyRef = useRef(key)
  keyRef.current = key

  const accept = useCallback((owner: string, next: ChatFlowState) => {
    if (!owner || keyRef.current !== owner) return false
    setState(next)
    try { localStorage.setItem(cacheKey(owner), JSON.stringify(next)) } catch { /* cache is optional */ }
    return true
  }, [])

  useEffect(() => {
    setState(readCached(key))
    if (!key) return
    let alive = true
    void getChatFlowState(config).then((next) => {
      if (alive) accept(key, next)
    }).catch(() => { /* Living/cached state remains usable offline. */ })
    const storage = (event: StorageEvent) => {
      if (event.key !== cacheKey(key) || !event.newValue) return
      try { accept(key, JSON.parse(event.newValue) as ChatFlowState) } catch { /* ignore corrupt cache */ }
    }
    window.addEventListener('storage', storage)
    return () => { alive = false; window.removeEventListener('storage', storage) }
  }, [accept, config, key])

  const mutate = useCallback(async (body: {
    message_reactions_enabled?: boolean
    presence_enabled?: boolean; presence_timezone?: string; quiet_start?: number; quiet_end?: number
    followups_enabled?: boolean
    reaction_learning_enabled?: boolean
  }) => {
    const owner = keyRef.current
    try {
      const next = await patchChatFlowState(config, body)
      accept(owner, next)
    } catch {
      // Keep the last confirmed state. Chat presentation must remain usable offline.
    }
  }, [accept, config])

  const value = useMemo<ChatFlowContextValue>(() => ({
    state,
    setMessageReactionsEnabled: (enabled) => mutate({ message_reactions_enabled: enabled }),
    setPresencePreferences: (value) => mutate(value),
    setFollowupsEnabled: (enabled) => mutate({ followups_enabled: enabled }),
    setReactionLearningEnabled: (enabled) => mutate({ reaction_learning_enabled: enabled }),
  }), [mutate, state])

  return <ChatFlowContext.Provider value={value}>{children}</ChatFlowContext.Provider>
}
