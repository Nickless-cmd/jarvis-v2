/**
 * Visuel redigering af en flade: egenskaber, rækkefølge og geometri.
 *
 * ## Hvorfor redigeringen arbejder på spec'en og ikke på state
 *
 * En `control`/`form`/`scene` har lokal state — de værdier et håndtag flytter.
 * Men en flade er mere end sine håndtag: titlen, rækkefølgen af rækker,
 * kolonnenavne og en scenes geometri er FORM. Den kan ikke presses ned i
 * state (state afviser lister og objekter med vilje), så redigeringen skriver
 * et nyt spec-objekt og lader revisionen bære det ved siden af state.
 *
 * ## Hvorfor alt går gennem `onRediger`
 *
 * Komponenten ejer ingen kopi af fladen. Hver ændring sendes op til den der
 * viser fladen, som lægger den ind i den kørende `FladeNode`. Dermed findes
 * der præcis én sandhed om hvad brugeren ser, og et gem skriver netop det
 * øjebliksbillede der står på skærmen — ikke et der blev dannet ved mount.
 *
 * ## Rækkefølge er en førsteklasses egenskab
 *
 * «Flyt op/ned» muterer det array feltet peger ind i. Det er den samme
 * operation som modellen laver når den omorganiserer en liste, bare med
 * brugerens hånd — og den gemmes som enhver anden revision.
 */
import type { NativeSpec } from './NativeRichBlock'

export type Sti = (string | number)[]

export interface Felt {
  sti: Sti
  etiket: string
  slags: 'tekst' | 'tal'
}

interface Skema {
  felter: Felt[]
  lister: { navn: string; sti: Sti }[]
}

type Raa = Record<string, unknown>

function somRaa(v: unknown): Raa {
  return v && typeof v === 'object' && !Array.isArray(v) ? (v as Raa) : {}
}

function somListe(v: unknown): unknown[] {
  return Array.isArray(v) ? v : []
}

function tekst(v: unknown): string {
  return typeof v === 'string' || typeof v === 'number' ? String(v) : ''
}

/** Læs en værdi på en sti. Bruges til at vise den nuværende værdi i feltet. */
export function laes(spec: NativeSpec, sti: Sti): unknown {
  let node: unknown = spec
  for (const led of sti) {
    if (Array.isArray(node)) node = node[Number(led)]
    else node = somRaa(node)[String(led)]
  }
  return node
}

/** Skriv en værdi på en sti i en KLON. Originalen røres aldrig. */
export function saetVed(spec: NativeSpec, sti: Sti, vaerdi: unknown): NativeSpec {
  const kopi = JSON.parse(JSON.stringify(spec)) as Raa
  let node: unknown = kopi
  for (let i = 0; i < sti.length - 1; i += 1) {
    const led = sti[i]
    node = Array.isArray(node) ? node[Number(led)] : somRaa(node)[String(led)]
  }
  const sidste = sti[sti.length - 1]
  if (Array.isArray(node)) node[Number(sidste)] = vaerdi
  else if (node && typeof node === 'object') (node as Raa)[String(sidste)] = vaerdi
  return kopi as unknown as NativeSpec
}

/** Flyt et element i et array på en sti. Returnerer samme spec hvis flytningen er ugyldig. */
export function flytVed(spec: NativeSpec, sti: Sti, fra: number, til: number): NativeSpec {
  const kopi = JSON.parse(JSON.stringify(spec)) as Raa
  let node: unknown = kopi
  for (const led of sti) {
    node = Array.isArray(node) ? node[Number(led)] : somRaa(node)[String(led)]
  }
  if (!Array.isArray(node) || til < 0 || til >= node.length || fra < 0 || fra >= node.length) return spec
  const [flyttet] = node.splice(fra, 1)
  node.splice(til, 0, flyttet)
  return kopi as unknown as NativeSpec
}

