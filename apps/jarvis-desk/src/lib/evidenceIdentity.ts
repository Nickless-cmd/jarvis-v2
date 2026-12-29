// Kald-id'er er kun entydige inden for en runde. Ældre beskeder kan mangle runden.
export function evidenceKey(id: string, round?: string) {
  return JSON.stringify([round || null, id])
}

export function roundNote(round?: string) {
  if (typeof round !== 'string') return ''
  const number = round.match(/:round:([0-9]{1,6})$/)?.[1]
  return number ? ' · runde ' + number : ''
}
