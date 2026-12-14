import { act, render } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { TitelCrossfade } from './TurHoved'

const node = (v: ReturnType<typeof render>) => v.container.querySelector('.rv-titelCrossfadeTekst') as HTMLElement

describe('TitelCrossfade variant=organisk (finjusteret working-step-crossfade)', () => {
  afterEach(() => vi.restoreAllMocks())

  it('et lille skifte opdaterer teksten på samme node uden animation', () => {
    const v = render(<TitelCrossfade tekst="Læser fil 2" aktiv variant="organisk" />)
    const foer = node(v)
    v.rerender(<TitelCrossfade tekst="Læser fil 3" aktiv variant="organisk" />)
    expect(node(v)).toBe(foer)
    expect(node(v).textContent).toBe('Læser fil 3')
    expect(node(v)).not.toHaveAttribute('data-titel-skift')
    expect(node(v)).not.toHaveAttribute('data-crossfade')
  })

  it('et stort skifte får en blød crossfade (ny node, data-titel-skift=stor)', () => {
    const v = render(<TitelCrossfade tekst="Læser kildefilerne" aktiv variant="organisk" />)
    const foer = node(v)
    v.rerender(<TitelCrossfade tekst="Kører testsuiten" aktiv variant="organisk" />)
    expect(node(v)).not.toBe(foer)
    expect(node(v)).toHaveAttribute('data-titel-skift', 'stor')
    expect(node(v).textContent).toBe('Kører testsuiten')
  })

  it('hurtige efterfølgende opdateringer genstarter ikke animationen, men viser altid det nyeste trin (ingen kø)', () => {
    let nu = 1000
    vi.spyOn(performance, 'now').mockImplementation(() => nu)
    const v = render(<TitelCrossfade tekst="Læser kildefilerne" aktiv variant="organisk" />)
    v.rerender(<TitelCrossfade tekst="Kører testsuiten" aktiv variant="organisk" />)   // stort skifte → animation
    const animeret = node(v)
    nu += 200
    v.rerender(<TitelCrossfade tekst="Bygger projektet" aktiv variant="organisk" />)   // stort, men 200 ms efter → slås sammen
    nu += 200
    v.rerender(<TitelCrossfade tekst="Søger efter kaldere" aktiv variant="organisk" />)
    expect(node(v)).toBe(animeret)                          // samme node: animationen blev ikke genstartet
    expect(node(v).textContent).toBe('Søger efter kaldere') // altid det nyeste
    nu += 900
    v.rerender(<TitelCrossfade tekst="Tjekker typerne grundigt" aktiv variant="organisk" />) // roligt nok igen → ny blød overgang
    expect(node(v)).not.toBe(animeret)
  })

  it('NEGATIV KONTROL: originalen genstarter animationen ved hvert skifte, også de små og hurtige', () => {
    const v = render(<TitelCrossfade tekst="Læser fil 2" aktiv />)
    const foer = node(v)
    v.rerender(<TitelCrossfade tekst="Læser fil 3" aktiv />)
    expect(node(v)).not.toBe(foer)
    expect(node(v)).toHaveAttribute('data-crossfade')
  })

  it('uændret tekst giver ingen ny animation', () => {
    const v = render(<TitelCrossfade tekst="Læser kildefilerne" aktiv variant="organisk" />)
    const foer = node(v)
    act(() => { v.rerender(<TitelCrossfade tekst="Læser kildefilerne" aktiv variant="organisk" />) })
    expect(node(v)).toBe(foer)
  })
})