/** Felterne for én fladetype. Ukendte typer giver en tom editor, ikke en fejl. */
export function skemaFor(spec: NativeSpec): Skema {
  const r = spec as unknown as Raa
  const typ = String(r.type ?? '')
  const felter: Felt[] = []
  const lister: Skema['lister'] = []
  const tekstFelt = (sti: Sti, etiket: string) => felter.push({ sti, etiket, slags: 'tekst' })
  const talFelt = (sti: Sti, etiket: string) => felter.push({ sti, etiket, slags: 'tal' })

  switch (typ) {
    case 'callout':
      tekstFelt(['title'], 'Titel')
      tekstFelt(['body'], 'Tekst')
      break
    case 'quote':
      tekstFelt(['text'], 'Citat')
      tekstFelt(['source'], 'Kilde')
      break
    case 'code':
      tekstFelt(['code'], 'Kode')
      break
    case 'diff':
      tekstFelt(['old'], 'Før')
      tekstFelt(['new'], 'Efter')
      break
    case 'stats':
      tekstFelt(['title'], 'Titel')
      somListe(r.items).forEach((_, i) => {
        tekstFelt(['items', i, 'label'], `Stat ${i + 1} — navn`)
        tekstFelt(['items', i, 'value'], `Stat ${i + 1} — værdi`)
        tekstFelt(['items', i, 'detail'], `Stat ${i + 1} — detalje`)
      })
      lister.push({ navn: 'Stats', sti: ['items'] })
      break
    case 'keyvalue':
      tekstFelt(['title'], 'Titel')
      somListe(r.items).forEach((_, i) => {
        tekstFelt(['items', i, 'key'], `Række ${i + 1} — nøgle`)
        tekstFelt(['items', i, 'value'], `Række ${i + 1} — værdi`)
        tekstFelt(['items', i, 'detail'], `Række ${i + 1} — detalje`)
      })
      lister.push({ navn: 'Rækker', sti: ['items'] })
      break
    case 'progress':
      tekstFelt(['title'], 'Titel')
      somListe(r.items).forEach((_, i) => {
        tekstFelt(['items', i, 'label'], `Bar ${i + 1} — navn`)
        talFelt(['items', i, 'value'], `Bar ${i + 1} — værdi`)
      })
      lister.push({ navn: 'Barer', sti: ['items'] })
      break
    case 'timeline':
      tekstFelt(['title'], 'Titel')
      somListe(r.items).forEach((_, i) => {
        tekstFelt(['items', i, 'title'], `Trin ${i + 1} — titel`)
        tekstFelt(['items', i, 'detail'], `Trin ${i + 1} — detalje`)
      })
      lister.push({ navn: 'Trin', sti: ['items'] })
      break
    case 'choices':
      tekstFelt(['title'], 'Titel')
      somListe(r.options).forEach((_, i) => {
        tekstFelt(['options', i, 'label'], `Valg ${i + 1}`)
      })
      lister.push({ navn: 'Valg', sti: ['options'] })
      break
    case 'tree':
      tekstFelt(['title'], 'Titel')
      somListe(r.items).forEach((_, i) => {
        tekstFelt(['items', i, 'name'], `Knude ${i + 1}`)
      })
      lister.push({ navn: 'Knuder', sti: ['items'] })
      break
    case 'table':
      tekstFelt(['title'], 'Titel')
      somListe(r.columns).forEach((_, i) => tekstFelt(['columns', i], `Kolonne ${i + 1}`))
      somListe(r.rows).forEach((raekke, ri) => {
        somListe(raekke).forEach((_, ci) => tekstFelt(['rows', ri, ci], `Række ${ri + 1}, kolonne ${ci + 1}`))
      })
      lister.push({ navn: 'Rækker', sti: ['rows'] })
      break
    case 'comparison':
      tekstFelt(['title'], 'Titel')
      somListe(r.columns).forEach((_, i) => tekstFelt(['columns', i], `Kolonne ${i + 1}`))
      somListe(r.rows).forEach((raekke, ri) => {
        const r0 = somRaa(raekke)
        tekstFelt(['rows', ri, 'label'], `Række ${ri + 1} — navn`)
        somListe(r0.values).forEach((_, ci) => tekstFelt(['rows', ri, 'values', ci], `Række ${ri + 1}, værdi ${ci + 1}`))
      })
      lister.push({ navn: 'Rækker', sti: ['rows'] })
      break
    case 'scene':
      somListe(r.elements).forEach((el, i) => {
        const e = somRaa(el)
        const kind = String(e.kind ?? 'element')
        talFelt(['elements', i, 'x'], `${kind} ${i + 1} — x`)
        talFelt(['elements', i, 'y'], `${kind} ${i + 1} — y`)
        if ('w' in e) talFelt(['elements', i, 'w'], `${kind} ${i + 1} — bredde`)
        if ('h' in e) talFelt(['elements', i, 'h'], `${kind} ${i + 1} — højde`)
        if ('r' in e) talFelt(['elements', i, 'r'], `${kind} ${i + 1} — radius`)
        if ('hue' in e) talFelt(['elements', i, 'hue'], `${kind} ${i + 1} — farve (0-360)`)
      })
      lister.push({ navn: 'Elementer', sti: ['elements'] })
      break
    case 'control':
    case 'form':
      somListe(r.fields).forEach((f, i) => {
        const ff = somRaa(f)
        if (String(ff.kind ?? '') === 'text') return
        tekstFelt(['fields', i, 'label'], `Felt ${i + 1} — etiket`)
        if ('min' in ff) talFelt(['fields', i, 'min'], `Felt ${i + 1} — min`)
        if ('max' in ff) talFelt(['fields', i, 'max'], `Felt ${i + 1} — max`)
        if ('value' in ff && typeof ff.value === 'number') talFelt(['fields', i, 'value'], `Felt ${i + 1} — værdi`)
      })
      lister.push({ navn: 'Felter', sti: ['fields'] })
      break
    default:
      break
  }
  return { felter, lister }
}

