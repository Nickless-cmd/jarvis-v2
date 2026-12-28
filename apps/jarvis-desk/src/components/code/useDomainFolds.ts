import { useMemo, useSyncExternalStore } from 'react'
import { lavVaerdiLager } from '../../lib/vaerdiLager'

// A stable UI key, not a secret. Keep page URLs and cleartext hostnames
// out of preferences, including when a source disappears from the view.
function domainId(host: string) {
  let id = BigInt('0xcbf29ce484222325')
  for (const char of host) {
    id = BigInt.asUintN(64, (id ^ BigInt(char.charCodeAt(0))) * BigInt('0x100000001b3'))
  }
  return id.toString(16)
}

function read(key?: string): string[] {
  if (key) {
    try {
      const value: unknown = JSON.parse(localStorage.getItem(key) ?? '[]')
      if (Array.isArray(value)) {
        return value.filter(id => typeof id === 'string' && /^[a-f0-9]{1,16}$/.test(id))
      }
    } catch { /* Unavailable storage or invalid preferences. */ }
  }
  return []
}

export function useDomainFolds(scope?: string) {
  const key = scope ? 'jarvis:env:domains:1:' + scope : undefined
  const store = useMemo(() => lavVaerdiLager(read(key)), [key])
  const expanded = useSyncExternalStore(store.abonner, store.hent)
  function change(host: string, open: boolean) {
    const id = domainId(host)
    const previous = store.hent()
    if (previous.includes(id) === open) return
    const next = open ? [...previous, id] : previous.filter(item => item !== id)
    if (key) {
      try { localStorage.setItem(key, JSON.stringify(next)) } catch { /* Keep in memory. */ }
    }
    store.saet(next)
  }
  return { isOpen: (host: string) => expanded.includes(domainId(host)), change }
}
