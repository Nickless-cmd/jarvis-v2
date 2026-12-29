import { describe, expect, it, vi } from 'vitest'
import { BrowserControl } from './browserControl'

describe('Desk browser handoff', () => {
  it('drains a running handler, blocks queued input and discards late results', async () => {
    const gate = new BrowserControl()
    const { version } = await gate.change()
    let finish!: (value: string) => void
    const read = gate.run('jarvis_browser_read', () => new Promise<string>(resolve => { finish = resolve }))
    await Promise.resolve()
    const input = vi.fn()
    const queued = gate.run('jarvis_browser_type', input)
    const take = gate.change('take', version)
    const reopened = gate.change()
    const ready = vi.fn()
    void take.then(ready)
    await expect(queued).rejects.toThrow('browser_paused')
    expect(input).not.toHaveBeenCalled()
    expect(ready).not.toHaveBeenCalled()
    finish('late')
    await expect(read).rejects.toThrow('browser_paused')
    const state = await take
    expect(await reopened).toEqual(state)
    expect(state.mode).toBe('user')
    await expect(gate.change('release', version)).rejects.toThrow()
    expect((await gate.change('release', state.version)).mode).toBe('agent')
    expect(await gate.run('jarvis_browser_read', () => 1)).toBe(1)
  })

  it('prevents observation and direct inputs while keeping unrelated tools available', async () => {
    const gate = new BrowserControl()
    const { version } = await gate.change()
    await gate.change('take', version)
    const handler = vi.fn()
    for (const tool of ['jarvis_browser_tabs', 'jarvis_browser_screenshot', 'operator_mouse_click',
      'operator_keyboard_type', 'operator_clipboard_read', 'operator_screenshot_window', 'operator_browser_evaluate']) {
      expect(gate.blocks(tool)).toBe(true)
      await expect(gate.run(tool, handler)).rejects.toThrow('browser_paused')
    }
    expect(handler).not.toHaveBeenCalled()
    expect(await gate.run('operator_glob', () => 42)).toBe(42)
  })
})

it('accepts renderer commands only with the current human control version', async () => {
  const gate = new BrowserControl()
  const transitions: boolean[] = []
  gate.bindInput(value => transitions.push(value))
  const agent = await gate.change()
  expect(() => gate.requireUser(agent.version)).toThrow('browser_paused')
  const human = await gate.change('take', agent.version)
  gate.requireUser(human.version)
  expect(() => gate.requireUser(agent.version)).toThrow('browser_paused')
  const back = await gate.change('release', human.version)
  expect(() => gate.requireUser(human.version)).toThrow('browser_paused')
  const next = await gate.change('take', back.version)
  expect(() => gate.requireUser(human.version)).toThrow('browser_paused')
  gate.requireUser(next.version)
  expect(transitions).toEqual([false, true, false, true])
})

it('keeps automation paused if the native input layer cannot be restored', async () => {
  const gate = new BrowserControl()
  let broken = false
  gate.bindInput(user => { if (!user && broken) throw new Error('native failure') })
  const held = await gate.change('take', (await gate.change()).version)
  broken = true
  await expect(gate.change('release', held.version)).rejects.toThrow('native failure')
  expect(await gate.change()).toEqual(held)
  await expect(gate.run('jarvis_browser_screenshot', vi.fn())).rejects.toThrow('browser_paused')
})

it('stops automation without enabling manual input, even after reopening', async () => {
  const gate = new BrowserControl()
  const input = vi.fn()
  gate.bindInput(input)
  const { version } = await gate.change()
  const queued = vi.fn()
  const job = gate.run('jarvis_browser_click', queued)
  const stop = gate.change('stop', version)
  await expect(job).rejects.toThrow('browser_paused')
  const state = await stop
  expect(state.mode).toBe('stopped')
  expect(queued).not.toHaveBeenCalled()
  expect(input).not.toHaveBeenCalledWith(true)
  expect(await gate.change()).toEqual(state)
  expect(() => gate.requireUser(state.version)).toThrow()
  await expect(gate.change('release', state.version)).rejects.toThrow()
  await expect(gate.run('jarvis_browser_click', queued)).rejects.toThrow()
  const user = await gate.change('take', state.version)
  gate.requireUser(user.version)
  await gate.change('release', user.version)
  await gate.run('jarvis_browser_click', queued)
  expect(queued).toHaveBeenCalledTimes(1)
})

it('only reports browser action kinds and never emits early completion for concurrent jobs', async () => {
  const gate = new BrowserControl()
  const report = vi.fn()
  gate.bindActivity(report)
  let finish!: () => void
  const read = gate.run('jarvis_browser_read', () => new Promise<void>(resolve => { finish = resolve }))
  await gate.run('jarvis_browser_type', () => 'private')
  expect(report.mock.lastCall![0]).toMatchObject({ kind: 'read', phase: 'busy' })
  finish()
  await read
  expect(report.mock.lastCall![0]).toMatchObject({ kind: 'read', phase: 'done' })
  await expect(gate.run('jarvis_browser_click', () => { throw Error('private') })).rejects.toThrow()
  expect(report.mock.lastCall![0]).toMatchObject({ kind: 'click', phase: 'error' })
  expect(JSON.stringify(report.mock.calls)).not.toContain('private')
})
