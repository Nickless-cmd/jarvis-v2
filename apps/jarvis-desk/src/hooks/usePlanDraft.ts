import { roundNote } from '../lib/evidenceIdentity'
import { useMemo, useState } from 'react'

export interface LineReference {
  path: string
  line: number
  run: string
  call: string
  round?: string
  message?: string
  revision?: string
}

export function lineLabel(item: LineReference) {
  return item.path + ':' + item.line + ' · tur ' + item.run + ' · kald ' + item.call + roundNote(item.round) +
    (item.message ? ' · besked ' + item.message : '') +
    (item.revision ? ' · revision ' + item.revision : '')
}

/** Explicit, removable references only. Never transfer file contents,
 * credentials or a command to the draft, and never send automatically. */
export function usePlanDraft(scope: string | undefined, sid: string | null, project: string) {
  const [values, set] = useState<Record<string, LineReference[]>>({})
  const key = scope && sid ? JSON.stringify([scope, sid, project]) : ''
  return useMemo(() => ({
    key,
    items: values[key] ?? [],
    add(item: LineReference) {
      if (!key) return
      set(prev => {
        const items = prev[key] ?? []
        if (items.some(r => lineLabel(r) === lineLabel(item))) return prev
        return { ...prev, [key]: [...items, item] }
      })
    },
    remove(item: LineReference) {
      set(prev => ({ ...prev, [key]: prev[key]?.filter(r => r !== item) ?? [] }))
    },
    clear() {
      if (key) set(prev => {
        if (!prev[key]) return prev
        const next = { ...prev }
        delete next[key]
        return next
      })
    },
  }), [key, values])
}

export type PlanDraft = ReturnType<typeof usePlanDraft>
