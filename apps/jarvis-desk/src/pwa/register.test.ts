/**
 * Opdaterings-knappen: en ventende worker SKAL meldes, også uden en aktiv controller.
 *
 * Målt 9/10-2026 (side-885a39ab9e / side-1038357920): `navigator.serviceWorker.controller`
 * er null på en frisk load — den sættes først når en worker har taget over. Kravet om
 * den skjulte derfor knappen, og klienten kørte videre på det gamle build i det uendelige
 * (railen blev ved med at vise den gamle CSS selvom serveren sendte den nye).
 *
 * En første installation kan kort stå i waiting. En reel opdatering har
 * samtidig en anden aktiv worker i registreringen, også uden controller.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'

import { registerPwa } from './register'

function _stub(sw: unknown) {
  Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: sw })
}

describe('registerPwa', () => {
  afterEach(() => {
    ;(globalThis as Record<string, unknown>).__WEB_BUILD__ = undefined
  })

  it('melder en ventende worker selvom controller er null', async () => {
    ;(globalThis as Record<string, unknown>).__WEB_BUILD__ = true
    const ventende = { state: 'installed' }
    const reg = {
      active: { state: 'activated' },
      waiting: ventende,
      installing: null,
      addEventListener: () => {},
      update: () => Promise.resolve(),
    }
    _stub({ register: () => Promise.resolve(reg), controller: null })
    const set = vi.fn()
    const stop = registerPwa(set)
    await new Promise((r) => setTimeout(r, 0))
    expect(set).toHaveBeenCalledWith(ventende)
    stop()
  })

  it('springer første workers korte ventetid over og melder først dens afløser', async () => {
    ;(globalThis as Record<string, unknown>).__WEB_BUILD__ = true
    const first = new EventTarget()
    const next = new EventTarget()
    const reg = Object.assign(new EventTarget(), {
      active: null as EventTarget | null,
      waiting: null as EventTarget | null,
      installing: null as EventTarget | null,
    })
    _stub({ register: () => Promise.resolve(reg), controller: null })
    const notify = vi.fn()
    const stop = registerPwa(notify)
    await Promise.resolve()
    reg.installing = first
    reg.dispatchEvent(new Event('updatefound'))
    reg.installing = null
    reg.waiting = first
    first.dispatchEvent(new Event('statechange'))
    reg.active = first
    reg.waiting = null
    first.dispatchEvent(new Event('statechange'))
    expect(notify).not.toHaveBeenCalled()

    reg.installing = next
    reg.dispatchEvent(new Event('updatefound'))
    reg.installing = null
    reg.waiting = next
    next.dispatchEvent(new Event('statechange'))
    expect(notify).toHaveBeenCalledTimes(1)
    expect(notify).toHaveBeenCalledWith(next)
    stop()
  })

  it('melder intet når der ikke venter en worker', async () => {
    ;(globalThis as Record<string, unknown>).__WEB_BUILD__ = true
    const reg = {
      waiting: null,
      installing: null,
      addEventListener: () => {},
      update: () => Promise.resolve(),
    }
    _stub({ register: () => Promise.resolve(reg), controller: null })
    const set = vi.fn()
    const stop = registerPwa(set)
    await new Promise((r) => setTimeout(r, 0))
    expect(set).not.toHaveBeenCalled()
    stop()
  })
})
