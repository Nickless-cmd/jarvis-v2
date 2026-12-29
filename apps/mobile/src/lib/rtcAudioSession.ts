// Begge stemmer bruger samme native AudioSession. Vent med at frigive den,
// til stopAudioSession er færdig, så et sent stop ikke lukker det næste opkald.
let owner: symbol | undefined

export function reserveRtcAudio() {
  if (owner) throw new Error('En stemmesamtale er allerede i gang.')
  const token = owner = Symbol()
  return () => {
    if (owner === token) owner = undefined
  }
}
