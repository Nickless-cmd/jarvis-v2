import {
  useCallback, useEffect, useLayoutEffect, useRef, useState,
  type KeyboardEvent, type ReactNode, type RefObject,
} from 'react'
import { BREDDE_NOEGLE } from '../../lib/skinneBredde'
import { erDesk } from '../../lib/vaert'

export const ENV_BREDDE_NOEGLE = 'jarvis-desk:env-bredde'
export const ENV_DEFAULT_W = 412
export const ENV_MIN_W = 240
export const ENV_MAX_W = 520

export const TOOLS_DEFAULT_W = 575
export const TOOLS_MIN_W = 280
export const TOOLS_MAX_W = 960

export const MIN_CONV_W = 280
export const MIN_PANEL_H = 120

/** Under denne bredde er der ikke plads til samtale OG sidekolonne. */
export const MOBIL_BREAKPOINT = 700

export interface DockToolPanel {
  id: string
  node: ReactNode
}

function clamp(v: number, min: number, max: number): number {
  if (!Number.isFinite(v)) return min
  return Math.round(Math.min(max, Math.max(min, v)))
}

function readStoredWidth(
  key: string,
  fallback: number,
  min: number,
  max: number,
  legacyDefault?: number,
): number {
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return fallback
    const n = Number(raw)
    if (n === legacyDefault) return fallback
    return Number.isFinite(n) && n > 0 ? clamp(n, min, max) : fallback
  } catch {
    return fallback
  }
}

function saveStoredWidth(key: string, px: number): void {
  try {
    localStorage.setItem(key, String(Math.round(px)))
  } catch {
    /* localStorage utilgængelig */
  }
}

/**
 * Integreret højre panel-dock for Desk (1:1 efter de 12 referencebilleder).
 *
 * Dock'en er en ÆGTE flex-søskende til samtalekolonnen — aldrig absolut eller
 * svævende. Når paneler åbnes, lukkes, maksimeres eller trækkes i bredden,
 * omfordeles den resterende plads kontinuerligt til chatview og composer.
 *
 * Struktur (to uafhængige kolonner side om side):
 *   1. `.desk-env-col`   — Miljø-oversigten (default 412px, egen scrollbar og bredde)
 *   2. `.desk-tools-col` — Selvstændige arbejdspaneler (Terminal, Filer, Ændringer,
 *                          Browser, Baggrund m.fl.) stablet vertikalt med trækbare
 *                          horisontale splittere og uafhængige scrollområder.
 *
 * Ved maksimering (`fuldRude`) skjules søskende med CSS i stedet for afmontering,
 * så terminal-sessioner, browser-visninger og scrollposition aldrig går tabt.
 */
