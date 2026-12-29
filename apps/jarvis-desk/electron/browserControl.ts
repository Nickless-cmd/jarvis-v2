import { labels, type Activity } from './browserActivity'
import { randomUUID } from 'node:crypto'

export type ControlState = { mode: 'agent' | 'user' | 'stopped'; version: string; canStop?: boolean }
export type ControlAction = 'take' | 'release' | 'stop'
export type LoadRequest = { id: number; url: string; henter: boolean }

export function browserAccess(tool: string) {
  return tool.startsWith('jarvis_browser_') ||
    /^operator_(browser_|screenshot|mouse_|keyboard_|clipboard_|focus_window|list_windows|find_image|ocr_|open_url|launch_app)/.test(tool)
}

const paused = () => new Error('browser_paused')

/** Lives with the main process, independently of the panel and bridge sockets. */
export class BrowserControl {
  private state: ControlState = { mode: 'agent', version: randomUUID() }
  private pending = new Set<Promise<unknown>>()
  private draining?: Promise<void>

  private report?: (event: Activity) => void
  private active = new Map<Promise<unknown>, Activity>()

  bindActivity(report: (event: Activity) => void) {
    this.report = report
  }

  private notify(event: Activity) {
    if (this.draining || this.state.version !== event.version) return
    try { this.report?.(event) } catch { /* closing the panel cannot fail a tool */ }
  }

  private setInput?: (user: boolean) => void

  bindInput(setInput: (user: boolean) => void) {
    setInput(this.state.mode === 'user')
    this.setInput = setInput
  }

  requireUser(version: string) {
    if (this.draining || this.state.mode !== 'user' || version !== this.state.version) throw paused()
  }

  blocks(tool: string) {
    return browserAccess(tool) && (this.state.mode !== 'agent' || !!this.draining)
  }

  async change(action?: ControlAction, version?: string): Promise<ControlState> {
    if (this.draining) await this.draining
    if (action === undefined) return { ...this.state, canStop: true }
    if (!version || version !== this.state.version) throw paused()
    if ((action === 'take' && this.state.mode !== 'user') || (action === 'stop' && this.state.mode === 'agent')) {
      // Reject admission before yielding. Wait for the handler itself, even
      // when the outer bridge stopped waiting due to its response deadline.
      this.draining = Promise.allSettled([...this.pending]).then(() => {
        this.setInput?.(action === 'take')
        this.state = { mode: action === 'stop' ? 'stopped' : 'user', version: randomUUID() }
      }).finally(() => { this.draining = undefined })
      await this.draining
    } else if (action === 'release' && this.state.mode === 'user') {
      this.setInput?.(false)
      this.state = { mode: 'agent', version: randomUUID() }
    } else throw paused()
    return { ...this.state, canStop: true }
  }

  async run(tool: string, handler: () => unknown) {
    if (!browserAccess(tool)) return handler()
    if (this.blocks(tool)) throw paused()
    const ticket = this.state.version
    const name = tool.replace(/^jarvis_browser_/, '')
    const kind = name === 'open' ? 'navigate' : name
    const event: Activity | undefined = tool.startsWith('jarvis_browser_') && Object.hasOwn(labels, kind)
      ? { kind: kind as Activity['kind'], version: ticket, phase: 'busy' } : undefined
    let phase: Activity['phase'] = 'error'
    const job = Promise.resolve().then(() => {
      if (this.blocks(tool) || this.state.version !== ticket) throw paused()
      if (event) {
        this.active.set(job, event)
        this.notify(event)
      }
      return handler()
    })
    this.pending.add(job)
    try {
      const result = await job
      if (this.blocks(tool) || ticket !== this.state.version) throw paused()
      phase = 'done'
      return result
    } catch (error) {
      if (this.blocks(tool) || ticket !== this.state.version) throw paused()
      throw error
    } finally {
      this.pending.delete(job)
      if (event && this.active.delete(job)) {
        this.notify([...this.active.values()].at(-1) ?? { ...event, phase })
      }
    }
  }
}

export const browserControl = new BrowserControl()
