import {isConsentGatedMapSource} from '../../lib/sanitize'
import {parseRouteData, type RouteData} from './nativeMapModel'
import { parseChart, type ChartSpec } from './nativeChartModel'
import { parseShared, type NativeShared } from './nativeShared'
import { parseBoxLayout, type NativeBoxLayout } from './nativeBoxLayout'
import { kompilérFlade, type FladeProgram } from '../../lib/fladeProgram'

type Json = Record<string, unknown>
export type NativeSpec =
  | { type: 'callout'; tone: 'info' | 'success' | 'warning' | 'danger'; title: string; body: string }
  | { type: 'stats'; title: string; items: Array<{ label: string; value: string; detail: string }> }
  | { type: 'timeline'; title: string; items: Array<{ time: string; title: string; detail: string; status: 'done' | 'current' | 'next' }> }
  | { type: 'comparison'; title: string; columns: string[]; rows: Array<{ label: string; values: string[] }> }
  | { type: 'choices'; title: string; options: Array<{ label: string; prompt: string }> }
  | { type: 'tool'; title: string; tool: string; arguments: Record<string, unknown>; label: string; sti: Array<string | number> }
  | { type: 'location'; title: string; address: string; latitude?: number; longitude?: number }
  // `control` (14/11-2026): den FØRSTE flade med lokal state. Slideren rykker
  // uden at noget modelkald går ud — state bor i komponenten, ikke i samtalen.
  //
  // Forskellen til `choices` er hele pointen: `choices` er et SVAR der sendes
  // tilbage og koster et helt run. `control` regner lokalt. `{bind}` i et
  // tekstfelt interpoleres fra slidernes aktuelle værdi, så fladen kan svare
  // «du har valgt 12» mens brugeren trækker — uden en tur til modellen.
  | { type: 'control'; title: string; fields: Array<
      | { kind: 'slider'; bind: string; label: string; min: number; max: number; step: number; value: number }
      | { kind: 'text'; text: string }
    > }
  // `scene` (2/12-2026): FRI GEOMETRI — den første flade hvor ÉN lokal
  // tilstand driver fire ting samtidigt: tekst, beregning, farve og placering.
  // `control` kunne interpolere et tal ind i en sætning; her flytter tallet
  // selve formen. Geometrien er udtryksstrenge der først regnes i render, så
  // `{vaegt * 0.6}` ændrer bredden mens håndtaget trækkes — uden et modelkald.
  // Koordinaterne er normaliserede 0–100 på begge akser (`viewBox`).
  | { type: 'scene'; title: string; fields: Array<
      { kind: 'slider'; bind: string; label: string; min: number; max: number; step: number; value: number }
    >; elements: Array<{
      kind: 'rect' | 'circle' | 'line' | 'text' | 'polygon'
      x: string; y: string; w: string; h: string; r: string
      hue: string; opacity: string; label: string
      // Anden skive (4/12-2026): streg/fyld, transform og polygon. Tomme
      // strenge = nøglen er ikke sat, så gamle scener renderer uændret.
      stroke: string; fill: '' | 'solid' | 'none'; rotation: string; scale: string
      points: Array<[string, string]>
    }> }
  // `html` (2/12-2026, Bjørn): «Giv DIL en html-type som widget kan». Den
  // lukker det hul `scene` efterlod: scene tegner i et koordinatsystem med
  // fire primitiver og kan ikke bære typografi, layout eller CSS. Her er
  // `html` det FÆRDIGE dokument — pakket på serveren med CSP af
  // `widget_dokument.pak`, så desk og mobil får samme bytes. Klienten sætter
  // det blot i en sandkasse; den pakker ikke selv.
  | { type: 'html'; title: string; html: string }
  // `box` (14/11-2026): bærer børn og rendrer dem rekursivt, så en sammensat
  // flade kan bygges uden modelkald. Kun rene bind-navne — ingen evaluator.
  | { type: 'box'; title: string; children: NativeSpec[]; retning: 'kolonne' | 'raekke' | 'grid'; layout?: NativeBoxLayout; shared?: NativeShared }
  // (14/11-2026) Katalogudvidelse, første bølge: fem typer valgt efter gevinst
  // per risiko. Resten af de ~20 er bevidst IKKE bygget — de skal måles først.
  //
  // Rækkefølgen her er ikke kosmetisk: hver type SKAL have en tilsvarende gren
  // i `core/services/jarvis_ui_guard.py::_diagnosticér`, ellers erklærer
  // guarden den «død», erstatter den med en grå linje og fyrer et helt
  // modelkald for at «rette» en flade der var korrekt skrevet.
  | { type: 'keyvalue'; title: string; items: Array<{ key: string; value: string; detail: string }> }
  | { type: 'progress'; title: string; items: Array<{ label: string; value: number; max: number; detail: string }> }
  | { type: 'quote'; title: string; text: string; source: string; href: string }
  | { type: 'code'; title: string; path: string; language: string; code: string; start: number }
  | { type: 'tabs'; title: string; tabs: Array<{ label: string; children: NativeSpec[] }> }
  // (14/11-2026) Anden bølge — de sidste fem. Rækkefølgen følger guarden, og af
  // samme grund som der: en type uden en guard-gren erklæres død og koster et
  // helt modelkald for at «rette» en flade der var korrekt skrevet.
  //
  // `table` er ikke det samme som en GFM-tabel i prosa. Forskellen er ikke
  // udseendet men interaktionen: her kan læseren sortere lokalt.
  | { type: 'table'; title: string; columns: string[]; rows: string[][] }
  // `chart` er ikke `vis_graf`. Værktøjet tegner et billede og koster et run;
  // denne tegner inline fra data der allerede står i svaret.
  | ChartSpec
  // `form` bygger videre på `control`s state-lag: samme `bind`, flere felt-typer.
  | { type: 'form'; title: string; fields: Array<
      | { kind: 'slider'; bind: string; label: string; min: number; max: number; step: number; value: number }
      | { kind: 'select'; bind: string; label: string; options: string[]; value: string }
      | { kind: 'toggle'; bind: string; label: string; value: boolean }
      | { kind: 'input'; bind: string; label: string; value: string; placeholder: string; required: boolean; numeric: boolean; email: boolean; pattern: string; minLength: number; maxLength: number }
      | { kind: 'text'; text: string }
    > }
  // `tree` er en FLAD liste med `depth` — ikke indlejrede børn. En indlejret form
  // ville kræve en evaluator for at udlede indrykningen, og det er netop undgået.
  | { type: 'tree'; title: string; items: Array<{ name: string; kind: 'dir' | 'file'; depth: number; note: string }> }
  // `diff` genbruger `DiffView`, som selv regner diffen med `lib/diff.lineDiff`.
  | { type: 'diff'; title: string; path: string; old: string; new: string }
  // (14/11-2026) KATALOGETS FØRSTE SKABELON — valgt ved navn i stedet for
  // komponeret fra bunden. Forskellen til `timeline` er ikke udseendet men
  // semantikken: et forløb har en retning (done → current → next), en leverance
  // har en TILSTAND — og `blokeret` er en førsteklasses tilstand med en årsag,
  // ikke bare «ikke nået endnu». Hver post bærer et bevis, fordi en status uden
  // bevis er en påstand. Skabelonen sparer den komposition jeg ellers bygger
  // som box + stats + timeline hver gang jeg rapporterer en leverance.
  | { type: 'leverance-status'; title: string; items: Array<{ label: string; status: 'leveret' | 'igang' | 'blokeret' | 'naeste'; bevis: string }> }
  // Tredje bølge (19/12-2026): gauge · heatmap · board. Tre typer der ikke fandtes
  // i nogen standard — bygget her. Hver har en gren i guarden og i begge klienter.
  | { type: 'gauge'; title: string; items: Array<{ label: string; value: number; max: number; detail: string }> }
  | { type: 'heatmap'; title: string; xLabels: string[]; rows: Array<{ label: string; values: Array<number | null> }> }
  | { type: 'board'; title: string; columns: Array<{ label: string; items: Array<{ title: string; detail: string }> }> }
  // Fjerde bølge (19/12-2026): tjekliste · tabelsøgning · kalendergitter ·
  // netværksgraf · kort med flere punkter. Genbrug af mønstre fra dsh og DIL,
  // men kontrakten er vores — samme i desk, mobil og guard.
  | { type: 'checklist'; title: string; items: Array<{ label: string; checked: boolean }> }
  | { type: 'searchtable'; title: string; columns: string[]; rows: string[][] }
  | { type: 'calendar'; title: string; year: number; month: number; marks: Array<{ day: number; label: string }> }
  | { type: 'network'; title: string; nodes: Array<{ id: string; label: string }>; edges: Array<{ from: string; to: string; label: string }> }
  | { type: 'map'; title: string; points: Array<{ label: string; address: string; latitude?: number; longitude?: number }> }
  // Femte bølge (19/12-2026): gnistlinje · tal med retning · tom-tilstand ·
  // kilder · næste skridt · dagsorden · kortvisning med rute.
  | { type: 'sparkline'; title: string; items: Array<{ label: string; values: number[]; detail: string }> }
  | { type: 'statdelta'; title: string; items: Array<{ label: string; value: string; delta: string; direction: 'up' | 'down' | 'flat'; detail: string }> }
  | { type: 'emptystate'; title: string; body: string; loading: boolean }
  | { type: 'citation'; title: string; items: Array<{ source: string; id: string; quote: string; href: string }> }
  | { type: 'followup'; title: string; items: Array<{ label: string; prompt: string }> }
  | { type: 'agenda'; title: string; items: Array<{ time: string; title: string; detail: string }> }
  | { type: 'mapview'; title: string; points: Array<{ label: string; latitude: number; longitude: number; address: string }>; route: string[]; routeData?: RouteData }
  // Sjette bølge (19/12-2026): DIL's medie- og interaktions-widgets.
  | { type: 'image'; title: string; src: string; alt: string; caption: string }
  | { type: 'lottie'; title: string; src: string; loop: boolean }
  | { type: 'youtube'; title: string; videoId: string; caption: string }
  | { type: 'carousel'; title: string; items: Array<{ label: string; detail: string; src: string }> }
  | { type: 'icon'; title: string; name: string; label: string }
  | { type: 'badge'; title: string; items: Array<{ label: string; tone: 'info' | 'success' | 'warning' | 'danger' }> }
  | { type: 'list'; title: string; ordered: boolean; items: Array<{ label: string; detail: string }> }
  | { type: 'flashcard'; title: string; front: string; back: string; cards?: Array<{front:string;back:string}> }
  | { type: 'tooltip'; title: string; label: string; text: string }
  | { type: 'popover'; title: string; label: string; body: string }
  // Navngivne skabeloner (14/11-2026): `fil-diff`, `maaling-over-tid` og
  // `beslutningsvalg` er genveje over de primitive typer, så jeg kan vælge et
  // færdigt produkt ved navn i stedet for at komponere. De har bevidst INGEN
  // plads i denne union: parseren udfolder dem til `diff`/`chart`/`choices`,
  // så rendereren ser dem aldrig. Stod de her, ville de sidste grene i
  // render-kæden skulle håndtere former der per definition er væk — og
  // `location`-fallbacken ville fejle på en type den ikke kan få.

