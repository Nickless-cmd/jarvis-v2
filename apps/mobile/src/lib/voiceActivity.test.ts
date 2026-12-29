import { createBargeDetector, isPlaybackEcho, bargeStep, freshLoud, freshWatch, levelFromDb, utteranceStep } from './voiceActivity'

const O = { speechDb: -35, silenceMs: 1300 }

describe('utteranceStep', () => {
  // Uden dette krav ville tavsheden FØR man begynder at tale afslutte turen
  // med det samme, og man ville aldrig nå at sige noget.
  it('afslutter ikke før der har været tale', () => {
    let w = freshWatch()
    for (let t = 0; t < 10000; t += 120) {
      const r = utteranceStep(w, -60, t, O)
      w = r.watch
      expect(r.ended).toBe(false)
    }
  })

  it('afslutter efter tale fulgt af stilhed længe nok', () => {
    let w = freshWatch()
    w = utteranceStep(w, -20, 0, O).watch          // taler
    expect(utteranceStep(w, -60, 200, O).ended).toBe(false)
    w = utteranceStep(w, -60, 200, O).watch        // stilheden begynder
    expect(utteranceStep(w, -60, 1000, O).ended).toBe(false)
    expect(utteranceStep(w, -60, 1600, O).ended).toBe(true)
  })

  // En pause midt i en sætning må ikke sende halvdelen afsted.
  it('nulstiller stilheden når man taler videre', () => {
    let w = freshWatch()
    w = utteranceStep(w, -20, 0, O).watch
    w = utteranceStep(w, -60, 200, O).watch
    w = utteranceStep(w, -18, 900, O).watch        // taler igen
    expect(utteranceStep(w, -60, 1700, O).ended).toBe(false)
    expect(w.quietSince).toBeNull()
  })
})

describe('bargeStep', () => {
  const B = { bargeDb: -22, holdMs: 400 }

  // Mikrofonen hører også Jarvis' egen stemme fra højttaleren. Et enkelt
  // udbrud må ikke afbryde ham — det skal være vedvarende tale.
  it('afbryder ikke på et enkelt smæld', () => {
    let w = freshLoud()
    w = bargeStep(w, -10, 0, B).watch
    const r = bargeStep(w, -50, 150, B)
    expect(r.hit).toBe(false)
    expect(r.watch.loudSince).toBeNull()
  })

  // At tiden begynder ved 0 er ikke et kunstigt tilfælde — det er dét der
  // afslørede at «0» blev brugt både som tidspunkt og som «ikke i gang».
  it('afbryder når der tales vedvarende', () => {
    let w = freshLoud()
    w = bargeStep(w, -10, 0, B).watch
    expect(bargeStep(w, -12, 300, B).hit).toBe(false)
    expect(bargeStep(w, -12, 450, B).hit).toBe(true)
  })

  it('rører sig ikke ved almindelig baggrundslyd', () => {
    let w = freshLoud()
    for (let t = 0; t < 5000; t += 120) {
      const r = bargeStep(w, -34, t, B)
      w = r.watch
      expect(r.hit).toBe(false)
    }
  })
})

describe('levelFromDb', () => {
  it('lader almindelig tale fylde det meste af skalaen', () => {
    expect(levelFromDb(-160)).toBe(0)
    expect(levelFromDb(-48)).toBe(0)
    expect(levelFromDb(-30)).toBeGreaterThan(0.4)
    expect(levelFromDb(-10)).toBe(1)
  })
})

it('sorterer klik fra uden at ignorere sammenhængende lav tale', () => {
  const options = { ...O, onsetMs: 80, speechDb: -40 }
  let watch = utteranceStep(freshWatch(), -10, 0, options).watch
  watch = utteranceStep(watch, -65, 120, options).watch
  expect(utteranceStep(watch, -65, 2000, options).ended).toBe(false)
  watch = utteranceStep(watch, -39, 2200, options).watch
  watch = utteranceStep(watch, -37, 2320, options).watch
  watch = utteranceStep(watch, -60, 2440, options).watch
  expect(utteranceStep(watch, -60, 3800, options).ended).toBe(true)
  expect(levelFromDb(NaN)).toBe(0)
})

describe('ekko under oplæsning', () => {
  it('ignorerer stabil støj, et enkelt slag og et afbrudt forsøg', () => {
    const duck = jest.fn(() => true)
    const probe = createBargeDetector(duck)
    for (let i=0; i<10; i++) expect(probe.sample(-24, i*60)).toBeNull()
    for (let i=10; i<20; i++) expect(probe.sample(-60, i*60)).toBeNull()
    probe.sample(-22,1200)
    probe.sample(-60,1260)
    expect(duck).not.toHaveBeenCalled()
    probe.sample(-28,1320)
    probe.sample(-28,1380)
    expect(duck).toHaveBeenLastCalledWith(true)
    probe.stop()
    expect(duck).toHaveBeenLastCalledWith(false)
    expect(probe.sample(-20,1560)).toBeNull()
  })

  it('afbryder ikke uden en afspiller, der faktisk kan dæmpes', () => {
    const probe = createBargeDetector(() => false)
    probe.sample(-65,0)
    for (let i=1; i<=30; i++) expect(probe.sample(-22,i*60)).toBeNull()
  })

  it('fanger gentagelser uden at sluge korte afbrydelser', () => {
    const spoken = 'Jeg kan godt vente. Sig stop når du er klar.'
    expect(isPlaybackEcho('GODT vente!', spoken)).toBe(true)
    expect(isPlaybackEcho('Stop!', spoken)).toBe(false)
    expect(isPlaybackEcho('Vent lidt', spoken)).toBe(false)
  })
})
