/**
 * Parameteriserede skabeloner for flader. Kun data: ingen eval, ingen funktioner.
 *
 * En skabelon er en grundflade plus en WHITELIST af felter der må udfyldes. Hvert felt
 * har et navn og en sti til et sted der allerede findes i grundfladen. Alt andet afvises,
 * og en værdi skal have samme JSON-art som den den erstatter — et tekstfelt kan derfor
 * ikke udfyldes med et helt nyt element.
 */
import {
  erJsonObjekt,
  frysJson,
  frysSpec,
  hentRevision,
  type FeltSti,
  type FladeHistorik,
  type FladeSpec,
  type JsonVaerdi,
} from './fladeRevisioner'

export interface SkabelonFelt {
  readonly navn: string
  readonly sti: FeltSti
}

export interface FladeSkabelon {
  readonly navn: string
  readonly spec: FladeSpec
  readonly felter: readonly SkabelonFelt[]
}

export type SkabelonFejl =
  | { readonly kode: 'tomt_navn' }
  | { readonly kode: 'ugyldigt_felt'; readonly felt: string }
  | { readonly kode: 'ukendt_felt'; readonly felter: readonly string[] }
  | { readonly kode: 'ugyldig_vaerdi'; readonly felt: string }
  | { readonly kode: 'ukendt_revision'; readonly revision: number }

export type SkabelonResultat =
  | { readonly ok: true; readonly skabelon: FladeSkabelon }
  | { readonly ok: false; readonly fejl: SkabelonFejl }

export type InstansResultat =
  | { readonly ok: true; readonly spec: FladeSpec }
  | { readonly ok: false; readonly fejl: SkabelonFejl }

function findes(rod: JsonVaerdi, sti: FeltSti): boolean {
  let her: unknown = rod
  for (const del of sti) {
    const passer = Array.isArray(her) ? typeof del === 'number' : erJsonObjekt(her) && typeof del === 'string'
    if (!passer || !Object.hasOwn(her as object, del)) return false
    her = (her as Record<string | number, unknown>)[del]
  }
  return true
}

const laes = (rod: JsonVaerdi, sti: FeltSti): JsonVaerdi =>
  sti.reduce<JsonVaerdi>((v, del) => (v as Record<string | number, JsonVaerdi>)[del] as JsonVaerdi, rod)

/** Ny kopi med værdien sat. Stien er verificeret ved oprettelsen. */
function saet(rod: JsonVaerdi, sti: FeltSti, vaerdi: JsonVaerdi): JsonVaerdi {
  const [del, ...rest] = sti
  if (del === undefined) return vaerdi
  if (Array.isArray(rod)) return rod.map((x: JsonVaerdi, i) => (i === del ? saet(x, rest, vaerdi) : x))
  return Object.fromEntries(
    Object.entries(rod as Record<string, JsonVaerdi>).map(([k, x]) => [k, k === del ? saet(x, rest, vaerdi) : x]),
  )
}

const art = (v: JsonVaerdi): string => (v === null ? 'null' : Array.isArray(v) ? 'liste' : typeof v)

/** To stier overlapper når den ene er et præfiks af den anden. */
const overlapper = (a: FeltSti, b: FeltSti): boolean =>
  a.slice(0, b.length).every((del, i) => del === b[i])

export function opretSkabelon(navn: string, spec: FladeSpec, felter: readonly SkabelonFelt[]): SkabelonResultat {
  if (navn.trim() === '') return { ok: false, fejl: { kode: 'tomt_navn' } }
  const grund = frysSpec(spec)
  const godkendte: SkabelonFelt[] = []
  for (const felt of felter) {
    const ugyldig =
      felt.navn.trim() === '' ||
      felt.sti.length === 0 ||
      // Fladens type er skabelonens identitet og kan ikke parameteriseres.
      (felt.sti.length === 1 && felt.sti[0] === 'type') ||
      !findes(grund, felt.sti) ||
      godkendte.some((g) => g.navn === felt.navn || overlapper(g.sti, felt.sti))
    if (ugyldig) return { ok: false, fejl: { kode: 'ugyldigt_felt', felt: felt.navn } }
    godkendte.push(Object.freeze({ navn: felt.navn, sti: Object.freeze([...felt.sti]) }))
  }
  return { ok: true, skabelon: Object.freeze({ navn: navn.trim(), spec: grund, felter: Object.freeze(godkendte) }) }
}

/** Udeladte felter beholder grundfladens værdi. Ét ukendt felt afviser hele kaldet. */
export function instantiérSkabelon(
  skabelon: FladeSkabelon,
  vaerdier: Readonly<Record<string, JsonVaerdi>>,
): InstansResultat {
  const kendte = new Map(skabelon.felter.map((f) => [f.navn, f]))
  const ukendte = Object.keys(vaerdier).filter((k) => !kendte.has(k))
  if (ukendte.length > 0) return { ok: false, fejl: { kode: 'ukendt_felt', felter: ukendte } }

  let spec: JsonVaerdi = skabelon.spec
  for (const [navn, raa] of Object.entries(vaerdier)) {
    const { sti } = kendte.get(navn) as SkabelonFelt
    let vaerdi: JsonVaerdi
    try {
      vaerdi = frysJson(raa)
    } catch {
      return { ok: false, fejl: { kode: 'ugyldig_vaerdi', felt: navn } }
    }
    if (art(vaerdi) !== art(laes(skabelon.spec, sti))) return { ok: false, fejl: { kode: 'ugyldig_vaerdi', felt: navn } }
    spec = saet(spec, sti, vaerdi)
  }
  return { ok: true, spec: frysSpec(spec) }
}

/** Uden `felter` får skabelonen en tom whitelist: intet må udfyldes før nogen har sagt det. */
export function skabelonFraRevision(
  historik: FladeHistorik,
  revision: number,
  navn: string,
  felter: readonly SkabelonFelt[] = [],
): SkabelonResultat {
  const kilde = hentRevision(historik, revision)
  if (!kilde) return { ok: false, fejl: { kode: 'ukendt_revision', revision } }
  return opretSkabelon(navn, kilde.spec, felter)
}