export function FladeRedigering({
  spec,
  onRediger,
}: {
  spec: NativeSpec
  onRediger: (ny: NativeSpec) => void
}) {
  const { felter, lister } = skemaFor(spec)
  if (!felter.length && !lister.length) {
    return (
      <p className="flade-redigering-tom" role="status">
        Denne fladetype har ingen redigerbare felter.
      </p>
    )
  }
  return (
    <div className="flade-redigering">
      {lister.map((liste) => {
        const elementer = somListe(laes(spec, liste.sti))
        return (
          <div key={liste.navn} className="flade-redigering-liste">
            <span className="flade-redigering-liste-navn">{liste.navn}</span>
            <div className="flade-redigering-rack">
              {elementer.map((_, i) => (
                <span key={i} className="flade-redigering-flyt">
                  <button
                    type="button"
                    className="flade-vaerktoej-knap"
                    disabled={i === 0}
                    aria-label={`Flyt ${liste.navn} ${i + 1} op`}
                    onClick={() => onRediger(flytVed(spec, liste.sti, i, i - 1))}
                  >↑</button>
                  <button
                    type="button"
                    className="flade-vaerktoej-knap"
                    disabled={i === elementer.length - 1}
                    aria-label={`Flyt ${liste.navn} ${i + 1} ned`}
                    onClick={() => onRediger(flytVed(spec, liste.sti, i, i + 1))}
                  >↓</button>
                </span>
              ))}
            </div>
          </div>
        )
      })}
      {felter.map((felt) => {
        const vaerdi = laes(spec, felt.sti)
        const noegle = felt.sti.join('.')
        return (
          <label key={noegle} className="flade-redigering-felt">
            <span>{felt.etiket}</span>
            <input
              type={felt.slags === 'tal' ? 'number' : 'text'}
              value={felt.slags === 'tal' ? (typeof vaerdi === 'number' ? vaerdi : '') : tekst(vaerdi)}
              onChange={(e) => {
                const ny = felt.slags === 'tal' ? Number(e.target.value) : e.target.value
                onRediger(saetVed(spec, felt.sti, felt.slags === 'tal' && Number.isNaN(ny as number) ? 0 : ny))
              }}
            />
          </label>
        )
      })}
    </div>
  )
}
