interface RejectedSession { apiBaseUrl: string; authToken: string | null }

const listeners = new Set<(session: RejectedSession) => void>()

export function onUnauthorized(listener: (session: RejectedSession) => void): () => void {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

export function reportUnauthorized(session: RejectedSession): void {
  for (const listener of listeners) listener(session)
}
