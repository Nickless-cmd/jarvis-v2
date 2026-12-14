/**
 * Hvor stort er skiftet mellem to arbejdsbeskrivelser? (finjustering af working-step-crossfaden, 1/12-2026)
 *
 * Rundelinjen skal føles som ÉN levende beskrivelse. Et lille skift («Læser fil 2» → «Læser fil 3», en sti eller et tal der ændrer sig) må
 * ske næsten umærkeligt; et ægte skifte af aktivitet («Læser kildefilerne» → «Kører testsuiten») får en blød crossfade. Målet er ord-overlap
 * (Jaccard på ordmængderne) og at den ene tekst er en forlængelse af den anden — ikke en tegnafstand, som ville tælle «Læste»/«Læser» som stort.
 */
export type TitelSkift = 'lille' | 'stor'

const ord = (t: string) => t.toLocaleLowerCase('da').replace(/[^\p{L}\p{N}]+/gu, ' ').trim().split(' ').filter(Boolean)

/** Ordoverlap (Jaccard) mellem to tekster, 0..1. */
export function ordOverlap(a: string, b: string): number {
  const A = new Set(ord(a)), B = new Set(ord(b))
  if (A.size === 0 && B.size === 0) return 1
  let faelles = 0
  for (const x of A) if (B.has(x)) faelles++
  return faelles / (A.size + B.size - faelles)
}

export const LILLE_SKIFT_GRAENSE = 0.5

export function klassificerTitelSkift(fra: string, til: string): TitelSkift {
  const a = fra.trim(), b = til.trim()
  if (!a || !b) return 'stor'
  if (a.startsWith(b) || b.startsWith(a)) return 'lille'
  return ordOverlap(a, b) >= LILLE_SKIFT_GRAENSE ? 'lille' : 'stor'
}

/** Opdateringer tættere end dette (ms) på forrige animations start slås sammen: teksten opdateres på stedet uden at genstarte animationen. */
export const HURTIG_OPDATERING_MS = 700
