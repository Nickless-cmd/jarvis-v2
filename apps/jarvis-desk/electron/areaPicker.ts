/// <reference lib="dom" />

export type Area = { x: number; y: number; w: number; h: number; width: number; height: number }

/**
 * Self-contained. Runs over the PWA canvas or in a separate blank Electron
 * surface. Never injected into the visited document. No capture, page content,
 * clipboard or page listeners. Only the six geometry numbers can leave here.
 */
export function pickArea(host: HTMLElement, signal?: AbortSignal): Promise<Area | null> {
  return new Promise(resolve => {
    const layer = document.createElement('div')
    layer.style.cssText = 'position:absolute;inset:0;z-index:5;overflow:hidden;touch-action:none;user-select:none;cursor:crosshair;outline:none'
    layer.tabIndex = 0
    layer.setAttribute('aria-label', 'Træk for at markere eller tryk for at pege. Escape annullerer.')
    const tip = document.createElement('span')
    tip.textContent = 'Træk et felt eller tryk på et punkt'
    tip.style.cssText = 'position:absolute;top:10px;left:50%;transform:translateX(-50%);white-space:nowrap;pointer-events:none;border-radius:20px;background:#152421ef;color:white;padding:7px 12px;font:13px system-ui'
    const box = document.createElement('div')
    box.style.cssText = 'position:absolute;display:none;pointer-events:none;box-sizing:border-box;border:2px solid #68e4c4;border-radius:5px;background:#54eac533;box-shadow:0 0 0 9999px #0e161d4d,0 0 0 1px #132a29'
    layer.append(box, tip)
    host.append(layer)
    layer.focus({ preventScroll: true })
    let start: { x: number; y: number; id: number } | null = null
    function cancel() { finish(null) }
    function finish(value: Area | null) {
      signal?.removeEventListener('abort', cancel)
      window.removeEventListener('keydown', key, true)
      window.removeEventListener('resize', cancel)
      layer.remove()
      resolve(value)
    }
    function key(e: KeyboardEvent) {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); cancel() }
    }
    function draw(e: PointerEvent): Area | null {
      if (!start || e.pointerId !== start.id) return null
      const r = layer.getBoundingClientRect()
      const width = Math.round(r.width), height = Math.round(r.height)
      if (!width || !height) return null
      const x = Math.max(0, Math.min(width, Math.round(e.clientX - r.left)))
      const y = Math.max(0, Math.min(height, Math.round(e.clientY - r.top)))
      const small = Math.abs(x - start.x) < 6 && Math.abs(y - start.y) < 6
      const left = small ? Math.max(0, x - 12) : Math.min(start.x, x, width - 1)
      const top = small ? Math.max(0, y - 12) : Math.min(start.y, y, height - 1)
      const w = small ? Math.min(width, x + 12) - left : Math.max(1, Math.abs(x - start.x))
      const h = small ? Math.min(height, y + 12) - top : Math.max(1, Math.abs(y - start.y))
      Object.assign(box.style, { display: 'block', left: left+'px', top: top+'px', width: w+'px', height: h+'px' })
      return { x: left, y: top, w, h, width, height }
    }
    layer.onpointerdown = e => {
      if (!e.isPrimary || e.button !== 0 || start) return
      e.preventDefault()
      const r = layer.getBoundingClientRect()
      start = { x: Math.round(e.clientX-r.left), y: Math.round(e.clientY-r.top), id: e.pointerId }
      tip.remove()
      layer.setPointerCapture(e.pointerId)
      draw(e)
    }
    layer.onpointermove = draw
    layer.onpointerup = e => {
      if (start?.id === e.pointerId) { e.preventDefault(); finish(draw(e)) }
    }
    layer.onpointercancel = cancel
    layer.oncontextmenu = e => e.preventDefault()
    layer.onwheel = e => e.preventDefault()
    window.addEventListener('keydown', key, true)
    window.addEventListener('resize', cancel)
    signal?.addEventListener('abort', cancel, { once: true })
    if (signal?.aborted) cancel()
  })
}
