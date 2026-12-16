import { describe, expect, it, vi } from 'vitest'
import { aabnSideOpgave, SIDE_OPGAVE_AABN_EVENT } from './sideOpgaveHighlight'

describe('aabnSideOpgave', () => {
  it('dispatches the selected task id', () => {
    const listener = vi.fn(); window.addEventListener(SIDE_OPGAVE_AABN_EVENT, listener, { once: true })
    aabnSideOpgave('task/1')
    expect((listener.mock.calls[0]![0] as CustomEvent).detail).toEqual({ id: 'task/1' })
  })
})
