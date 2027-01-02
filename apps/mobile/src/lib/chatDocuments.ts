import { apiFetch } from './apiClient'
import type { ApiConfig } from './types'

/**
 * Samtale-dokumenter (chat_document) til mobilen. Samme rute som Desk
 * bruger (`GET /chat/sessions/{id}/documents`). Ingen tom-fallback: et
 * manglende eller uventet svar er en fejl, ikke "ingen dokumenter".
 * Delingsstatus hentes separat pr. dokument af SharingBadge, saa listen
 * aldrig viser en gammel eller gættet status.
 */
export interface ChatDocument {
  id: string
  title: string
  version: number
  updatedAt: string
}

interface RawDocument {
  id?: unknown
  title?: unknown
  version?: unknown
  updated_at?: unknown
}

export async function fetchSessionDocuments(
  config: ApiConfig, sessionId: string,
): Promise<ChatDocument[]> {
  const raw = await apiFetch<{ documents?: RawDocument[] }>(
    config, `/chat/sessions/${encodeURIComponent(sessionId)}/documents`)
  if (!Array.isArray(raw?.documents)) throw new Error('Uventet svar fra /documents')
  return raw.documents
    .filter((d) => d && typeof d.id === 'string' && d.id)
    .map((d) => ({
      id: d.id as string,
      title: typeof d.title === 'string' ? d.title : '',
      version: typeof d.version === 'number' ? d.version : 1,
      updatedAt: typeof d.updated_at === 'string' ? d.updated_at : '',
    }))
}
