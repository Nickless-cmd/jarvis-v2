import { act, render } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { TitelCrossfade } from './TurHoved'
import { laesTitelVariant, TITEL_VARIANT_KEY } from '../../lib/titelVariant'

const wrapper = (v: ReturnType<typeof render>) => v.container.querySelector('.rv-titelGlid') as HTMLElement
const ind = (v: ReturnType<typeof render>) => v.container.querySelector('.rv-titelGlidInd') as HTMLElement

describe('TitelCrossfade variant=glid (sidelæns glid med fade, 2/12-2026)', () => {
  afterEach(() => vi.restoreAllMocks())

  it('første visning har ingen gammel tekst og ingen animation', () => {
    const v = render(<TitelCrossfade tekst="Læser kildefilerne" aktiv variant="glid" />)
    expect(wrapper(v)).not.toHaveAttribute('data-forrige')
    expect(ind(v)).not.toHaveAttribute('data-titel-skift')
    expect(ind(v).textContent).toBe('Læser kildefilerne')
  })

  it('et skifte bærer den gamle tekst som data-forrige, mens DOM kun rummer det nyeste trin', () => {
    const v = render(<TitelCrossfade tekst="Læser kildefilerne" aktiv variant="glid" />)
    const foer = wrapper(v)
    v.rerender(<TitelCrossfade tekst="Kører testsuiten" aktiv variant="glid" />)
    expect(wrapper(v)).not.toBe(foer)                                   // ny nøgle: glidet genstarter
    expect(wrapper(v)).toHaveAttribute('data-forrige', 'Læser kildefilerne')
    expect(ind(v)).toHaveAttribute('data-titel-skift', 'stor')
    expect(v.container.textContent).toBe('Kører testsuiten')            // ingen dobbelt tekst
    expect(v.container.textContent).not.toContain('Læser kildefilerne')
  })

  it('et lille skifte glider også, men markeres som lille (kortere og mindre)', () => {
    const v = render(<TitelCrossfade tekst="Læser fil 2" aktiv variant="glid" />)
    v.rerender(<TitelCrossfade tekst="Læser fil 3" aktiv variant="glid" />)
    expect(wrapper(v)).toHaveAttribute('data-forrige', 'Læser fil 2')
    expect(ind(v)).toHaveAttribute('data-titel-skift', 'lille')
  })

  it('næsten samtidige skift opdaterer på stedet (ingen genstart i hakker), og viser altid det nyeste trin', () => {
    let nu = 1000
    vi.spyOn(performance, 'now').mockImplementation(() => nu)
    const v = render(<TitelCrossfade tekst="Læser kildefilerne" aktiv variant="glid" />)
    v.rerender(<TitelCrossfade tekst="Kører testsuiten" aktiv variant="glid" />)
    const glider = wrapper(v)
    nu += 100
    v.rerender(<TitelCrossfade tekst="Bygger projektet" aktiv variant="glid" />)
    expect(wrapper(v)).toBe(glider)
    expect(wrapper(v)).toHaveAttribute('data-forrige', 'Læser kildefilerne')   // det igangværende glid er uforstyrret
    expect(ind(v).textContent).toBe('Bygger projektet')
    nu += 400
    v.rerender(<TitelCrossfade tekst="Tjekker typerne" aktiv variant="glid" />)
    expect(wrapper(v)).not.toBe(glider)
    expect(wrapper(v)).toHaveAttribute('data-forrige', 'Bygger projektet')
  })

  it('uændret tekst giver intet nyt glid', () => {
    const v = render(<TitelCrossfade tekst="Læser kildefilerne" aktiv variant="glid" />)
    const foer = wrapper(v)
    act(() => { v.rerender(<TitelCrossfade tekst="Læser kildefilerne" aktiv variant="glid" />) })
    expect(wrapper(v)).toBe(foer)
  })

  it('NEGATIV KONTROL: komponentens egen standard (Chat Mode og øvrige) glider ikke', () => {
    const v = render(<TitelCrossfade tekst="Læser kildefilerne" aktiv />)
    v.rerender(<TitelCrossfade tekst="Kører testsuiten" aktiv />)
    expect(v.container.querySelector('.rv-titelGlid')).toBeNull()
    expect(v.container.querySelector('[data-crossfade]')).not.toBeNull()
  })
})

describe('laesTitelVariant: glid er standard for Code Mode, de to andre er valgbare', () => {
  afterEach(() => localStorage.removeItem(TITEL_VARIANT_KEY))
  it.each([[null, 'glid'], ['glid', 'glid'], ['organisk', 'organisk'], ['original', 'original'], ['noget-andet', 'glid']])('%s → %s', (gemt, forventet) => {
    if (gemt === null) localStorage.removeItem(TITEL_VARIANT_KEY); else localStorage.setItem(TITEL_VARIANT_KEY, gemt)
    expect(laesTitelVariant()).toBe(forventet)
  })
})