/** Højeste dybde en `box` må stå i (toppen er dybde 1). En box i dybde 4
 *  afvises; blade (callout osv.) under en dybde-3-box er stadig fine. */
const BOX_MAX_DYBDE = 3
const BOX_MAX_BOERN = 8
// Anden bølge (14/11-2026). Skal matche `_TABLE_MAX_*` m.fl. i
// core/services/jarvis_ui_guard.py — ellers erklærer guarden en flade «ok»
// som parseren derefter kasserer, og så er der ingen der kan se hvorfor.
const TABLE_MAX_KOLONNER = 12
const TABLE_MAX_RAEKKER = 100
const CHART_MAX_PUNKTER = 40
const TREE_MAX_DYBDE = 8
// Tredje bølge (19/12-2026). Skal matche `_GAUGE_MAX_ITEMS` m.fl. i guarden.
const GAUGE_MAX_ITEMS = 4
const HEATMAP_MAX_RAEKKER = 12
const HEATMAP_MAX_KOLONNER = 24
const BOARD_MAX_KOLONNER = 5
const BOARD_MAX_POSTER = 20
// Fjerde bølge (19/12-2026). Skal matche `_CHECKLIST_MAX_ITEMS` m.fl. i guarden.
const CHECKLIST_MAX_ITEMS = 12
const SEARCHTABLE_MAX_KOLONNER = 12
const SEARCHTABLE_MAX_RAEKKER = 100
const CALENDAR_MAX_MARKS = 31
const NETWORK_MAX_NODER = 12
const NETWORK_MAX_KANTER = 20
const MAP_MAX_PUNKTER = 8
// Femte bølge (19/12-2026). Skal matche `_SPARKLINE_MAX_ITEMS` m.fl. i guarden.
const SPARKLINE_MAX_ITEMS = 6
const SPARKLINE_MAX_PUNKTER = 30
const STATDELTA_MAX_ITEMS = 8
const CITATION_MAX_ITEMS = 12
const FOLLOWUP_MAX_ITEMS = 6
const AGENDA_MAX_ITEMS = 12
const MAPVIEW_MAX_PUNKTER = 8
const MAPVIEW_MAX_RUTE = 8
const IMAGE_MAX_SRC = 2000
const YOUTUBE_ID_RE = /^[A-Za-z0-9_-]{11}$/
const CAROUSEL_MAX_ITEMS = 12
const BADGE_MAX_ITEMS = 8
const LIST_MAX_ITEMS = 24


