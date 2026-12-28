import { useMemo, useSyncExternalStore } from 'react'
import { lavVaerdiLager } from '../../lib/vaerdiLager'

const defaults = {
  workspace: true, plan: true, context: false, files: false, sources: false, agents: false, tasks: true,
  outputs: true, omitted: false, jobs: true, routines: false,
  allChangedFiles: false, allBackground: false,
}

type Fold = keyof typeof defaults

function readFolds(storageKey: string | undefined) {
  const folds = { ...defaults }
  if (!storageKey) return folds
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) ?? '{}')
    for (const key of Object.keys(defaults) as Fold[]) {
      if (typeof saved?.[key] === 'boolean') folds[key] = saved[key]
    }
  } catch { /* Missing or corrupt preferences use the defaults. */ }
  return folds
}

// React reads the next keyed session's preferences BEFORE the old session's
// unmount cleanup. Commit these few booleans at the click, without waiting
// for the debounce used by larger drafts or writing on background refresh.
export function useEnvironmentFolds(scope?: string) {
  const storageKey = scope ? 'jarvis:env:folds:1:' + scope : undefined
  const store = useMemo(() => lavVaerdiLager(readFolds(storageKey)), [storageKey])
  const folds = useSyncExternalStore(store.abonner, store.hent)
  function toggle(key: Fold) {
    const previous = store.hent()
    const next = { ...previous, [key]: !previous[key] }
    if (storageKey) {
      try { localStorage.setItem(storageKey, JSON.stringify(next)) } catch { /* Keep in memory. */ }
    }
    store.saet(next)
  }
  return { read: (key: Fold) => folds[key], toggle }
}

export function environmentScope(host: string, user: string | undefined, mode: 'chat' | 'code') {
  if (!user || !host) return undefined
  try {
    const url = new URL(host, location.origin)
    return JSON.stringify([url.origin, url.pathname, user, mode])
  } catch { return undefined }
}
