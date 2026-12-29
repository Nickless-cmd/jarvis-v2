import { cancelBrowserArea } from './browserArea'
import { ipcMain, type BrowserWindow, type IpcMainInvokeEvent } from 'electron'
import { browserControl, type ControlAction, type LoadRequest } from './browserControl'
import * as jb from './jarvisBrowser'

/** Only the shell's top frame may operate the native panel. Never a viewed site. */
export function registerBrowserIpc(host: () => BrowserWindow | null) {
  function shell(event: IpcMainInvokeEvent) {
    const window = host()
    if (!window || window.isDestroyed() || event.sender !== window.webContents ||
        event.senderFrame !== window.webContents.mainFrame) throw new Error('wrong_window')
  }

  browserControl.bindActivity(event => {
    const window = host()
    if (window && !window.isDestroyed()) window.webContents.send('browser:activity', event)
  })
  browserControl.bindInput(jb.saetBrugerInput)
  ipcMain.handle('browser:control', async (event, action?: ControlAction, version?: string) => {
    shell(event)
    const state = await browserControl.change(action, version)
    if (action === 'stop') jb.clearPoint()
    if (action) event.sender.send('browser:changed', state)
    return state
  })
  ipcMain.handle('browser:rect', (event, r) => { shell(event); jb.saetRect(r); return true })
  ipcMain.handle('browser:synlig', (event, v: boolean) => { shell(event); jb.saetSynlig(v); return true })
  ipcMain.handle('browser:faner', event => { shell(event); return jb.fanebladeliste() })

  function input<T>(name: string, handler: (arg: T) => unknown) {
    ipcMain.handle('browser:' + name, (event, version: string, arg: T) => {
      shell(event)
      browserControl.requireUser(version)
      return handler(arg) ?? true
    })
  }
  ipcMain.handle('browser:area', async (event, version: string, id: number) => {
    shell(event)
    browserControl.requireUser(version)
    const area = await jb.markerOmraade(id)
    shell(event)
    browserControl.requireUser(version)
    return area
  })
  ipcMain.handle('browser:area-cancel', event => { shell(event); cancelBrowserArea() })
  input('vaelg', id => jb.vaelg(Number(id)))
  input('luk', id => jb.luk(Number(id)))
  input('aabn', url => jb.aabnFane(String(url)))
  input('naviger', url => jb.naviger(String(url)))
  input('tilbage', () => jb.tilbage())
  input('frem', () => jb.frem())
  input<LoadRequest>('genindlaes', request => jb.genindlaes(request))
}
