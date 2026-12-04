import { apiFetch, type ApiConfig } from './api'

export type MessageVote = 'up' | 'down'
export type VoteMap = Record<string, MessageVote>

/**
 * Send tommel op/ned på ét assistent-svar. Tom streng fortryder (sletter
 * rækken på serveren). `user_id` sættes udelukkende server-side via
 * `current_user_id()` og må aldrig sendes fra klienten.
 */
export async function sendMessageFeedback(
  config: ApiConfig,
  messageId: string,
  vote: MessageVote | '',
  sessionId: string,
): Promise<{ status: string; vote: MessageVote | '' }> {
  return apiFetch<{ status: string; vote: MessageVote | '' }>(
    config,
    `/chat/messages/${encodeURIComponent(messageId)}/feedback`,
    {
      method: 'POST',
      body: { vote, session_id: sessionId },
      retries: 0,
    },
  )
}

/**
 * Læs brugerens eksisterende stemmer for en samtale fra serveren, så knapperne
 * viser serverens sandhed efter reload og sessionsskift.
 */
export async function hentSessionFeedback(
  config: ApiConfig,
  sessionId: string,
): Promise<VoteMap> {
  const res = await apiFetch<{ votes?: Record<string, unknown> }>(
    config,
    `/chat/sessions/${encodeURIComponent(sessionId)}/feedback`,
  )
  const raw = res?.votes
  if (!raw || typeof raw !== 'object') return {}
  const ud: VoteMap = {}
  for (const [id, v] of Object.entries(raw)) {
    if (v === 'up' || v === 'down') ud[id] = v
  }
  return ud
}
