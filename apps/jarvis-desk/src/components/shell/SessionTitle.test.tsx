import { render } from '@testing-library/react'
import { it, expect, vi } from 'vitest'
import { SessionTitle } from './SessionTitle'

it('reacts to resize and font changes, masks only text that overflows', () => {
  let resize = () => {}
  const observe = vi.fn(), disconnect = vi.fn()
  vi.stubGlobal('ResizeObserver', class {
    constructor(measure: () => void) { resize = measure }
    observe = observe
    disconnect = disconnect
  })
  try {
    const { container, unmount } = render(<SessionTitle title="Den fulde titel" />)
    const row = container.querySelector('.session-titel')!
    expect(row).toHaveAttribute('title', 'Den fulde titel')
    expect(observe).toHaveBeenCalledTimes(2)
    vi.spyOn(row, 'getBoundingClientRect').mockReturnValue({ width: 100 } as DOMRect)
    const width = vi.spyOn(row.firstElementChild!, 'getBoundingClientRect')
    width.mockReturnValue({ width: 100.5 } as DOMRect)
    resize()
    expect(row).toHaveAttribute('data-overflow', 'true')
    width.mockReturnValue({ width: 100 } as DOMRect)
    resize()
    expect(row).toHaveAttribute('data-overflow', 'false')
    unmount()
    expect(disconnect).toHaveBeenCalled()
  } finally { vi.unstubAllGlobals() }
})
