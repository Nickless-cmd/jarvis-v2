import { useLayoutEffect, useState } from 'react'
import type { Surface } from '../components/shell/Sidebar'
import type { ApiConfig } from '../lib/api'
import type { SessionHit } from '../lib/sessionSearchApi'
import type { ArtifactLocation } from '../lib/artefakter'
import type { CodeFile } from '../contexts/ArtifactNavigation'

export interface RoutineLocation {
  id: string
  tab: 'overview' | 'runs' | 'access'
  runId?: string
}

function sameRoutine(a?: RoutineLocation, b?: RoutineLocation) {
  return a?.id === b?.id && a?.tab === b?.tab && a?.runId === b?.runId
}

export interface Destination {
  routine?: RoutineLocation
  surface: Surface
  session: string | null
  message?: string
  file?: CodeFile
  artifact?: ArtifactLocation
}

type History = { scope: ApiConfig | undefined; owner: string; entries: Destination[]; at: number }
const tracked = new Set<Surface>(['chat', 'code', 'gallery', 'artifacts', 'routines', 'cowork'])

function append(history: History, next: Destination): History {
  const here = history.entries[history.at]
  if (here?.surface === next.surface && here.session === next.session &&
      sameRoutine(here.routine, next.routine) && here.message === next.message && here.artifact?.path === next.artifact?.path &&
      here.artifact?.root === next.artifact?.root && here.artifact?.kind === next.artifact?.kind &&
      here.file?.path === next.file?.path && here.file?.kind === next.file?.kind &&
      here.file?.root === next.file?.root && here.file?.origin === next.file?.origin) {
    // A repeat click should focus the destination again, without adding a step.
    const entries = history.entries.slice()
    entries[history.at] = next
    return { ...history, entries }
  }
  const entries = history.entries.slice(0, history.at + 1)
  // Remember the filter at the moment the user leaves the list, without
  // creating history steps while they type. Never rewrite a previous file.
  const target = next.artifact
  if (here?.surface === 'artifacts' && here.session === next.session && !here.artifact?.path &&
      target?.path && target.filter !== undefined &&
      (!here.artifact || (here.artifact.root === target.root && here.artifact.kind === target.kind))) {
    entries[history.at] = { ...here, artifact: { root: target.root, kind: target.kind, filter: target.filter } }
  }
  entries.push(next)
  if (entries.length > 60) entries.shift()
  return { ...history, entries, at: entries.length - 1 }
}

// Keep IDs in memory for this login. The regular providers still own selection,
// permission checks and fetching, including when traversing the stack.
export function useDeskHistory(scope: ApiConfig | undefined, owner: string, surface: Surface,
  session: string | null, select: (id: string) => void, navigate: (surface: Surface, routine?: RoutineLocation) => void,
  newChat?: () => void, selection?: RoutineLocation) {
  const routine = surface === 'routines' ? selection : undefined
  const [history, setHistory] = useState<History>({ scope, owner, entries: [], at: -1 })
  const current = history.scope === scope && history.owner === owner
  const here = current ? history.entries[history.at] : undefined
  const matches = here?.surface === surface && here.session === session && sameRoutine(here.routine, routine)

  useLayoutEffect(() => {
    if (matches) return
    const base = current ? history : { scope, owner, entries: [], at: -1 }
    if (!tracked.has(surface) || (!session && (surface === 'chat' || surface === 'code'))) {
      if (!current) setHistory(base)
      return
    }
    setHistory(append(base, { surface, session, routine }))
  }, [scope, owner, session, surface, current, matches, history, routine])

  const visit = (target: Destination, at?: number) => {
    if (!current) return
    setHistory(at === undefined ? append(history, target) : { ...history, at })
    if (target.session && target.session !== session) select(target.session)
    if (!target.session && session) newChat?.()
    navigate(target.surface, target.routine)
  }
  const step = (index: number) => {
    const entry = history.entries[index]
    return current && entry ? () => visit(entry, index) : undefined
  }
  return {
    entry: matches ? here : undefined,
    back: step(matches ? history.at - 1 : history.at),
    forward: matches ? step(history.at + 1) : undefined,
    openHit: (hit: SessionHit) => visit({
      session: hit.session_id, surface: hit.kind === 'code' ? 'code' : 'chat',
      message: hit.message_id || undefined,
    }),
    openArtifact: (artifact: Destination['artifact']) => visit({ surface: 'artifacts', session, artifact }),
    openCodeFile: (file: CodeFile, codeSession: string | null) =>
      visit({ surface: 'code', session: codeSession, file }),
  }
}
