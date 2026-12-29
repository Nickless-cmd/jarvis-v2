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
    layer.setAttribute('role', 'application')
    layer.setAttribute('aria-label', 'Markér et område. Flyt med piletaster, tilpas med Skift og piletaster. Alt giver præcision. Enter viser markeringen. Escape annullerer.')
    const tip = document.createElement('span')
    const hint = document.createElement('span')
    hint.textContent = 'Træk et felt eller tryk på et punkt'
    const help = document.createElement('span')
    help.style.cssText = 'display:block;font-size:12px;color:#c5ded9'
    help.textContent = 'Du kan også bruge piletasterne'
    const status = document.createElement('span')
    status.setAttribute('role', 'status')
    status.style.display = 'block'
    tip.append(hint, help, status)
    tip.style.cssText = 'position:absolute;top:10px;left:50%;transform:translateX(-50%);box-sizing:border-box;width:max-content;max-width:calc(100% - 16px);text-align:center;pointer-events:none;border-radius:20px;background:#152421ef;color:white;padding:7px 12px;font:13px system-ui'
    const box = document.createElement('div')
    box.style.cssText = 'position:absolute;display:none;pointer-events:none;box-sizing:border-box;border:2px solid #68e4c4;border-radius:5px;background:#54eac533;box-shadow:0 0 0 9999px #0e161d4d,0 0 0 1px #132a29'
    layer.append(box, tip)
    host.append(layer)
    layer.focus({ preventScroll: true })
    let start: { x: number; y: number; id: number; bounds: DOMRect; stale: boolean } | null = null
    let selection: Area | null = null
    // Keep the shield until every contact in a pinch has ended. Either
    // finger can lift first and the primary pointer can disappear early.
    const interrupted = new Set<number>()
    function endContact(e: PointerEvent) {
      if (!interrupted.delete(e.pointerId)) return false
      if (!interrupted.size) {
        hint.textContent = 'Træk et felt eller tryk på et punkt'
        help.textContent = 'Du kan også bruge piletasterne'
      }
      return true
    }
    function cancel() { finish(null) }
    function paint(area: Area) {
      const { x, y, w, h } = area
      Object.assign(box.style, { display: 'block', left: x+'px', top: y+'px', width: w+'px', height: h+'px' })
    }
    function finish(value: Area | null) {
      start = null
      signal?.removeEventListener('abort', cancel)
      window.removeEventListener('keydown', key, true)
      window.removeEventListener('resize', cancel)
      layer.remove()
      resolve(value)
    }
    function key(e: KeyboardEvent) {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); cancel(); return }
      if (document.activeElement !== layer || e.isComposing || e.ctrlKey || e.metaKey) return
      if (e.key === 'Tab') { cancel(); return }
      if (start || interrupted.size) return
      if (e.key === 'Enter') {
        e.preventDefault()
        e.stopPropagation()
        if (selection && !e.repeat) {
          const r = layer.getBoundingClientRect()
          finish(Math.round(r.width) === selection.width && Math.round(r.height) === selection.height ? selection : null)
        }
        return
      }
      const dx = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0
      const dy = e.key === 'ArrowUp' ? -1 : e.key === 'ArrowDown' ? 1 : 0
      if (!dx && !dy) return
      e.preventDefault()
      e.stopPropagation()
      const r = layer.getBoundingClientRect()
      const width = Math.round(r.width), height = Math.round(r.height)
      if (!width || !height) { cancel(); return }
      if (!selection || width !== selection.width || height !== selection.height) {
        const w = Math.min(24, width), h = Math.min(24, height)
        selection = { x: Math.floor((width - w) / 2), y: Math.floor((height - h) / 2), w, h, width, height }
      }
      const a = selection
      const step = e.altKey ? 1 : 8
      if (e.shiftKey) {
        a.w = Math.max(1, Math.min(width - a.x, a.w + dx * step))
        a.h = Math.max(1, Math.min(height - a.y, a.h + dy * step))
      } else {
        a.x = Math.max(0, Math.min(width - a.w, a.x + dx * step))
        a.y = Math.max(0, Math.min(height - a.h, a.y + dy * step))
      }
      paint(a)
      // Keep instructions clear of the selected point near the upper edge.
      const nearTop = a.y + a.h / 2 < height / 2
      tip.style.top = nearTop ? 'auto' : '10px'
      tip.style.bottom = nearTop ? '10px' : 'auto'
      hint.textContent = 'Pile flytter · Skift ændrer størrelse'
      help.textContent = 'Alt for 1 px · Enter viser · Esc afbryder'
      status.textContent = `x ${a.x}, y ${a.y} · ${a.w} × ${a.h} px`
    }
    function draw(e: PointerEvent): Area | null {
      if (!start || e.pointerId !== start.id) return null
      const r = layer.getBoundingClientRect()
      // The panel can move without a window resize. Keep the pointer captured
      // until release, but never mix coordinates from two different layouts.
      const b = start.bounds
      if (start.stale || r.width !== b.width || r.height !== b.height || r.left !== b.left || r.top !== b.top) {
        start.stale = true
        box.style.display = 'none'
        hint.textContent = 'Panelet flyttede sig. Slip og markér igen.'
        help.textContent = status.textContent = ''
        return null
      }
      const width = Math.round(r.width), height = Math.round(r.height)
      if (!width || !height) return null
      const x = Math.max(0, Math.min(width, Math.round(e.clientX - r.left)))
      const y = Math.max(0, Math.min(height, Math.round(e.clientY - r.top)))
      const small = Math.abs(x - start.x) < 6 && Math.abs(y - start.y) < 6
      const left = small ? Math.max(0, x - 12) : Math.min(start.x, x, width - 1)
      const top = small ? Math.max(0, y - 12) : Math.min(start.y, y, height - 1)
      const w = small ? Math.min(width, x + 12) - left : Math.max(1, Math.abs(x - start.x))
      const h = small ? Math.min(height, y + 12) - top : Math.max(1, Math.abs(y - start.y))
      const area = { x: left, y: top, w, h, width, height }
      paint(area)
      const nearTop = y < height / 2
      tip.style.top = nearTop ? 'auto' : '10px'
      tip.style.bottom = nearTop ? '10px' : 'auto'
      status.textContent = `${w} × ${h} px`
      return area
    }
    layer.onpointerdown = e => {
      if (e.button !== 0 || e.pointerId === start?.id) return
      e.preventDefault()
      try { layer.setPointerCapture(e.pointerId) } catch { cancel(); return }
      selection = null
      if (start || interrupted.size || !e.isPrimary) {
        if (start) interrupted.add(start.id)
        interrupted.add(e.pointerId)
        start = null
        box.style.display = 'none'
        hint.textContent = 'Slip og markér med én finger'
        help.textContent = status.textContent = ''
        return
      }
      const r = layer.getBoundingClientRect()
      start = { x: Math.round(e.clientX-r.left), y: Math.round(e.clientY-r.top), id: e.pointerId, bounds: r, stale: false }
      hint.textContent = help.textContent = ''
      draw(e)
    }
    layer.onpointermove = draw
    layer.onpointerup = e => {
      if (endContact(e)) { e.preventDefault(); return }
      if (start?.id === e.pointerId) { e.preventDefault(); finish(draw(e)) }
    }
    layer.onlostpointercapture = layer.onpointercancel = e => {
      if (endContact(e)) return
      if (start?.id === e.pointerId) cancel()
    }
    layer.oncontextmenu = e => e.preventDefault()
    layer.onwheel = e => e.preventDefault()
    window.addEventListener('keydown', key, true)
    window.addEventListener('resize', cancel)
    signal?.addEventListener('abort', cancel, { once: true })
    if (signal?.aborted) cancel()
  })
}
