import { createContext, useContext, useLayoutEffect, useState, useSyncExternalStore, type ReactNode } from 'react'
import { lavVaerdiLager } from '../lib/vaerdiLager'
import { useSenesteFn } from '../lib/stabileHandlinger'
import type { RecordedSource } from '../lib/recordedSources'
import type { SourceEvidence } from '../lib/environmentEvidence'

export type SourceRequest = { key: string; kind: 'web' | 'record'; session: string }
type Library = {
  records: RecordedSource[]
  sources: SourceEvidence[]
  reveal: (key: string, kind: SourceRequest['kind']) => boolean
}

export function linkKey(source: SourceEvidence) {
  return JSON.stringify([source.message, source.run, source.url])
}

// Use the mounted view's already filtered evidence. The library never
// reads raw session history or requests a second copy from the server.
const createStore = () => lavVaerdiLager<Library | null>(null)
const Context = createContext<ReturnType<typeof createStore> | null>(null)
const empty = createStore()

export function SourceLibraryProvider({ children }: { children: ReactNode }) {
  const [store] = useState(createStore)
  return <Context.Provider value={store}>{children}</Context.Provider>
}

export function useLibraryIndex() {
  const store = useContext(Context) ?? empty
  return useSyncExternalStore(store.abonner, store.hent, store.hent)
}

export function useSourceDestination(session: string | null | undefined,
  { records, sources }: Pick<Library, 'records' | 'sources'>, show: () => void) {
  const store = useContext(Context)
  const [request, setRequest] = useState<SourceRequest>()
  const reveal = useSenesteFn((key: string, kind: SourceRequest['kind']) => {
    if (!session) return false
    const exists = kind === 'web' ? sources.some(s => s.message && linkKey(s) === key)
      : records.some(r => r.key === key)
    if (!exists) return false
    show()
    setRequest({ session, key, kind })
    return true
  })
  useLayoutEffect(() => {
    if (!store || !session) return
    const value = { records, sources, reveal }
    store.saet(value)
    return () => { if (store.hent() === value) store.saet(null) }
  }, [store, session, records, sources, reveal])
  return request?.session === session ? request : undefined
}
