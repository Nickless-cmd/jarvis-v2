import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { TitelCrossfade } from './TurHoved'

let clock = 0
let nextFrame = 0
let frames = new Map<number, FrameRequestCallback>()

function advanceFrames(count: number) {
  for (let i = 0; i < count; i++) {
    clock += 1000 / 60
    const pending = [...frames.values()]
    frames.clear()
    act(() => pending.forEach((callback) => callback(clock)))
  }
}

beforeEach(() => {
  clock = 0
  nextFrame = 0
  frames = new Map()
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
    const id = ++nextFrame
    frames.set(id, callback)
    return id
  })
  vi.stubGlobal('cancelAnimationFrame', (id: number) => frames.delete(id))
})
afterEach(() => vi.unstubAllGlobals())

describe('aktiv rundelinjes tekstpace', () => {
  it('skriver Code-titlen gradvist, mens shimmerkopien følger samme præfiks uden remount', () => {
    const view = render(<TitelCrossfade tekst="Læser relevante filer" aktiv pace
      paceRateRef={{ current: 48 }} variant="glid" shimmer />)
    const title = view.container.querySelector('.rv-titelGlidInd') as HTMLElement
    const shimmer = view.container.querySelector('.shimmer-v') as HTMLElement
    expect(title).toHaveAttribute('data-titel-pacing')
    expect(title.textContent).toBe('')

    advanceFrames(6)
    const prefix = title.firstChild?.textContent ?? ''
    expect(prefix.length).toBeGreaterThan(0)
    expect(prefix.length).toBeLessThan('Læser relevante filer'.length)
    expect(view.container.querySelector('.shimmer-i')).toHaveAttribute('data-t', prefix)
    expect(view.container.querySelector('.rv-titelGlidInd')).toBe(title)
    expect(view.container.querySelector('.shimmer-v')).toBe(shimmer)

    advanceFrames(60)
    expect(title.firstChild?.textContent).toBe('Læser relevante filer')
    expect(title).not.toHaveAttribute('data-titel-pacing')
    expect(view.container.querySelector('.shimmer-i')).toHaveAttribute('data-t', 'Læser relevante filer')
  })

  it('lader kun det viste præfiks glide ud ved et nyt trin midt i pacen', () => {
    const view = render(<TitelCrossfade tekst="Læser konfigurationen" aktiv pace variant="glid" shimmer />)
    advanceFrames(6)
    const shown = view.container.textContent
    expect(shown?.length).toBeGreaterThan(0)
    expect(shown?.length).toBeLessThan('Læser konfigurationen'.length)
    view.rerender(<TitelCrossfade tekst="Sammenligner ændringerne" aktiv pace variant="glid" shimmer />)
    expect(view.container.querySelector('.rv-titelGlid')).toHaveAttribute('data-forrige', shown)
    expect(view.container.textContent).toBe('')
    advanceFrames(6)
    expect(view.container.querySelector('.shimmer-i')).toHaveAttribute('data-t', view.container.textContent)
  })

  it('pacer også Chat-linjen uden at genstarte dens titelanimation for hvert tegn', () => {
    const view = render(<TitelCrossfade tekst="Arbejder videre" aktiv pace />)
    const title = view.container.querySelector('.rv-titelCrossfadeTekst') as HTMLElement
    advanceFrames(8)
    expect(title.textContent?.length).toBeGreaterThan(0)
    expect(title.textContent?.length).toBeLessThan('Arbejder videre'.length)
    expect(view.container.querySelector('.rv-titelCrossfadeTekst')).toBe(title)
    expect(title).not.toHaveAttribute('data-crossfade')

    advanceFrames(60)
    expect(title.textContent).toBe('Arbejder videre')
    view.rerender(<TitelCrossfade tekst="Arbejder videre" aktiv={false} pace />)
    expect(title.textContent).toBe('Arbejder videre')
  })
})
