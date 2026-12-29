import { WebContentsView, type BrowserWindow, type Rectangle, type WebContents } from 'electron'
import { pickArea, type Area } from './areaPicker'

let active: { cancel: () => void; layout: (rect: Rectangle) => void } | undefined
export function cancelBrowserArea() { active?.cancel() }
export function layoutBrowserArea(rect: Rectangle) { active?.layout(rect) }

// Serialized into the blank sibling only. The site never receives the overlay,
// coordinates, review clicks or scrolls.
function outline(area: Area) {
  const box = document.createElement('div')
  box.dataset.jarvisPreview = ''
  box.style.cssText = 'position:fixed;box-sizing:border-box;pointer-events:none;border:2px solid #68e4c4;border-radius:5px;background:#54eac533;box-shadow:0 0 0 9999px #0e161d4d,0 0 0 1px #132a29'
  Object.assign(box.style, { left: area.x+'px', top: area.y+'px', width: area.w+'px', height: area.h+'px' })
  document.body.append(box)
  window.oncontextmenu = e => e.preventDefault()
}

/** Keep the transparent sibling in place through the explicit preview decision. */
export async function selectBrowserArea(host: BrowserWindow, page: WebContents, rect: Rectangle): Promise<Area | null> {
  cancelBrowserArea()
  const overlay = new WebContentsView({
    webPreferences: { nodeIntegration: false, contextIsolation: true, sandbox: true },
  })
  const wc = overlay.webContents
  let stop!: () => void
  const stopped = new Promise<null>(resolve => { stop = () => resolve(null) })
  let preview = false
  let disposed = false
  const timer = setTimeout(cancel, 60000)
  function focusToolbar() {
    if (preview && !host.isDestroyed() && !host.webContents.isDestroyed()) host.webContents.focus()
  }
  function hideOutline() {
    if (!wc.isDestroyed()) void wc.executeJavaScript("document.querySelector('[data-jarvis-preview]')?.remove()").catch(() => undefined)
  }
  function navigate() {
    if (preview) hideOutline()
    else cancel()
  }
  function cancel() {
    if (disposed) return
    disposed = true
    stop()
    clearTimeout(timer)
    if (active === request) active = undefined
    page.off('did-start-navigation', navigate)
    page.off('destroyed', cancel)
    host.webContents.off('did-start-navigation', cancel)
    host.webContents.off('render-process-gone', cancel)
    if (!host.isDestroyed()) host.contentView.removeChildView(overlay)
    if (!wc.isDestroyed()) wc.close()
  }
  function layout(next: Rectangle) {
    if (rect.width === next.width && rect.height === next.height && rect.x === next.x && rect.y === next.y) return
    if (!preview) { cancel(); return }
    // A reflow invalidates the outline. Keep the guard over the new viewport.
    hideOutline()
    rect = next
    overlay.setBounds(next)
  }
  const request = { cancel, layout }
  active = request
  try {
    page.on('did-start-navigation', navigate)
    page.once('destroyed', cancel)
    host.webContents.once('did-start-navigation', cancel)
    host.webContents.once('render-process-gone', cancel)
    wc.once('render-process-gone', cancel)
    wc.on('focus', focusToolbar)
    wc.setWindowOpenHandler(() => ({ action: 'deny' }))
    overlay.setBackgroundColor('#00000000')
    host.contentView.addChildView(overlay)
    overlay.setBounds(rect)
    const result: Area | null = await Promise.race([stopped, (async () => {
      await wc.loadURL('about:blank')
      if (active !== request || wc.isDestroyed()) return null
      wc.focus()
      return wc.executeJavaScript(`(${pickArea.toString()})(document.body)`)
    })()])
    if (!result || active !== request || wc.isDestroyed()) return null
    await wc.executeJavaScript(`void (${outline.toString()})(${JSON.stringify(result)})`)
    if (active !== request) return null
    preview = true
    clearTimeout(timer)
    focusToolbar()
    return result
  } finally {
    if (!preview) cancel()
  }
}
