/** Tekster for en ventende paste-chip i Composeren. Ren funktion, så ordlyden kan testes. */
import type { PendingPasteView } from '../hooks/usePendingPastes'

export function pasteChipLabel(p: Pick<PendingPasteView, 'lineCount' | 'state' | 'error' | 'durable' | 'exhausted'>): string {
  const base = `Indsat tekst +${p.lineCount} linjer`
  if (p.state === 'syncing') return `${base} — uploader…`
  if (p.state === 'failed') return `${base} — ${p.error ?? 'upload fejlede'}`
  if (p.state === 'synced') return `${base} — klar`
  // local: ikke afsendt endnu. Er teksten kun i hukommelsen, siger vi det ærligt.
  return p.durable ? base : `${base} — kun i hukommelsen`
}

export const PASTE_SEND_BLOCKED = 'Uploaden af den indsatte tekst fejlede — beskeden er ikke sendt. Teksten er stadig her; tryk «Prøv igen».'
