/**
 * Revisionshistorik for en flade. Ren logik, ingen React, ingen lagring.
 *
 * ## Reglerne
 *   - En revision er et frosset snapshot. Intet i historikken ændres eller fjernes.
 *   - Rollback er FREMAD: den valgte revisions indhold lægges ind som en ny revision.
 *   - En redigering skal sige hvilken revision den bygger på. Findes den ikke, eller er
 *     der kommet en nyere, afvises den med en typet fejl — ellers ville en gammel kopi
 *     tavst overskrive det nyeste indhold.
 *   - `fladeId` og `lokalState` hører til FLADEN, ikke til revisionen. De overlever både
 *     redigering og rollback; kun indholdet skifter.
 */

export type JsonVaerdi =
  | string
  | number
  | boolean
  | null
  | readonly JsonVaerdi[]
  | { readonly [noegle: string]: JsonVaerdi }

export type JsonObjekt = { readonly [noegle: string]: JsonVaerdi }

export type FladeSpec = JsonObjekt & { readonly type: string }

export type RevisionsAarsag = 'oprettet' | 'redigeret' | 'rollback'

export interface FladeRevision {
  readonly revision: number
  /** Millisekunder siden epoch. */
  readonly tidsstempel: number
  readonly aarsag: RevisionsAarsag
  readonly spec: FladeSpec
}

export interface FladeHistorik {
  readonly fladeId: string
  readonly lokalState: JsonObjekt
  /** Ældste først. Aldrig tom. */
  readonly revisioner: readonly FladeRevision[]
}

export type RevisionsFejlKode =
  /** Revisionen der henvises til findes ikke. */
  | 'ukendt_revision'
  /** Basis-revisionen findes, men der er kommet en nyere siden. */
  | 'foraeldet_basis'

export interface RevisionsFejl {
  readonly kode: RevisionsFejlKode
  readonly revision: number
  readonly nyeste: number
}

export type RevisionsResultat =
  | { readonly ok: true; readonly historik: FladeHistorik; readonly revision: FladeRevision }
  | { readonly ok: false; readonly fejl: RevisionsFejl }

export const erJsonObjekt = (v: unknown): v is Record<string, unknown> =>
  !!v && typeof v === 'object' && !Array.isArray(v)

/**
 * Dyb, frossen kopi af rene JSON-data. Kaster `TypeError` ved alt andet (funktioner,
 * NaN, klasse-instanser, cykler), så et snapshot aldrig stille mister indhold.
 * `undefined` som objektfelt udelades, ligesom i `JSON.stringify`.
 */
export function frysJson(v: unknown, sti = '$', forfaedre: Set<object> = new Set()): JsonVaerdi {
  if (v === null || typeof v === 'string' || typeof v === 'boolean') return v
  if (typeof v === 'number' && Number.isFinite(v)) return v
  if (typeof v !== 'object') throw new TypeError(`${sti}: ikke en JSON-værdi`)
  const prototype: unknown = Object.getPrototypeOf(v)
  // `getPrototypeOf(prototype) === null` dækker også almindelige objekter fra en anden realm.
  if (!Array.isArray(v) && prototype !== null && Object.getPrototypeOf(prototype) !== null) {
    throw new TypeError(`${sti}: kun almindelige objekter og lister`)
  }
  if (forfaedre.has(v)) throw new TypeError(`${sti}: cyklisk struktur`)
  forfaedre.add(v)
  const ud: JsonVaerdi = Array.isArray(v)
    ? Array.from(v, (x, i) => frysJson(x, `${sti}[${i}]`, forfaedre))
    // `fromEntries` laver også `__proto__` til et almindeligt felt i stedet for en prototype.
    : Object.fromEntries(
        Object.entries(v)
          .filter(([, x]) => x !== undefined)
          .map(([k, x]) => [k, frysJson(x, `${sti}.${k}`, forfaedre)]),
      )
  forfaedre.delete(v)
  return Object.freeze(ud)
}

export function frysSpec(spec: unknown): FladeSpec {
  const ud = frysJson(spec)
  if (!erJsonObjekt(ud) || typeof ud.type !== 'string' || ud.type === '') {
    throw new TypeError('$: en flade skal være et objekt med `type`')
  }
  return ud as FladeSpec
}

function lavHistorik(fladeId: string, lokalState: JsonObjekt, revisioner: readonly FladeRevision[]): FladeHistorik {
  return Object.freeze({ fladeId, lokalState, revisioner: Object.freeze([...revisioner]) })
}

