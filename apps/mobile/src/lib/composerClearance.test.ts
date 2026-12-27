import { composerBottomInset, COMPOSER_REST_HEIGHT } from './composerClearance'

describe('composerBottomInset', () => {
  it('hvileform uden tastatur giver ingen ekstra bundluft', () => {
    expect(composerBottomInset(0, COMPOSER_REST_HEIGHT)).toBe(0)
  })

  it('udfoldet composer lægger væksten oven i', () => {
    // Arbejdsform ~140 dp tekstfelt + knaprække: den aktive runde-linje
    // skal blive synlig over composeren.
    expect(composerBottomInset(0, 196)).toBe(100)
  })

  it('tastatur og vækst tælles hver én gang', () => {
    expect(composerBottomInset(300, 196)).toBe(400)
  })

  it('mindre end hvileform giver aldrig negativ luft', () => {
    expect(composerBottomInset(0, 48)).toBe(0)
    expect(composerBottomInset(-10, 48)).toBe(0)
  })
})
