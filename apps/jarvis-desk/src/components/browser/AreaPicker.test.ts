import { afterEach, expect, it, vi } from 'vitest'
import { pickArea } from '../../../electron/areaPicker'

const stop = new AbortController()
afterEach(() => {
  window.dispatchEvent(new Event('resize'))
  document.body.replaceChildren()
})

function begin(width = 200, height = 100) {
  const host = document.createElement('div')
  document.body.append(host)
  const result = pickArea(host, stop.signal)
  const layer = host.firstElementChild as HTMLElement
  layer.getBoundingClientRect = () => new DOMRect(45, 50, width, height)
  const key = (key: string, mods?: KeyboardEventInit) =>
    layer.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, cancelable: true, key, ...mods }))
  return { host, layer, key, result }
}

it('moves, fine-tunes and resizes only the overlay, and returns geometry on Enter', async () => {
  const { host, layer, key, result } = begin()
  expect(document.activeElement).toBe(layer)
  const site = vi.fn()
  host.addEventListener('keydown', site)
  expect(key('ArrowRight')).toBe(false)
  key('ArrowUp', { altKey: true })
  key('ArrowDown', { shiftKey: true })
  key('ArrowRight', { shiftKey: true, altKey: true })
  expect(layer.querySelector('[role=status]')?.textContent).toContain('25 × 32')
  key('Enter')
  expect(site).not.toHaveBeenCalled()
  expect(host.childElementCount).toBe(0)
  expect(await result).toEqual({ x: 96, y: 37, w: 25, h: 32, width: 200, height: 100 })
})

it('clamps a keyboard selection to the viewport, including tiny panels', async () => {
  const { host, key, result } = begin(12, 8)
  for (let i = 0; i < 3; i++) {
    key('ArrowLeft', { shiftKey: true })
    key('ArrowRight')
    key('ArrowDown', { shiftKey: true })
  }
  key('Enter')
  expect(host.childElementCount).toBe(0)
  expect(await result).toEqual({ x: 11, y: 0, w: 1, h: 8, width: 12, height: 8 })
})

it.each(['Escape', 'Tab'])('cancels on %s and frees the keyboard', async cancel => {
  const { host, key, result } = begin()
  key('ArrowRight')
  key(cancel)
  expect(host.childElementCount).toBe(0)
  expect(await result).toBeNull()
  expect(window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', cancelable: true }))).toBe(true)
})

it('does not confirm on an opening Enter, key repeat or outside shortcut', () => {
  const { host, key } = begin()
  key('Enter')
  key('ArrowUp', { ctrlKey: true })
  key('Enter')
  key('ArrowLeft')
  key('Enter', { repeat: true })
  expect(host.childElementCount).toBe(1)
})

it('drops stale coordinates when the panel resizes independently of the window', async () => {
  const { layer, key, result } = begin()
  key('ArrowDown')
  layer.getBoundingClientRect = () => new DOMRect(45, 50, 180, 90)
  key('Enter')
  expect(await result).toBeNull()
})

it('allows pointer selection after a keyboard nudge and ignores Enter during the drag', async () => {
  const { layer, host, key, result } = begin()
  layer.setPointerCapture = vi.fn()
  const send = (name: 'pointerdown' | 'pointerup', clientX: number) => {
    const event = new MouseEvent(name, { button: 0, clientX, clientY: 72, bubbles: true })
    Object.assign(event, { pointerId: 1, isPrimary: true })
    if (name === 'pointerdown') layer.onpointerdown!(event as PointerEvent)
    else layer.onpointerup!(event as PointerEvent)
  }
  key('ArrowRight')
  send('pointerdown', 70)
  key('Enter')
  expect(host.childElementCount).toBe(1)
  send('pointerup', 120)
  expect(await result).toEqual({ x: 25, y: 22, w: 50, h: 1, width: 200, height: 100 })
})

it.each(['resize', 'move', 'return', 'capture', 'uncaptured'])('cancels a pointer drag on panel change or lost capture (%s)', async reason => {
  const { host, layer, result } = begin()
  layer.setPointerCapture = vi.fn()
  if (reason === 'uncaptured') layer.setPointerCapture = () => { throw new DOMException('Pointer ended') }
  const pointer = (kind: string, id = 1) => Object.assign(
    new MouseEvent(kind, { button: 0, clientX: kind === 'pointerdown' ? 205 : 100, clientY: 72 }),
    { pointerId: id, isPrimary: true },
  ) as PointerEvent
  layer.onpointerdown!(pointer('pointerdown'))
  if (reason === 'uncaptured') {
    expect(host.childElementCount).toBe(0)
    expect(await result).toBeNull()
    return
  }
  layer.onlostpointercapture?.(pointer('lostpointercapture', 2))
  expect(host.childElementCount).toBe(1)
  if (reason === 'capture') {
    layer.onlostpointercapture?.(pointer('lostpointercapture'))
  } else {
    layer.getBoundingClientRect = () => reason === 'move'
      ? new DOMRect(65, 50, 200, 100)
      : new DOMRect(45, 50, 180, 100)
    if (reason === 'return') {
      layer.onpointermove!(pointer('pointermove'))
      expect(layer.textContent).toContain('Slip og markér igen')
      layer.getBoundingClientRect = () => new DOMRect(45, 50, 200, 100)
    }
    layer.onpointerup!(pointer('pointerup'))
  }
  expect(host.childElementCount).toBe(0)
  expect(await result).toBeNull()
})

it.each(['first', 'second', 'cancel', 'lost'])('drops the entire multi-touch gesture (%s) and lets me draw again', async release => {
  const { host, layer, result, key } = begin()
  layer.setPointerCapture = vi.fn()
  function pointer(type: 'pointerdown' | 'pointermove' | 'pointerup' | 'pointercancel' | 'lostpointercapture', id: number, x: number) {
    const event = Object.assign(new MouseEvent(type, { clientX: x, clientY: 70, button: 0, cancelable: true }),
      { pointerId: id, isPrimary: id !== 2, pointerType: 'touch' })
    layer[`on${type}`]!(event as PointerEvent)
  }
  pointer('pointerdown', 1, 66)
  pointer('pointermove', 1, 82)
  pointer('pointerdown', 2, 112)
  expect(layer.textContent).toContain('én finger')
  const first = release === 'first' ? 1 : 2
  pointer(release === 'cancel' ? 'pointercancel' : release === 'lost' ? 'lostpointercapture' : 'pointerup', first, 112)
  key('ArrowRight')
  key('Enter')
  expect(host.firstElementChild).toBe(layer)
  pointer('pointerup', 3 - first, 145)
  expect(host.firstElementChild).toBe(layer)
  expect(layer.textContent).toContain('Træk et felt')
  pointer('pointerdown', 3, 80)
  pointer('pointermove', 3, 152)
  expect(layer.querySelector('[role=status]')?.textContent).toContain('72 × 1 px')
  pointer('pointerup', 3, 152)
  expect(await result).toEqual({ x: 35, y: 20, w: 72, h: 1, width: 200, height: 100 })
  expect(host.childElementCount).toBe(0)
})