export function DeskDock({
  envPanel,
  toolPanels,
  fuldRude,
  containerRef,
  onCloseEnv,
  onCloseTools,
}: {
  envPanel?: ReactNode
  toolPanels: DockToolPanel[]
  fuldRude: string
  containerRef?: RefObject<HTMLElement | null>
  /** Træk kolonnen ud til kanten og slip → luk panelet (Bjørn 30/12-2026). */
  onCloseEnv?: () => void
  onCloseTools?: () => void
}) {
  const hasEnv = Boolean(envPanel)
  const hasTools = toolPanels.length > 0

  const [envW, setEnvW] = useState(() =>
    readStoredWidth(ENV_BREDDE_NOEGLE, ENV_DEFAULT_W, ENV_MIN_W, ENV_MAX_W, 320),
  )
  const [toolsW, setToolsW] = useState(() =>
    readStoredWidth(BREDDE_NOEGLE, TOOLS_DEFAULT_W, TOOLS_MIN_W, TOOLS_MAX_W, 480),
  )
  const [availW, setAvailW] = useState<number>(() =>
    typeof window !== 'undefined' ? window.innerWidth : 1440,
  )
  const [dragging, setDragging] = useState<'' | 'env' | 'tools' | `v:${number}`>('')
  const [weights, setWeights] = useState<Record<string, number>>({})

  const envColRef = useRef<HTMLDivElement>(null)
  const toolsColRef = useRef<HTMLDivElement>(null)
  const envWRef = useRef(envW)
  envWRef.current = envW
  const toolsWRef = useRef(toolsW)
  toolsWRef.current = toolsW

  // Hold styr på arbejdsområdets faktiske bredde, så minimumsbredder for
  // samtalen respekteres ved smalle vinduer uden overlap eller overflow.
  useLayoutEffect(() => {
    const el = containerRef?.current
    const update = () => {
      const w = el ? el.clientWidth : window.innerWidth
      if (w > 0) setAvailW(w)
    }
    update()
    if (!el || typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', update)
      return () => window.removeEventListener('resize', update)
    }
    const ro = new ResizeObserver(update)
    ro.observe(el)
    return () => ro.disconnect()
  }, [containerRef])

  // Mobil-PWA (Bjoern 5/12-2026): paa en telefon er der ikke plads til samtalen
  // OG en sidekolonne. Maalt paa S24 blev baade miljoe (412 px) og vaerktoej
  // (575 px) klippet til «Denn...» og «Ch... 11t», og siden scrollede vandret.
  // Paa mobil lægger panelet sig derfor OVER samtalen i fuld bredde. Gælder KUN
  // web-buildet paa smal skaerm — Desk beholder sidekolonnen uanset bredde.
  const erMobil = !erDesk() && availW > 0 && availW <= MOBIL_BREAKPOINT

  // Beregn effektive kolonnebredder med kontrolleret minimumsbredde for samtalen.
  // Træk 1px fra til venstre border-left så dock.right aldrig overskrider viewporten.
  const maxDockW = Math.max(0, availW - MIN_CONV_W - 2)
  let effEnvW = hasEnv ? envW : 0
  let effToolsW = hasTools ? toolsW : 0
  if (!fuldRude && maxDockW > 0 && effEnvW + effToolsW > maxDockW) {
    if (hasEnv && hasTools) {
      const ratio = maxDockW / (effEnvW + effToolsW)
      effEnvW = Math.floor(effEnvW * ratio)
      effToolsW = Math.max(0, maxDockW - effEnvW)
    } else if (hasEnv) {
      effEnvW = Math.min(effEnvW, maxDockW)
    } else if (hasTools) {
      effToolsW = Math.min(effToolsW, maxDockW)
    }
  }

  // Synkronisér CSS-variabel til eventuelle eksterne læsere (fx notifikationer).
  useEffect(() => {
    const total = fuldRude ? 0 : effEnvW + effToolsW
    document.documentElement.style.setProperty('--skinne-bredde', `${total}px`)
    return () => {
      document.documentElement.style.removeProperty('--skinne-bredde')
    }
  }, [effEnvW, effToolsW, fuldRude])

  // ── Horisontal kolonne-resizing (Miljø-kolonne eller Tools-kolonne) ──
  // Træk kolonnen ud til kanten (under LUK_TAERSKEL px) og slip → luk panelet.
  // Bjørn 30/12-2026: «jeg mangler de kan tækkes helt ud til siden og lukkes».
  const LUK_TAERSKEL = 120
  const startColDrag = useCallback((col: 'env' | 'tools', startX: number) => {
    const startW = col === 'env' ? effEnvW : effToolsW
    setDragging(col)
    document.body.classList.add('desk-resizing-col')

    const onMove = (e: PointerEvent) => {
      e.preventDefault()
      // Begge kolonner vokser mod venstre fra deres højre kant.
      const delta = startX - e.clientX
      if (col === 'env') {
        const next = clamp(startW + delta, ENV_MIN_W, ENV_MAX_W)
        envWRef.current = next
        setEnvW(next)
      } else {
        const maxAllowed = Math.min(TOOLS_MAX_W, Math.max(TOOLS_MIN_W, maxDockW - (hasEnv ? effEnvW : 0)))
        const next = clamp(startW + delta, TOOLS_MIN_W, Math.max(TOOLS_MIN_W, maxAllowed))
        toolsWRef.current = next
        setToolsW(next)
      }
    }
    const onEnd = () => {
      setDragging('')
      document.body.classList.remove('desk-resizing-col')
      const slutW = col === 'env' ? envWRef.current : toolsWRef.current
      if (slutW <= LUK_TAERSKEL) {
        if (col === 'env') onCloseEnv?.()
        else onCloseTools?.()
      } else if (col === 'env') {
        saveStoredWidth(ENV_BREDDE_NOEGLE, envWRef.current)
      } else {
        saveStoredWidth(BREDDE_NOEGLE, toolsWRef.current)
      }
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onEnd)
      window.removeEventListener('pointercancel', onEnd)
      window.removeEventListener('blur', onEnd)
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onEnd)
    window.addEventListener('pointercancel', onEnd)
    window.addEventListener('blur', onEnd)
  }, [effEnvW, effToolsW, hasEnv, maxDockW, onCloseEnv, onCloseTools])

  const onColKeyDown = (col: 'env' | 'tools') => (e: KeyboardEvent) => {
    const step = e.shiftKey ? 32 : 12
    const cur = col === 'env' ? envW : toolsW
    const min = col === 'env' ? ENV_MIN_W : TOOLS_MIN_W
    const max = col === 'env' ? ENV_MAX_W : TOOLS_MAX_W
    let next = cur
    if (e.key === 'ArrowLeft') next = cur + step
    else if (e.key === 'ArrowRight') next = cur - step
    else if (e.key === 'Home') next = min
    else if (e.key === 'End') next = max
    else return
    e.preventDefault()
    const clamped = clamp(next, min, max)
    if (col === 'env') { setEnvW(clamped); saveStoredWidth(ENV_BREDDE_NOEGLE, clamped) }
    else { setToolsW(clamped); saveStoredWidth(BREDDE_NOEGLE, clamped) }
  }

  // ── Vertikal højde-resizing mellem to nabo-paneler i Tools-kolonnen ──
  const startVerticalDrag = useCallback((upperId: string, lowerId: string, index: number, startY: number) => {
    const colEl = toolsColRef.current
    if (!colEl) return
    const upperEl = colEl.querySelector(`[data-dock-slot="${upperId}"]`) as HTMLElement | null
    const lowerEl = colEl.querySelector(`[data-dock-slot="${lowerId}"]`) as HTMLElement | null
    if (!upperEl || !lowerEl) return

    const upperH = upperEl.getBoundingClientRect().height
    const lowerH = lowerEl.getBoundingClientRect().height
    const combinedH = upperH + lowerH
    if (combinedH <= MIN_PANEL_H * 2) return

    const wUpper = weights[upperId] ?? 1
    const wLower = weights[lowerId] ?? 1
    const combinedWeight = wUpper + wLower

    setDragging(`v:${index}`)
    document.body.classList.add('desk-resizing-row')

    const onMove = (e: PointerEvent) => {
      e.preventDefault()
      const dy = e.clientY - startY
      const nextUpperH = clamp(upperH + dy, MIN_PANEL_H, combinedH - MIN_PANEL_H)
      const ratio = nextUpperH / combinedH
      setWeights((prev) => ({
        ...prev,
        [upperId]: combinedWeight * ratio,
        [lowerId]: combinedWeight * (1 - ratio),
      }))
    }
    const onEnd = () => {
      setDragging('')
      document.body.classList.remove('desk-resizing-row')
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onEnd)
      window.removeEventListener('pointercancel', onEnd)
      window.removeEventListener('blur', onEnd)
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onEnd)
    window.addEventListener('pointercancel', onEnd)
    window.addEventListener('blur', onEnd)
  }, [weights])

  const resetVerticalSplit = useCallback((upperId: string, lowerId: string) => {
    setWeights((prev) => ({ ...prev, [upperId]: 1, [lowerId]: 1 }))
  }, [])

  const onVerticalKeyDown = (upperId: string, lowerId: string) => (e: KeyboardEvent) => {
    if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return
    e.preventDefault()
    const step = e.shiftKey ? 0.25 : 0.1
    const wU = weights[upperId] ?? 1
    const wL = weights[lowerId] ?? 1
    const total = wU + wL
    const minW = total * 0.18
    const delta = e.key === 'ArrowDown' ? step : -step
    const nextU = Math.min(total - minW, Math.max(minW, wU + delta))
    setWeights((prev) => ({ ...prev, [upperId]: nextU, [lowerId]: total - nextU }))
  }

  if (!hasEnv && !hasTools) return null

  const envMaximized = fuldRude === 'env'
  const toolMaximized = Boolean(fuldRude && !envMaximized)
  const showEnvCol = hasEnv && !toolMaximized
  const showToolsCol = hasTools && !envMaximized

  return (
    <div className={`code-right-stack desk-dock${fuldRude ? ' er-fuld' : ''}${erMobil ? ' er-mobil' : ''}`} data-testid="desk-dock">
      {/* Kolonne 1: Miljø-oversigt (altid selvstændig kolonne til venstre for værktøjspanelet) */}
      {hasEnv && (
        <div
          ref={envColRef}
          className={`desk-env-col${!showEnvCol ? ' desk-slot-hidden' : ''}${envMaximized ? ' is-fuld' : ''}`}
          style={envMaximized || erMobil ? undefined : { width: effEnvW }}
          data-testid="desk-env-col"
        >
          {!fuldRude && !erMobil && (
            <div
              className={`desk-col-handle${dragging === 'env' ? ' er-aktiv' : ''}`}
              role="separator"
              aria-orientation="vertical"
              aria-label="Træk for at ændre miljøpanelets bredde"
              aria-valuemin={ENV_MIN_W}
              aria-valuemax={ENV_MAX_W}
              aria-valuenow={effEnvW}
              tabIndex={0}
              onPointerDown={(e) => { e.preventDefault(); startColDrag('env', e.clientX) }}
              onKeyDown={onColKeyDown('env')}
              onDoubleClick={() => { setEnvW(ENV_DEFAULT_W); saveStoredWidth(ENV_BREDDE_NOEGLE, ENV_DEFAULT_W) }}
            />
          )}
          {envPanel}
        </div>
      )}

      {/* Kolonne 2: Selvstændige arbejdspaneler (Terminal, Filer, Ændringer, Browser, Baggrund m.fl.) */}
      {hasTools && (
        <div
          ref={toolsColRef}
          className={`desk-tools-col${!showToolsCol ? ' desk-slot-hidden' : ''}${toolMaximized ? ' is-fuld' : ''}${hasEnv && showEnvCol ? ' has-env-sibling' : ''}`}
          style={toolMaximized || erMobil ? undefined : { width: effToolsW }}
          data-testid="desk-tools-col"
        >
          {!fuldRude && !erMobil && (
            <div
              className={`skinne-greb desk-col-handle${dragging === 'tools' ? ' er-aktiv' : ''}`}
              role="separator"
              aria-orientation="vertical"
              aria-label="Træk for at ændre panelbredden"
              aria-valuemin={TOOLS_MIN_W}
              aria-valuemax={TOOLS_MAX_W}
              aria-valuenow={effToolsW}
              tabIndex={0}
              onPointerDown={(e) => { e.preventDefault(); startColDrag('tools', e.clientX) }}
              onKeyDown={onColKeyDown('tools')}
              onDoubleClick={() => { setToolsW(TOOLS_DEFAULT_W); saveStoredWidth(BREDDE_NOEGLE, TOOLS_DEFAULT_W) }}
            />
          )}

          {toolPanels.map((item, idx) => {
            const isHidden = Boolean(toolMaximized && fuldRude !== item.id)
            const weight = weights[item.id] ?? 1
            const nextItem = toolPanels[idx + 1]
            const showSplitter = !fuldRude && Boolean(nextItem)

            return (
              <div
                key={item.id}
                className={`desk-tool-slot-group${isHidden ? ' desk-slot-hidden' : ''}`}
                style={isHidden ? undefined : { flexGrow: toolMaximized ? 1 : weight }}
              >
                <div
                  className="desk-tool-slot-wrap"
                  data-dock-slot={item.id}
                >
                  <div className="desk-tool-slot">
                    {item.node}
                  </div>
                </div>
                {showSplitter && nextItem && (
                  <div
                    className={`desk-vsplit${dragging === `v:${idx}` ? ' er-aktiv' : ''}`}
                    role="separator"
                    aria-orientation="horizontal"
                    aria-label={`Træk for at ændre højdefordeling mellem ${item.id} og ${nextItem.id}`}
                    tabIndex={0}
                    onPointerDown={(e) => {
                      e.preventDefault()
                      startVerticalDrag(item.id, nextItem.id, idx, e.clientY)
                    }}
                    onKeyDown={onVerticalKeyDown(item.id, nextItem.id)}
                    onDoubleClick={() => resetVerticalSplit(item.id, nextItem.id)}
                  />
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
