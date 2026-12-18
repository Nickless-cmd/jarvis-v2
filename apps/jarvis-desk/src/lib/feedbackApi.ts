import { apiFetch, type ApiConfig } from './api'

export type MessageVote = 'up' | 'down'
export type VoteMap = Record<string, MessageVote>
export type ReactionMap = Record<string, string>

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

export async function sendMessageReaction(
  config: ApiConfig,
  messageId: string,
  reaction: string,
  sessionId: string,
  expectedRevision?: number,
): Promise<{ status: string; reaction: string; revision?: number }> {
  return apiFetch<{ status: string; reaction: string; revision?: number }>(
    config,
    `/chat/messages/${encodeURIComponent(messageId)}/reaction`,
    { method: 'POST', body: { reaction, session_id: sessionId, expected_revision: expectedRevision }, retries: 0 },
  )
}

export async function hentSessionReactions(
  config: ApiConfig,
  sessionId: string,
): Promise<ReactionMap> {
  const res = await apiFetch<{ reactions?: Record<string, unknown> }>(
    config,
    `/chat/sessions/${encodeURIComponent(sessionId)}/reactions`,
  )
  const raw = res?.reactions
  if (!raw || typeof raw !== 'object') return {}
  return Object.fromEntries(Object.entries(raw).filter((entry): entry is [string, string] => typeof entry[1] === 'string'))
}

export async function hentJarvisReactions(config: ApiConfig, sessionId: string): Promise<ReactionMap> {
  const res = await apiFetch<{ reactions?: Record<string, unknown> }>(
    config, `/chat/sessions/${encodeURIComponent(sessionId)}/assistant-reactions`,
  )
  return Object.fromEntries(Object.entries(res?.reactions ?? {}).filter(
    (entry): entry is [string, string] => typeof entry[1] === 'string' && entry[1].length > 0,
  ))
}


export interface ReactionState { reactions: ReactionMap; revisions: Record<string, number> }
export async function hentReactionState(config: ApiConfig, sessionId: string): Promise<ReactionState> {
  return apiFetch(config, `/chat/sessions/${encodeURIComponent(sessionId)}/reaction-state`)
}

export type SurfaceVoteMap = Record<string, Record<string, MessageVote>>

/**
 * Tommel op/ned på ÉN flade i et svar (række 83). Scopet til besked + flade;
 * `user_id` sættes udelukkende server-side og sendes aldrig herfra.
 */
export async function sendSurfaceFeedback(
  config: ApiConfig,
  messageId: string,
  surfaceId: string,
  vote: MessageVote | '',
  sessionId: string,
  revision = 0,
  surfaceType = '',
): Promise<{ status: string; surface_id?: string; vote?: MessageVote | '' }> {
  const body: Record<string, unknown> = {
    surface_id: surfaceId,
    vote,
    revision,
    session_id: sessionId,
  }
  if (surfaceType) body.surface_type = surfaceType
  return apiFetch(
    config,
    `/chat/messages/${encodeURIComponent(messageId)}/surface-feedback`,
    { method: 'POST', body, retries: 0 },
  )
}

/** Brugerens egne flade-stemmer: message_id → surface_id → vote. */
export async function hentSurfaceFeedback(
  config: ApiConfig,
  sessionId: string,
): Promise<SurfaceVoteMap> {
  const res = await apiFetch<{ votes?: Record<string, unknown> }>(
    config,
    `/chat/sessions/${encodeURIComponent(sessionId)}/surface-feedback`,
  )
  const ud: Record<string, Record<string, MessageVote>> = {}
  for (const [mid, per] of Object.entries(res?.votes ?? {})) {
    if (!per || typeof per !== 'object') continue
    for (const [sid, v] of Object.entries(per as Record<string, unknown>)) {
      if (v === 'up' || v === 'down') (ud[mid] ??= {})[sid] = v
    }
  }
  return ud
}
