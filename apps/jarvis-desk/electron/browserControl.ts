import { randomUUID } from 'node:crypto'

export type ControlState = { mode: 'agent' | 'user'; version: string }
export type ControlAction = 'take' | 'release'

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
    if (action === undefined) return { ...this.state }
    if (!version || version !== this.state.version) throw paused()
    if (action === 'take' && this.state.mode === 'agent') {
      // Reject admission before yielding. Wait for the handler itself, even
      // when the outer bridge stopped waiting due to its response deadline.
      this.draining = Promise.allSettled([...this.pending]).then(() => {
        this.setInput?.(true)
        this.state = { mode: 'user', version: randomUUID() }
      }).finally(() => { this.draining = undefined })
      await this.draining
    } else if (action === 'release' && this.state.mode === 'user') {
      this.setInput?.(false)
      this.state = { mode: 'agent', version: randomUUID() }
    } else throw paused()
    return { ...this.state }
  }

  async run(tool: string, handler: () => unknown) {
    if (!browserAccess(tool)) return handler()
    if (this.blocks(tool)) throw paused()
    const ticket = this.state.version
    const job = Promise.resolve().then(() => {
      if (this.blocks(tool) || this.state.version !== ticket) throw paused()
      return handler()
    })
    this.pending.add(job)
    try {
      const result = await job
      if (this.blocks(tool) || ticket !== this.state.version) throw paused()
      return result
    } catch (error) {
      if (this.blocks(tool) || ticket !== this.state.version) throw paused()
      throw error
    } finally {
      this.pending.delete(job)
    }
  }
}

export const browserControl = new BrowserControl()
