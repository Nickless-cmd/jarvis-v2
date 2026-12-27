import { useCallback, useRef, useState, type SetStateAction } from 'react'
import { usePersistedState } from './usePersistedState'

export function useDockColumn(name: 'tools' | 'env') {
  const [folded, setFolded] = usePersistedState('jarvis-desk:folded:' + name, false)
  // En gemt, lukket kolonne skal ikke starte en skjult terminal ved opstart.
  const [started, setStarted] = useState(!folded)
  const hide = useCallback(() => setFolded(true), [setFolded])
  const show = useCallback(() => { setStarted(true); setFolded(false) }, [setFolded])
  return { folded, hide, show, started }
}
export type DockColumn = ReturnType<typeof useDockColumn>

// Bevar stakken, også når alle ikonerne vises som lukkede. Første tryk på
// et ikon skal åbne kolonnen igen, også fra en tidligere registreret genvej.
export function useDockPanel(name: string, { folded, show, started }: DockColumn) {
  const [mounted, setMounted] = usePersistedState('jarvis-desk:panel:' + name, false)
  const hidden = useRef(folded)
  hidden.current = folded
  const setOpen = useCallback((action: SetStateAction<boolean>) => {
    if (!hidden.current) {
      setMounted(action)
      return
    }
    const next = typeof action === 'function' ? action(false) : action
    if (next) show()
    setMounted(next)
  }, [setMounted, show])
  return [mounted && !folded, setOpen, mounted && started] as const
}
