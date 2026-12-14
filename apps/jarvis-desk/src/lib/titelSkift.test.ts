import { describe, expect, it } from 'vitest'
import { klassificerTitelSkift, ordOverlap } from './titelSkift'

describe('titelSkift: lille mod stort skift', () => {
  it.each([
    ['Læser fil 2', 'Læser fil 3', 'lille'],
    ['Læser server.py', 'Læser server.py og testen', 'lille'],
    ['Kører bash 1', 'Kører bash 2', 'lille'],
    ['Læser kildefilerne', 'Kører testsuiten', 'stor'],
    ['Sammenligner med testen', 'Bygger projektet', 'stor'],
    ['', 'Tænker', 'stor'],
  ])('%s → %s = %s', (fra, til, forventet) => expect(klassificerTitelSkift(fra, til)).toBe(forventet))
  it('overlappet er symmetrisk og 1 for ens tekster', () => {
    expect(ordOverlap('a b c', 'c b a')).toBe(1)
    expect(ordOverlap('Læser fil', 'Skriver rapport')).toBe(0)
  })
})