const text = (v: unknown, max = 500) => typeof v === 'string' ? v.trim().slice(0, max) : ''
// `Number.isFinite` — ikke `typeof === 'number'`. Forskellen er målt: `NaN` og
// `Infinity` ER tal for typeof, så de slap igennem og gav `<input type=range
// value={NaN}>`, hvilket er en tavs tom slider. Ingen fejl, ingen flade.
const tal = (v: unknown): number | null => typeof v === 'number' && Number.isFinite(v) ? v : null
const list = (v: unknown, max: number): Json[] => Array.isArray(v)
  ? v.filter((x): x is Json => Boolean(x) && typeof x === 'object' && !Array.isArray(x)).slice(0, max)
  : []

export function parseNativeRichSpec(code: string, delvis = false): NativeSpec | null {
  return parseNativeRichProgram(code, delvis).spec
}

/** Compile-laget (DIL lag 3) + tolkning. `JSON.parse` er stadig den ENESTE der må kaste, og
 *  `kompilérFlade` fanger det. `delvis` er KUN sat mens blokken streames: halv JSON trunkeres
 *  til sidste komplette konstruktion (se `lib/delvisJson.ts`); uden for streaming må en
 *  ødelagt blok ikke blive til en halv flade. */
export function parseNativeRichProgram(code: string, delvis = false): { spec: NativeSpec | null; program: FladeProgram | null } {
  const program = kompilérFlade(code, delvis)
  if (!program) return { spec: null, program: null }
  return { spec: parseNode(program.rod, 1), program }
}

/** Som `list`, men med det rå indeks: serveren adresserer noder efter det. */
const listMedIndeks = (v: unknown, max: number): Array<[number, Json]> => Array.isArray(v)
  ? v.map((x, i): [number, unknown] => [i, x])
    .filter((p): p is [number, Json] => Boolean(p[1]) && typeof p[1] === 'object' && !Array.isArray(p[1]))
    .slice(0, max)
  : []

function parseNode(raw: unknown, depth: number, sti: Array<string | number> = [], strict = false): NativeSpec | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  const node = raw as Json
  return parseNodeObj(node, depth, sti, strict)
}

