import { tokens } from './tokens'
import { accentByName, paletteFor } from './palettes'

describe('Companion-design på tværs af samtaler og paneler', () => {
  it('deler mørk palette med temakonteksten', () => {
    expect(tokens.color).toEqual(paletteFor('dark', accentByName('gron')))
    expect(tokens.color.bg0).toBe('#0B1011')
    expect(tokens.color.depth0).toBe(tokens.color.bg0)
    expect(tokens.color.segmentTrack).toBe('#172122')
    expect(tokens.color.segmentActive).toBe('#2A3536')
    expect(tokens.color.accent).toBe('#84ECD0')
    expect(tokens.color.accentDim).toContain('132, 236, 208')
  })

  it('status-grøn lever videre som sin egen farve', () => {
    // Online-prikken er stadig grøn i ChatGPT — den må ikke følge accenten.
    expect(tokens.color.ok).toBe('#4CAF50')
  })

  it('har glas + timing', () => {
    expect(tokens.color.glassFill).toMatch(/rgba\(255, ?255, ?255, ?0\.07\)/)
    expect(tokens.motion.breath).toBe(3000)
    expect(tokens.motion.durBase).toBe(250)
    expect(tokens.motion.heartbeat).toBe(1400)
  })
})