export function opretHistorik(
  fladeId: string,
  spec: FladeSpec,
  lokalState: JsonObjekt = {},
  nu: number = Date.now(),
): FladeHistorik {
  const foerste: FladeRevision = Object.freeze({ revision: 1, tidsstempel: nu, aarsag: 'oprettet', spec: frysSpec(spec) })
  return lavHistorik(fladeId, frysJson(lokalState) as JsonObjekt, [foerste])
}

export function nyesteRevision(historik: FladeHistorik): FladeRevision {
  return historik.revisioner[historik.revisioner.length - 1] as FladeRevision
}

export function hentRevision(historik: FladeHistorik, revision: number): FladeRevision | null {
  return historik.revisioner.find((r) => r.revision === revision) ?? null
}

function afvis(historik: FladeHistorik, kode: RevisionsFejlKode, revision: number): RevisionsResultat {
  return { ok: false, fejl: { kode, revision, nyeste: nyesteRevision(historik).revision } }
}

function laegTil(historik: FladeHistorik, spec: FladeSpec, aarsag: RevisionsAarsag, nu: number): RevisionsResultat {
  const revision: FladeRevision = Object.freeze({
    revision: nyesteRevision(historik).revision + 1,
    tidsstempel: nu,
    aarsag,
    spec,
  })
  return {
    ok: true,
    revision,
    historik: lavHistorik(historik.fladeId, historik.lokalState, [...historik.revisioner, revision]),
  }
}

export function tilfoejRevision(
  historik: FladeHistorik,
  basisRevision: number,
  spec: FladeSpec,
  nu: number = Date.now(),
): RevisionsResultat {
  if (!hentRevision(historik, basisRevision)) return afvis(historik, 'ukendt_revision', basisRevision)
  if (basisRevision !== nyesteRevision(historik).revision) return afvis(historik, 'foraeldet_basis', basisRevision)
  return laegTil(historik, frysSpec(spec), 'redigeret', nu)
}

export function rulTilbage(historik: FladeHistorik, revision: number, nu: number = Date.now()): RevisionsResultat {
  const maal = hentRevision(historik, revision)
  if (!maal) return afvis(historik, 'ukendt_revision', revision)
  return laegTil(historik, maal.spec, 'rollback', nu)
}

/** Skift den lokale state uden at lave en revision — state er ikke indhold. */
export function medLokalState(historik: FladeHistorik, lokalState: JsonObjekt): FladeHistorik {
  return lavHistorik(historik.fladeId, frysJson(lokalState) as JsonObjekt, historik.revisioner)
}

/** Sti som segmenter, så en nøgle med punktum ikke kan forveksles med to niveauer. */
export type FeltSti = readonly (string | number)[]

export interface FladeDiff {
  readonly tilfoejet: ReadonlyArray<{ sti: FeltSti; vaerdi: JsonVaerdi }>
  readonly fjernet: ReadonlyArray<{ sti: FeltSti; vaerdi: JsonVaerdi }>
  readonly aendret: ReadonlyArray<{ sti: FeltSti; fra: JsonVaerdi; til: JsonVaerdi }>
}

/**
 * Struktureret forskel fra `a` til `b`. Nøglerækkefølge er ligegyldig. Lister sammenlignes
 * pr. indeks: indsættes et element forrest, ses de efterfølgende som ændrede.
 */
export function sammenlignRevisioner(a: FladeRevision, b: FladeRevision): FladeDiff {
  const tilfoejet: Array<{ sti: FeltSti; vaerdi: JsonVaerdi }> = []
  const fjernet: Array<{ sti: FeltSti; vaerdi: JsonVaerdi }> = []
  const aendret: Array<{ sti: FeltSti; fra: JsonVaerdi; til: JsonVaerdi }> = []

  function gaa(fra: JsonVaerdi, til: JsonVaerdi, sti: FeltSti): void {
    const liste = Array.isArray(fra) && Array.isArray(til)
    if (liste || (erJsonObjekt(fra) && erJsonObjekt(til))) {
      const f = fra as Record<string, JsonVaerdi>
      const t = til as Record<string, JsonVaerdi>
      for (const k of new Set([...Object.keys(f), ...Object.keys(t)])) {
        const understi = [...sti, liste ? Number(k) : k]
        if (!Object.hasOwn(f, k)) tilfoejet.push({ sti: understi, vaerdi: t[k] as JsonVaerdi })
        else if (!Object.hasOwn(t, k)) fjernet.push({ sti: understi, vaerdi: f[k] as JsonVaerdi })
        else gaa(f[k] as JsonVaerdi, t[k] as JsonVaerdi, understi)
      }
      return
    }
    if (fra !== til) aendret.push({ sti, fra, til })
  }

  gaa(a.spec, b.spec, [])
  return { tilfoejet, fjernet, aendret }
}