function parseNodeObj(raw: Json, depth: number, sti: Array<string | number> = [], strict = false): NativeSpec | null {
  const type = text(raw.type, 30)
  const title = text(raw.title, 120)
  if (raw.shared !== undefined && (type !== 'box' || depth !== 1)) return null
  if (type === 'box') {
    if (raw.shared !== undefined && (!Array.isArray(raw.children) || !parseShared(raw.shared, raw.children))) return null
    const layout = parseBoxLayout(raw)
    if (layout === null) return null
    if (depth > BOX_MAX_DYBDE) return null
    const children = listMedIndeks(raw.children, BOX_MAX_BOERN)
      .map(([i, x]) => parseNode(x, depth + 1, [...sti, 'children', i], strict || Boolean(layout) || raw.shared !== undefined))
      .filter((x): x is NativeSpec => x !== null)
    // `retning` er valgfri: kun `raekke`/`grid` kendes; alt andet = kolonne (gammel adfærd).
    const r = text(raw.retning, 10)
    const retning = r === 'raekke' || r === 'grid' ? r : 'kolonne'
    if ((layout || strict || raw.shared !== undefined) && (!Array.isArray(raw.children) || children.length !== raw.children.length)) return null
    const shared = raw.shared === undefined ? undefined : parseShared(raw.shared, children)
    if (shared === null) return null
    return children.length ? { type, title, children, retning, ...(layout ? { layout } : {}), ...(shared ? { shared } : {}) } : null
  }
  if (type === 'keyvalue') {
    const items = list(raw.items, 12).map((x) => ({
      key: text(x.key, 80) || text(x.label, 80), value: text(x.value, 240), detail: text(x.detail, 240),
    })).filter((x) => x.key && x.value)
    return items.length ? { type, title, items } : null
  }
  if (type === 'progress') {
    const items = list(raw.items, 8).map((x) => {
      const label = text(x.label, 120)
      const value = tal(x.value)
      const max = tal(x.max) ?? 100
      // Samme værn som slideren: et `value` der ikke er et endeligt tal giver
      // en bjælke med `width: NaN%` — usynlig, uden nogen fejl nogen steder.
      if (!label || value === null || max <= 0) return null
      return { label, value, max, detail: text(x.detail, 240) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'gauge') {
    const items = list(raw.items, GAUGE_MAX_ITEMS).map((x) => {
      const label = text(x.label, 120)
      const value = tal(x.value)
      const max = tal(x.max) ?? 100
      if (!label || value === null || max <= 0) return null
      return { label, value, max, detail: text(x.detail, 240) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'heatmap') {
    const xLabels = (Array.isArray(raw.xLabels) ? raw.xLabels : []).map((l) => text(l, 20)).slice(0, HEATMAP_MAX_KOLONNER)
    const rows = list(raw.rows, HEATMAP_MAX_RAEKKER).map((r) => {
      const label = text(r.label, 60)
      const values = (Array.isArray(r.values) ? r.values : [])
        .slice(0, HEATMAP_MAX_KOLONNER)
        .map((v) => tal(v))
      if (!label || !values.some((v) => v !== null)) return null
      return { label, values }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return rows.length ? { type, title, xLabels, rows } : null
  }
  if (type === 'board') {
    const columns = list(raw.columns, BOARD_MAX_KOLONNER).map((k) => {
      const label = text(k.label, 60)
      if (!label) return null
      const items = list(k.items, BOARD_MAX_POSTER).map((p) => ({
        title: text(p.title, 160), detail: text(p.detail, 240),
      })).filter((p) => p.title)
      return { label, items }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return columns.length ? { type, title, columns } : null
  }
  if (type === 'checklist') {
    const items = list(raw.items, CHECKLIST_MAX_ITEMS).map((x) => {
      const label = text(x.label, 200)
      if (!label) return null
      return { label, checked: x.checked === true }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'searchtable') {
    const columns = (Array.isArray(raw.columns) ? raw.columns : []).map((c) => text(c, 80)).slice(0, SEARCHTABLE_MAX_KOLONNER)
    if (!columns.length || columns.some((c) => !c)) return null
    const rows = (Array.isArray(raw.rows) ? raw.rows : [])
      .slice(0, SEARCHTABLE_MAX_RAEKKER)
      .map((r) => (Array.isArray(r) ? r.map((c) => text(c, 240)) : null))
      .filter((r): r is string[] => Array.isArray(r) && r.length === columns.length)
    return rows.length ? { type, title, columns, rows } : null
  }
  if (type === 'calendar') {
    const year = tal(raw.year)
    const month = tal(raw.month)
    if (year === null || month === null || !Number.isInteger(year) || !Number.isInteger(month)) return null
    if (year < 1970 || year > 2100 || month < 1 || month > 12) return null
    const marks = list(raw.marks, CALENDAR_MAX_MARKS).map((m) => {
      const day = tal(m.day)
      if (day === null || !Number.isInteger(day) || day < 1 || day > 31) return null
      return { day, label: text(m.label, 40) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return { type, title, year, month, marks }
  }
  if (type === 'network') {
    const nodes = list(raw.nodes, NETWORK_MAX_NODER).map((n) => {
      const id = text(n.id, 60)
      if (!id) return null
      return { id, label: text(n.label, 60) || id }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    const ids = new Set(nodes.map((n) => n.id))
    if (!nodes.length || ids.size !== nodes.length) return null
    const edges = list(raw.edges, NETWORK_MAX_KANTER).map((e) => {
      const from = text(e.from, 60), to = text(e.to, 60)
      if (!from || !to || !ids.has(from) || !ids.has(to)) return null
      return { from, to, label: text(e.label, 60) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return { type, title, nodes, edges }
  }
  if (type === 'map') {
    const points = list(raw.points, MAP_MAX_PUNKTER).map((p) => {
      const label = text(p.label, 120)
      if (!label) return null
      const latitude = typeof p.latitude === 'number' && p.latitude >= -90 && p.latitude <= 90 ? p.latitude : undefined
      const longitude = typeof p.longitude === 'number' && p.longitude >= -180 && p.longitude <= 180 ? p.longitude : undefined
      const address = text(p.address, 300)
      if (!address && (latitude === undefined || longitude === undefined)) return null
      return { label, address, latitude, longitude }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return points.length ? { type, title, points } : null
  }
  if (type === 'sparkline') {
    const items = list(raw.items, SPARKLINE_MAX_ITEMS).map((x) => {
      const label = text(x.label, 120)
      const values = (Array.isArray(x.values) ? x.values : []).map((v) => tal(v))
        .filter((v): v is number => v !== null).slice(0, SPARKLINE_MAX_PUNKTER)
      if (!label || values.length < 2) return null
      return { label, values, detail: text(x.detail, 240) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'statdelta') {
    const items = list(raw.items, STATDELTA_MAX_ITEMS).map((x) => {
      const label = text(x.label, 80)
      const vaerdi = text(x.value, 120) || (typeof x.value === 'number' && Number.isFinite(x.value) ? String(x.value) : '')
      if (!label || !vaerdi) return null
      const retning = String(x.direction)
      const direction: 'up' | 'down' | 'flat' = retning === 'up' || retning === 'down' ? retning : 'flat'
      return { label, value: vaerdi, delta: text(x.delta, 60), direction, detail: text(x.detail, 240) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'emptystate') {
    const body = text(raw.body, 1200)
    if (!title && !body) return null
    return { type, title, body, loading: raw.loading === true }
  }
  if (type === 'citation') {
    const items = list(raw.items, CITATION_MAX_ITEMS).map((x, i) => {
      const source = text(x.source, 300)
      if (!source) return null
      const idTal = tal(x.id)
      return { source, id: idTal !== null ? String(Math.floor(idTal)) : String(i + 1), quote: text(x.quote, 600), href: text(x.href, 500) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'followup') {
    const items = list(raw.items, FOLLOWUP_MAX_ITEMS).map((x) => {
      const label = text(x.label, 80)
      const prompt = text(x.prompt, 600)
      return label && prompt ? { label, prompt } : null
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'agenda') {
    const items = list(raw.items, AGENDA_MAX_ITEMS).map((x) => {
      const tid = text(x.time, 40)
      const titel = text(x.title, 160)
      return tid && titel ? { time: tid, title: titel, detail: text(x.detail, 400) } : null
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'mapview') {
    const points = list(raw.points, MAPVIEW_MAX_PUNKTER).map((p) => {
      const latitude = tal(p.latitude)
      const longitude = tal(p.longitude)
      if (latitude === null || longitude === null || latitude < -90 || latitude > 90 || longitude < -180 || longitude > 180) return null
      const label = text(p.label, 120)
      if (!label) return null
      return { label, latitude, longitude, address: text(p.address, 300) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    if (!points.length) return null
    const kendte = new Set(points.map((p) => p.label))
    const route = (Array.isArray(raw.route) ? raw.route : []).map((r) => text(r, 120))
      .filter((r) => kendte.has(r)).slice(0, MAPVIEW_MAX_RUTE)
    const routeData = raw.routeData === undefined ? undefined : parseRouteData(raw.routeData)
    if (routeData === null) return null
    return { type, title, points, route, ...(routeData ? {routeData} : {}) }
  }
  if (type === 'image') {
    const src = text(raw.src, IMAGE_MAX_SRC)
    if (!src) return null
    const lav = src.toLowerCase()
    if (lav.startsWith('http://') || lav.startsWith('file:') || lav.startsWith('blob:') || lav.startsWith('javascript:') || lav.startsWith('data:image/svg')) return null
    return { type, title, src, alt: text(raw.alt, 200), caption: text(raw.caption, 300) }
  }
  if (type === 'lottie') {
    const src = text(raw.src, IMAGE_MAX_SRC)
    if (!src || isConsentGatedMapSource(src)) return null
    const lav = src.toLowerCase()
    if (lav.startsWith('http://') || lav.startsWith('file:') || lav.startsWith('blob:') || lav.startsWith('javascript:') || lav.startsWith('data:image/svg')) return null
    return { type, title, src, loop: raw.loop !== false }
  }
  if (type === 'youtube') {
    const videoId = text(raw.video_id, 11)
    if (!YOUTUBE_ID_RE.test(videoId)) return null
    return { type, title, videoId, caption: text(raw.caption, 300) }
  }
  if (type === 'carousel') {
    const items = list(raw.items, CAROUSEL_MAX_ITEMS).map((x) => {
      const label = text(x.label, 120)
      return label ? { label, detail: text(x.detail, 300), src: text(x.src, IMAGE_MAX_SRC) } : null
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'icon') {
    const name = text(raw.name, 30)
    return name ? { type, title, name, label: text(raw.label, 120) } : null
  }
  if (type === 'badge') {
    const items = list(raw.items, BADGE_MAX_ITEMS).map((x) => {
      const label = text(x.label, 60)
      if (!label) return null
      const tone = ['info', 'success', 'warning', 'danger'].includes(String(x.tone)) ? String(x.tone) as 'info' | 'success' | 'warning' | 'danger' : 'info'
      return { label, tone }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'list') {
    const items = list(raw.items, LIST_MAX_ITEMS).map((x) => {
      const label = text(x.label, 200)
      return label ? { label, detail: text(x.detail, 400) } : null
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, ordered: raw.ordered === true, items } : null
  }
  if (type === 'flashcard') {
    if (raw.cards !== undefined) {
      if (!Array.isArray(raw.cards) || !raw.cards.length || raw.cards.length > 20) return null
      const cards = raw.cards.map(c => c && typeof c === 'object' && !Array.isArray(c) ? {front:text(c.front, 1200),back:text(c.back, 2400)} : null)
      if (cards.some(c => !c?.front || !c.back)) return null
      const valid = cards as Array<{front:string;back:string}>
      return {type,title,front:valid[0]!.front,back:valid[0]!.back,cards:valid}
    }
    const front = text(raw.front, 600)
    const back = text(raw.back, 1200)
    return front && back ? { type, title, front, back } : null
  }
  if (type === 'tooltip') {
    const label = text(raw.label, 120)
    const body = text(raw.text, 600)
    return label && body ? { type, title, label, text: body } : null
  }
  if (type === 'popover') {
    const label = text(raw.label, 120)
    const body = text(raw.body, 1200)
    return label && body ? { type, title, label, body } : null
  }
  if (type === 'quote') {
    const body = text(raw.text, 2000)
    return body ? { type, title, text: body, source: text(raw.source, 200), href: text(raw.href, 500) } : null
  }
  if (type === 'code') {
    const kode = text(raw.code, 8000)
    if (!kode) return null
    const start = tal(raw.start)
    return {
      type, title, code: kode, path: text(raw.path, 300), language: text(raw.language, 30),
      start: start !== null && start > 0 ? Math.floor(start) : 1,
    }
  }
  if (type === 'tabs') {
    if (depth > BOX_MAX_DYBDE) return null
    if (strict && (!Array.isArray(raw.tabs) || raw.tabs.length < 2 || raw.tabs.length > 5 || raw.tabs.some(tab => {
      if (!tab || typeof tab !== 'object' || Array.isArray(tab)) return true
      const t = tab as Json
      return typeof t.label !== 'string' || !t.label.trim() || t.label.trim().length > 60 || !Array.isArray(t.children) || t.children.length < 1 || t.children.length > BOX_MAX_BOERN
    }))) return null
    const tabs = listMedIndeks(raw.tabs, 5).map(([f, x]) => ({
      label: text(x.label, 60),
      children: listMedIndeks(x.children, BOX_MAX_BOERN)
        .map(([i, c]) => parseNode(c, depth + 1, [...sti, 'tabs', f, 'children', i], strict))
        .filter((c): c is NativeSpec => c !== null),
    })).filter((x) => x.label && x.children.length)
    // Én fane er ikke faner — det er en box med en knap. Samme regel som guarden.
    if (strict && Array.isArray(raw.tabs) && (tabs.length !== raw.tabs.length || tabs.some((tab, i) => tab.children.length !== ((raw.tabs as Json[])[i]?.children as unknown[] | undefined)?.length))) return null
    return tabs.length >= 2 ? { type, title, tabs } : null
  }
  if (type === 'callout') {
    const body = text(raw.body, 1200)
    const tone = ['info', 'success', 'warning', 'danger'].includes(String(raw.tone))
      ? String(raw.tone) as 'info' | 'success' | 'warning' | 'danger' : 'info'
    if (!title && !body) return null
    return { type, tone, title, body }
  }
  if (type === 'stats') {
    const items = list(raw.items, 8).map((x) => ({ label: text(x.label, 80), value: text(x.value, 120), detail: text(x.detail, 240) }))
      .filter((x) => x.label && x.value)
    return items.length ? { type, title, items } : null
  }
  if (type === 'timeline') {
    const items = list(raw.items, 12).map((x) => ({
      time: text(x.time, 60), title: text(x.title, 120), detail: text(x.detail, 500),
      status: ['done', 'current', 'next'].includes(String(x.status)) ? x.status as 'done' | 'current' | 'next' : 'next',
    })).filter((x) => x.title)
    return items.length ? { type, title, items } : null
  }
  if (type === 'comparison') {
    const columns = Array.isArray(raw.columns) ? raw.columns.map((x) => text(x, 80)).filter(Boolean).slice(0, 4) : []
    // 30/10-2026: PAD i stedet for at kassere.
    //
    // Før krævede hver række PRÆCIS `columns.length` values. Manglede én, blev
    // rækken filtreret væk; manglede de alle, blev HELE fladen kasseret og
    // erstattet af en placeholder der aldrig forsvandt. Målt i
    // `state/flade_log.jsonl`: 34 flader med fuldt gyldig JSON blev smidt væk
    // alene på denne regel — de så rigtige ud for mig, var døde for ham.
    //
    // En tom celle er ærlig. En forsvundet flade er ikke.
    const rows = list(raw.rows, 12).map((x) => {
      const givne = Array.isArray(x.values) ? x.values.map((v) => text(v, 240)) : []
      return {
        label: text(x.label, 100),
        values: Array.from({ length: columns.length }, (_, i) => givne[i] ?? ''),
      }
    }).filter((x) => x.label && x.values.some(Boolean))
    return columns.length >= 2 && rows.length ? { type, title, columns, rows } : null
  }
  if (type === 'choices') {
    const options = list(raw.options, 6).map((x) => ({ label: text(x.label, 100), prompt: text(x.prompt, 1000) }))
      .filter((x) => x.label && x.prompt)
    return options.length ? { type, title, options } : null
  }
  if (type === 'tool') {
    const tool = text(raw.tool, 120)
    const label = text(raw.label, 120)
    const args = raw.arguments
    return tool && label && args && typeof args === 'object' && !Array.isArray(args)
      ? { type, title, tool, arguments: args as Record<string, unknown>, label, sti }
      : null
  }
  if (type === 'location') {
    const address = text(raw.address, 300)
    const latitude = typeof raw.latitude === 'number' && raw.latitude >= -90 && raw.latitude <= 90 ? raw.latitude : undefined
    const longitude = typeof raw.longitude === 'number' && raw.longitude >= -180 && raw.longitude <= 180 ? raw.longitude : undefined
    return address || (latitude !== undefined && longitude !== undefined) ? { type, title, address, latitude, longitude } : null
  }
  if (type === 'control') {
    // Felt uden `bind` filtreres væk: uden en nøgle at binde til er der intet
    // at holde state i, og feltet ville se interaktivt ud uden at være det.
    const fields = list(raw.fields, 8).map((x) => {
      if (text(x.kind, 20) === 'text') {
        const t = text(x.text, 600)
        return t ? { kind: 'text' as const, text: t } : null
      }
      const bind = text(x.bind, 40)
      const label = text(x.label, 120)
      if (!bind || !label) return null
      const min = tal(x.min)
      const max = tal(x.max)
      // Et ulovligt interval er en død slider — kassér feltet, ikke fladen.
      if (min === null || max === null || max <= min) return null
      const step = tal(x.step)
      const raaVaerdi = tal(x.value) ?? min
      return {
        kind: 'slider' as const, bind, label, min, max,
        step: step !== null && step > 0 ? step : 1,
        // Klemt ind i intervallet: en `value` uden for [min,max] giver et
        // håndtag der står forkert i forhold til det tal der vises.
        value: Math.min(max, Math.max(min, raaVaerdi)),
      }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    // Mindst ÉN slider: uden et `bind` er der ingen lokal state, og fladen ville
    // være ren tekst forklædt som en kontrol. Det er hele pointen med typen.
    return fields.some((f) => f.kind === 'slider') ? { type, title, fields } : null
  }
  if (type === 'scene') {
    // (2/12-2026) Fri geometri. Værdierne gemmes som UDTRYKSTRENGE og regnes
    // først i render — ellers ville `{vaegt * 0.6}` være fastfrosset til den
    // værdi fladen kom med, og slideren ville ikke flytte noget.
    const fields = list(raw.fields, 8).map((x) => {
      const bind = text(x.bind, 40)
      const label = text(x.label, 120)
      if (!bind || !label) return null
      const min = tal(x.min)
      const max = tal(x.max)
      if (min === null || max === null || max <= min) return null
      const step = tal(x.step)
      const raaVaerdi = tal(x.value) ?? min
      return {
        kind: 'slider' as const, bind, label, min, max,
        step: step !== null && step > 0 ? step : 1,
        value: Math.min(max, Math.max(min, raaVaerdi)),
      }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    // Et tal og en udtryksstreng behandles ens: begge bliver til tekst der
    // senere går gennem `interpolérUdtryk`. En rå `50` er så et udtryk uden
    // krøllede parenteser, og evaluatoren lader den stå urørt.
    const udtryk = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? String(v) : text(v, 200))
    const elements = list(raw.elements, 40).map((x) => {
      const art = text(x.kind, 10)
      if (art !== 'rect' && art !== 'circle' && art !== 'line' && art !== 'text' && art !== 'polygon') return null
      // `points` er par af tal/udtryk. Mindre end tre brugbare par er ingen
      // polygon: guarden afviser den, og klienten tegner den heller ikke.
      const points: Array<[string, string]> = (Array.isArray(x.points) ? x.points : []).slice(0, 12)
        .filter((p): p is unknown[] => Array.isArray(p) && p.length === 2)
        .map((p) => [udtryk(p[0]), udtryk(p[1])] as [string, string])
      if (art === 'polygon' && points.length < 3) return null
      const fyld = text(x.fill, 5)
      return {
        kind: art as 'rect' | 'circle' | 'line' | 'text' | 'polygon',
        x: udtryk(x.x), y: udtryk(x.y), w: udtryk(x.w), h: udtryk(x.h), r: udtryk(x.r),
        hue: udtryk(x.hue), opacity: udtryk(x.opacity), label: text(x.label, 200),
        stroke: udtryk(x.stroke), fill: (fyld === 'solid' || fyld === 'none' ? fyld : '') as '' | 'solid' | 'none',
        rotation: udtryk(x.rotation), scale: udtryk(x.scale), points,
      }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    // Samme gate som `control`: uden en slider er der ingen state at drive
    // formen med, og uden elementer er der intet at tegne.
    return fields.some((f) => f.kind === 'slider') && elements.length
      ? { type, title, fields, elements }
      : null
  }
  if (type === 'table') {
    // Kolonnerne klippes FØRST, og rækkerne klippes til samme længde. Ellers
    // ville en række med flere celler end kolonner forskubbe alt til højre, så
    // tal stod under den forkerte overskrift — værre end at vise færre kolonner.
    const columns = (Array.isArray(raw.columns) ? raw.columns : [])
      .map((k) => text(k, 80)).filter(Boolean).slice(0, TABLE_MAX_KOLONNER)
    if (!columns.length) return null
    const rows = (Array.isArray(raw.rows) ? raw.rows : [])
      .filter((r): r is unknown[] => Array.isArray(r))
      .map((r) => r.slice(0, columns.length).map((c) => text(c, 300)))
      .filter((r) => r.length === columns.length)
      .slice(0, TABLE_MAX_RAEKKER)
    return rows.length ? { type, title, columns, rows } : null
  }
  if (type === 'chart') return parseChart(raw)
  if (type === 'form') {
    const fields = list(raw.fields, 10).map((x) => {
      const art = text(x.kind, 20)
      if (art === 'text') {
        const t = text(x.text, 600)
        return t ? { kind: 'text' as const, text: t } : null
      }
      const bind = text(x.bind, 40)
      const label = text(x.label, 120)
      if (!bind || !label) return null
      if (art === 'slider') {
        const min = tal(x.min)
        const max = tal(x.max)
        if (min === null || max === null || max <= min) return null
        const step = tal(x.step)
        const raa = tal(x.value) ?? min
        return {
          kind: 'slider' as const, bind, label, min, max,
          step: step !== null && step > 0 ? step : 1,
          value: Math.min(max, Math.max(min, raa)),
        }
      }
      if (art === 'select') {
        const options = (Array.isArray(x.options) ? x.options : [])
          .map((o) => text(o, 80)).filter(Boolean).slice(0, 12)
        if (options.length < 2) return null
        const val = text(x.value, 80)
        // Falder tilbage til første mulighed: en `value` der ikke findes i
        // listen ville give et `<select>` uden valgt punkt, altså en tom rude.
        return { kind: 'select' as const, bind, label, options, value: options.includes(val) ? val : options[0] ?? '' }
      }
      if (art === 'toggle') return { kind: 'toggle' as const, bind, label, value: x.value === true }
      if (art === 'input') {
        const minL = tal(x.minLength)
        const maxL = tal(x.maxLength)
        return {
          kind: 'input' as const, bind, label,
          value: text(x.value, 300),
          placeholder: text(x.placeholder, 120),
          required: x.required === true,
          numeric: x.numeric === true,
          email: x.email === true,
          pattern: text(x.pattern, 200),
          minLength: minL !== null && minL >= 0 ? Math.trunc(minL) : 0,
          maxLength: maxL !== null && maxL >= 0 ? Math.trunc(maxL) : 0,
        }
      }
      return null
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    // Mindst ét felt med `bind`: ellers er der ingen lokal state, og fladen
    // ville være ren tekst forklædt som en formular — samme regel som control.
    return fields.some((f) => f.kind !== 'text') ? { type, title, fields } : null
  }
  if (type === 'tree') {
    const items = list(raw.items, 60).map((x) => {
      const name = text(x.name, 200)
      if (!name) return null
      const d = tal(x.depth)
      // Ulovlig dybde klippes til 0 i stedet for at kassere rækken: navnet er
      // stadig sandt, og en rod der mangler ville gøre træet sværere at læse.
      const depth = d !== null && d >= 0 && d <= TREE_MAX_DYBDE ? Math.floor(d) : 0
      return {
        name, depth, note: text(x.note, 160),
        kind: text(x.kind, 10) === 'dir' ? 'dir' as const : 'file' as const,
      }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'diff') {
    const foer = text(raw.old, 20000)
    const efter = text(raw.new, 20000)
    if (!foer && !efter) return null
    return { type, title, path: text(raw.path, 300), old: foer, new: efter }
  }
  // Skabelon-aliaser: navnet er genvejen, formen er den primitive types.
  // Ukendt indhold falder tilbage til null, så en tom skabelon ikke tegnes
  // som en tom ramme — samme degradering som de primitive grene.
  if (type === 'fil-diff') {
    const foer = text(raw.old, 20000)
    const efter = text(raw.new, 20000)
    if (!foer && !efter) return null
    return { type: 'diff', title: text(raw.title, 200), path: text(raw.path, 300), old: foer, new: efter }
  }
  if (type === 'maaling-over-tid') {
    const series = list(raw.series, 4).map((x) => {
      const name = text(x.name, 80)
      // Guarden erklærer aliaset brugbart ud fra `values` og falder ellers
      // tilbage til `points`; parseren skal bruge præcis samme rækkefølge.
      const raekke = Array.isArray(x.values) ? x.values : (Array.isArray(x.points) ? x.points : [])
      const values = raekke
        .map((v) => tal(v)).filter((v): v is number => v !== null).slice(0, CHART_MAX_PUNKTER)
      // Et enkelt punkt tegner ingen udvikling over tid. Derfor følger
      // aliaset guardens mindst-to-regel frem for chartets tidligere tomme prik.
      return values.length >= 2 ? { name, values } : null
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    if (!series.length) return null
    const xLabels = Array.isArray(raw.xLabels)
      ? raw.xLabels.map((v) => text(v, 40)).slice(0, CHART_MAX_PUNKTER)
      : []
    return { type: 'chart', title: text(raw.title, 200), kind: 'line', labels: xLabels, series }
  }
  if (type === 'beslutningsvalg') {
    const options = list(raw.options, 6).map((x) => {
      const label = text(x.label, 120)
      if (!label) return null
      return { label, prompt: text(x.prompt, 500) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    if (!options.length) return null
    return { type: 'choices', title: text(raw.title, 200), options }
  }
  if (type === 'leverance-status') {
    // Ukendt `status` degraderer til `naeste` i stedet for at kassere posten:
    // en post uden sin etiket er stadig læsbar, en forsvundet post er ikke.
    // Samme valg som `comparison`-paddingen (30/10-2026).
    const items = list(raw.items, 12).map((x) => {
      const label = text(x.label, 120)
      if (!label) return null
      const status = ['leveret', 'igang', 'blokeret', 'naeste'].includes(String(x.status))
        ? String(x.status) as 'leveret' | 'igang' | 'blokeret' | 'naeste'
        : 'naeste'
      return { label, status, bevis: text(x.bevis, 300) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    return items.length ? { type, title, items } : null
  }
  if (type === 'html') {
    // Dokumentet er allerede pakket af serveren (CSP + wrapper). Vi kræver
    // kun at der ER et dokument — en tom streng ville give en tom iframe,
    // hvilket er samme tavse fallback som en tom beholder.
    const doc = typeof raw.html === 'string' ? raw.html : ''
    if (!doc.trim()) return null
    return { type: 'html', title: text(raw.title, 200), html: doc }
  }
  return null
}


