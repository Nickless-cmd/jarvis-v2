import { WebContentsView, type BrowserWindow, type Rectangle, type WebContents } from 'electron'
import { pickArea, type Area } from './areaPicker'

let active: { cancel: () => void } | undefined
export function cancelBrowserArea() { active?.cancel() }

/** A short-lived transparent sibling intercepts the drag, keeping even a
 * click on a form or purchase button out of the website's event stream. */
export async function selectBrowserArea(host: BrowserWindow, page: WebContents, rect: Rectangle): Promise<Area | null> {
  cancelBrowserArea()
  const overlay = new WebContentsView({
    webPreferences: { nodeIntegration: false, contextIsolation: true, sandbox: true },
  })
  const wc = overlay.webContents
  let cancel!: () => void
  const stopped = new Promise<null>(resolve => { cancel = () => resolve(null) })
  const request = { cancel }
  active = request
  const timer = setTimeout(cancel, 60000)
  try {
    page.on('did-start-navigation', cancel)
    page.once('destroyed', cancel)
    wc.once('render-process-gone', cancel)
    wc.setWindowOpenHandler(() => ({ action: 'deny' }))
    overlay.setBackgroundColor('#00000000')
    host.contentView.addChildView(overlay)
    overlay.setBounds(rect)
    const result = await Promise.race([stopped, (async () => {
      await wc.loadURL('about:blank')
      if (active !== request || wc.isDestroyed()) return null
      wc.focus()
      return wc.executeJavaScript(`(${pickArea.toString()})(document.body)`)
    })()])
    return active === request ? result : null
  } finally {
    clearTimeout(timer)
    if (active === request) active = undefined
    page.off('did-start-navigation', cancel)
    page.off('destroyed', cancel)
    if (!host.isDestroyed()) host.contentView.removeChildView(overlay)
    if (!wc.isDestroyed()) wc.close()
  }
}
