import { FladeVaerktoejer } from './FladeVaerktoejer'
import { createContext, useContext, useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, CircleAlert, Info, MapPin } from 'lucide-react'
import { openExternalUrl } from '../../lib/host'
import { interpolérUdtryk } from '../../lib/udtryk'
import { kompilérFlade, type FladeProgram } from '../../lib/fladeProgram'
import { fladeStatus, settleKontrol, vaelgVisning } from '../../lib/fladeVisning'
import { hentWidgetNonce, hoejdeScript, medNonce } from './WidgetBlock'
import { logFlade } from '../../lib/fladeLog'
import { WidgetPrompt } from './WidgetBlock'
import type { ApiConfig } from '../../lib/api'
import { gemFladeRevision, hentFladeRevision } from '../../lib/fladeRevision'
import { DiffView } from './DiffView'
import { beskrivUdfald, normalisérUdfald, type FladeUdfald } from '../../lib/fladeHandling'
import { useWidgetPalet } from '../../lib/widgetPalet'
import { FladeDeferredTurnContext } from '../../lib/fladeDeferredTurn'
import type { DeferredToolUdfald } from '../../lib/fladeHandling'

type Json = Record<string, unknown>
export type NativeSpec =
  | { type: 'callout'; tone: 'info' | 'success' | 'warning' | 'danger'; title: string; body: string }
  | { type: 'stats'; title: string; items: Array<{ label: string; value: string; detail: string }> }
  | { type: 'timeline'; title: string; items: Array<{ time: string; title: string; detail: string; status: 'done' | 'current' | 'next' }> }
  | { type: 'comparison'; title: string; columns: string[]; rows: Array<{ label: string; values: string[] }> }
  | { type: 'choices'; title: string; options: Array<{ label: string; prompt: string }> }
  | { type: 'tool'; title: string; tool: string; arguments: Record<string, unknown>; label: string }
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
  | { type: 'box'; title: string; children: NativeSpec[]; retning: 'kolonne' | 'raekke' | 'grid' }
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
  | { type: 'chart'; title: string; kind: 'line' | 'bar'; labels: string[]; series: Array<{ name: string; values: number[] }> }
  // `form` bygger videre på `control`s state-lag: samme `bind`, flere felt-typer.
  | { type: 'form'; title: string; fields: Array<
      | { kind: 'slider'; bind: string; label: string; min: number; max: number; step: number; value: number }
      | { kind: 'select'; bind: string; label: string; options: string[]; value: string }
      | { kind: 'toggle'; bind: string; label: string; value: boolean }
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
const CHART_MAX_SERIER = 4
const CHART_MAX_PUNKTER = 40
const TREE_MAX_DYBDE = 8

/** Etiketten pr. leverance-tilstand. Bor her og ikke i render-grenen, så
 *  teksten og ikonet ikke kan drive fra hinanden. */
const LEVERANCE_ETIKET: Record<'leveret' | 'igang' | 'blokeret' | 'naeste', string> = {
  leveret: 'Leveret', igang: 'I gang', blokeret: 'Blokeret', naeste: 'Næste',
}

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

function parseNode(raw: unknown, depth: number): NativeSpec | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  const node = raw as Json
  return parseNodeObj(node, depth)
}

function parseNodeObj(raw: Json, depth: number): NativeSpec | null {
  const type = text(raw.type, 30)
  const title = text(raw.title, 120)
  if (type === 'box') {
    if (depth > BOX_MAX_DYBDE) return null
    const children = list(raw.children, BOX_MAX_BOERN)
      .map((x) => parseNode(x, depth + 1))
      .filter((x): x is NativeSpec => x !== null)
    // `retning` er valgfri: kun `raekke`/`grid` kendes; alt andet = kolonne (gammel adfærd).
    const r = text(raw.retning, 10)
    const retning = r === 'raekke' || r === 'grid' ? r : 'kolonne'
    return children.length ? { type, title, children, retning } : null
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
    const tabs = list(raw.tabs, 5).map((x) => ({
      label: text(x.label, 60),
      children: list(x.children, BOX_MAX_BOERN)
        .map((c) => parseNode(c, depth + 1))
        .filter((c): c is NativeSpec => c !== null),
    })).filter((x) => x.label && x.children.length)
    // Én fane er ikke faner — det er en box med en knap. Samme regel som guarden.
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
      ? { type, title, tool, arguments: args as Record<string, unknown>, label }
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
  if (type === 'chart') {
    // Ét kanonisk skema (1/12-2026): serien hedder `values`, x-aksen hedder
    // `xLabels`. `points` og `labels` accepteres som aliaser, så flader skrevet
    // før ensretningen ikke dør — og så prompt, guard og renderer aldrig igen
    // kan modsige hinanden om det samme felt.
    const labels = (Array.isArray(raw.xLabels) ? raw.xLabels : Array.isArray(raw.labels) ? raw.labels : [])
      .map((l) => text(l, 40)).slice(0, CHART_MAX_PUNKTER)
    const series = list(raw.series, CHART_MAX_SERIER).map((s) => ({
      name: text(s.name, 60),
      // `tal()` kasserer NaN/Infinity. Uden det ville SVG'en tegne en streg der
      // knækkede usynligt: den springer ugyldige punkter over uden at fejle.
      values: (Array.isArray(s.values) ? s.values : Array.isArray(s.points) ? s.points : [])
        .map((v) => tal(v)).filter((v): v is number => v !== null).slice(0, CHART_MAX_PUNKTER),
    })).filter((s) => s.values.length >= 2)
    if (!series.length) return null
    const kind = text(raw.kind, 10) === 'bar' ? 'bar' as const : 'line' as const
    return { type, title, kind, labels, series }
  }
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

/** `html`-fladen: et server-pakket dokument i en sandkasse.
 *
 *  Tre ting den IKKE gør, og hvorfor:
 *  - Den pakker ikke selv. Dokumentet kommer færdigt fra serveren, så desk og
 *    mobil får samme bytes og samme CSP. En CSP glemt i én klient ville være
 *    et hul kun på den flade.
 *  - Den bruger ikke `dangerouslySetInnerHTML`. Dokumentet går i `srcdoc` på
 *    en iframe med `sandbox="allow-scripts"` — uden `allow-same-origin`, som
 *    sammen med `allow-scripts` ville ophæve sandkassen.
 *  - Den har ingen fast højde. En iframe har ingen indholds-højde udefra, så
 *    dokumentet melder sin egen via `HOEJDE_SCRIPT` — samme script som
 *    widget-vejen, så der ikke findes to kopier der kan drive fra hinanden.
 */
function HtmlFlade({ spec }: { spec: { title: string; html: string } }) {
  const iframe = useRef<HTMLIFrameElement | null>(null)
  const [hoejde, setHoejde] = useState(160)
  const [nonce, setNonce] = useState('')
  useEffect(() => {
    let levende = true
    hentWidgetNonce().then((n) => { if (levende) setNonce(n) }).catch(() => {})
    return () => { levende = false }
  }, [])
  // Paletten ind i dokumentet: efter load og når accent/tema skifter.
  useWidgetPalet(iframe, nonce)
  useEffect(() => {
    function paaBesked(e: MessageEvent) {
      // Kun VORES egen iframe må sætte højden. Et andet vindue må ikke kunne
      // ændre layoutet i tråden.
      if (!iframe.current || e.source !== iframe.current.contentWindow) return
      const d = e.data
      if (!d || typeof d !== 'object' || d.type !== 'jarvis-widget-hoejde') return
      const h = Number(d.hoejde)
      // Under 48 px er ikke en lille flade — det er endnu ingen måling.
      if (!Number.isFinite(h) || h < 48) return
      setHoejde(Math.min(Math.round(h), 100_000))
    }
    window.addEventListener('message', paaBesked)
    return () => window.removeEventListener('message', paaBesked)
  }, [])
  return <section className="native-rich native-html" aria-label={spec.title || 'Flade'}>
    <Heading title={spec.title} />
    <iframe
      ref={iframe}
      className="native-html-ramme"
      title={spec.title || 'flade'}
      sandbox="allow-scripts"
      referrerPolicy="no-referrer"
      loading="lazy"
      srcDoc={medNonce(spec.html + hoejdeScript(0), nonce)}
      style={{ width: '100%', height: hoejde, border: 0, display: 'block' }}
    />
  </section>
}

function Heading({ title }: { title: string }) { return title ? <h4 className="native-rich-title">{title}</h4> : null }

/** Må `control`-fladen vises her? (14/11-2026)
 *
 *  Default er NEJ. Fladen er delt: `BlocksRenderer` bruges både af
 *  `ChatFlowPresentation` (chat mode) og af `RaekkeTranskript` (code mode), så
 *  uden en gate ville slideren også dukke op i maskinrummet. En default der
 *  lukker ude er den eneste sikre retning — glemmer nogen at sætte flaget,
 *  forsvinder fladen i stedet for at dukke op det forkerte sted. */
export const FladeKontrolContext = createContext(false)

/** G5 lag 2: API-config til flade-revisioner.
 *
 *  `NativeRichBlock` fik før kun `code` og `streaming` — den kunne ikke tale
 *  med serveren. Config kommer fra `ChatFlowPresentation`, som allerede har
 *  den, og føres herned gennem en kontekst frem for som prop: fladen kan
 *  sidde dybt i et træ, og hver mellemled skulle ellers bære den videre.
 *
 *  Default er `undefined`, og så gemmer fladen intet. Det er den sikre
 *  retning: en flade uden config (code mode, tests, harness) skal ikke
 *  skrive til en historik den ikke er en del af. */
export const FladeApiContext = createContext<ApiConfig | undefined>(undefined)

/**
 * Fladens præsentationsidentitet — hvor den lever, ikke hvad den indeholder.
 *
 * Type + bind-navne er STRUKTUR. To flader med identiske bind-navne er to
 * forskellige flader og må ikke dele historik (målt 8/12-2026: den gamle nøgle
 * gjorde præcis det). Identiteten kræver derfor samtalen, beskeden og fladens
 * plads blandt beskedens flader.
 *
 * `instans` er beskedens blok-identitet (`blokId`), som allerede er
 * host-genereret og stabil — ikke et render-indeks, der flytter sig når
 * grupperingen ændres.
 *
 * Default er `undefined`, og så gemmer fladen intet. Samme fail-closed regel
 * som `FladeApiContext`: hellere ingen historik end forkert historik.
 */
export interface FladePraesentation {
  sessionId: string
  beskedId: string
  instans: string
}
export const FladePraesentationContext = createContext<FladePraesentation | undefined>(undefined)

/**
 * Rollback-handtaget: `FladeNode` publicerer sin «anvend denne revision» til
 * værktøjslinjen, som er dens SØSKENDE og ikke kan nå dens state direkte.
 *
 * Ref'en ejes af blokken, så der findes præcis ét handtag pr. flade-instans.
 * Uden det ville en rollback kun skrive en ny revision på serveren mens den
 * flade brugeren ser stadig stod på de gamle tal — og en debounce der ventede
 * ville bagefter gemme de gamle tal oven på rollback-revisionen.
 */
export type FladeRollbackHandtag = (
  state: Record<string, number | string | boolean>,
  revision: number,
) => void
export const FladeRollbackContext = createContext<
  { current: FladeRollbackHandtag | null } | undefined
>(undefined)

export function NativeRichBlock({
  code,
  hostMessageIsStreaming = false,
  fallbackNode = null,
  fladeInstans = '',
}: {
  code: string
  /** Beskeden fladen sidder i streamer stadig. Kilden regnes som streamende indtil JSON'en er komplet. */
  hostMessageIsStreaming?: boolean
  /** Vises kun når der hverken er en ny eller en sidst virkende flade. */
  fallbackNode?: ReactNode
  /** Beskedens blok-identitet — fladens plads blandt beskedens flader. */
  fladeInstans?: string
}) {
  // DIL lag 4. Et nyt program der fejler lader det SIDST VIRKENDE stå.
  const { spec: ny, program } = parseNativeRichProgram(code, hostMessageIsStreaming)
  const sidst = useRef<{ spec: NativeSpec; code: string } | null>(null)
  if (ny) sidst.current = { spec: ny, code }
  const visning = vaelgVisning(ny, sidst.current?.spec ?? null)
  // Kilden streamer så længe JSON'en ikke kan parses komplet (trunkeret eller helt ulæselig).
  const isSourceStreaming = hostMessageIsStreaming && (program === null || program.trunkeret)
  const [afvigelser, setAfvigelser] = useState<string[]>([])
  // Brugerens redigerede form. Nulstilles når kilden skifter, så en ny flade
  // ikke arver den forrige beskedens redigering.
  const [redigeret, setRedigeret] = useState<NativeSpec | null>(null)
  useEffect(() => { setRedigeret(null) }, [code])
  // Hooken SKAL stå før alle betingede returns nedenfor — samme krav som de
  // øvrige. Den læser den ydre præsentationskontekst og beriger den med
  // blokkens egen identitet, så to identiske flader i samme besked ikke deler
  // historik.
  const ydrePraesentation = useContext(FladePraesentationContext)
  const domRef = useRef<HTMLDivElement | null>(null)
  // Ét handtag pr. flade-instans: FladeNode skriver sin «anvend revision»
  // her, og værktøjslinjen kalder det efter en accepteret rollback.
  const rollbackHandtag = useRef<FladeRollbackHandtag | null>(null)
  const afsluttet = !isSourceStreaming && !hostMessageIsStreaming

  // S3: efterkontrol af det TEGNEDE resultat når streamen er stoppet.
  useEffect(() => {
    if (!afsluttet || !ny || !program) { setAfvigelser([]); return }
    const r = settleKontrol(program, ny, domRef.current?.textContent ?? '')
    setAfvigelser(r.afvigelser)
    if (!r.ok) {
      logFlade({
        udfald: 'settle-afvigelse', foer: '', efter: '', blok: code,
        className: 'language-jarvis-ui', lang: 'jarvis-ui', kode: r.afvigelser.join(' | '),
      })
    }
  }, [afsluttet, code]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!visning.spec) return <>{fallbackNode}</>
  const status = fladeStatus({
    isSourceStreaming,
    hostMessageIsStreaming,
    fallback: visning.fallback,
    afvigelser,
  })
  // `key` er bundet til INDHOLDET af den viste flade (29/10-2026), ikke til renderet. Ved en
  // fallback står nøglen stille, så den gamle flade ikke remountes og erstattes.
  const nøgle = sidst.current?.code ?? code
  return (
    <>
      <div className="flade-ankomst" key={nøgle} ref={domRef}>
        <FladeRollbackContext.Provider value={rollbackHandtag}>
          <FladePraesentationContext.Provider
            value={
              ydrePraesentation
                ? { ...ydrePraesentation, instans: fladeInstans || ydrePraesentation.instans }
                : undefined
            }
          >
            <FladeNode spec={redigeret ?? visning.spec} />
            {/* Værktøjslinjen står INDE i provideren: den skal se samme
                instans som fladen, ellers deler to flader i samme besked
                historik (målt 9/12-2026). Den får den VISTE form, så et gem
                skriver det brugeren står med — ikke det fladen startede med. */}
            {!isSourceStreaming ? (
              <FladeVaerktoejer spec={redigeret ?? visning.spec} onRediger={setRedigeret} />
            ) : null}
          </FladePraesentationContext.Provider>
        </FladeRollbackContext.Provider>
      </div>
      {status ? <div className="flade-status" role="status" aria-live="polite">{status}</div> : null}
    </>
  )
}

// Én node i fladetræet. Hver node er sin EGEN komponent med sine egne hooks,
// så `control` i et barn har sin egen state, og hook-rækkefølgen i hver
// instans er konstant uanset fladetype.
function FladeNode({ spec }: { spec: NativeSpec }) {
  const send = useContext(WidgetPrompt)
  const kontrolTilladt = useContext(FladeKontrolContext)
  const deferred = useContext(FladeDeferredTurnContext)
  // G5 lag 2: fladens revisionshistorik. Hooken står før alle betingede
  // returns — samme krav som de øvrige state-hooks ovenfor.
  const apiConfig = useContext(FladeApiContext)
  // Præsentationsidentiteten læses som PRIMITIVE værdier, ikke som objekt:
  // kontekst-værdien er en ny reference ved hver render, og et objekt i en
  // effekt-afhængighed ville få hentningen til at køre i ring.
  const praesentation = useContext(FladePraesentationContext)
  const pSes = praesentation?.sessionId ?? ''
  const pBes = praesentation?.beskedId ?? ''
  const pIns = praesentation?.instans ?? ''
  const widgetInstanceId = useId()
  // Lokal state for `control` (14/11-2026). Hooken SKAL stå før alle
  // betingede returns nedenfor: ellers ville hook-rækkefølgen skifte med
  // fladetypen, og React kaster ved næste render. Det er den fælde der gør
  // at en flade kan se rigtig ud én gang og dræbe visningen bagefter.
  const [kontrolVaerdier, setKontrolVaerdi] = useState<Record<string, number | string | boolean>>({})
  // G5 lag 2: er fladens gemte revision hentet? Uden flaget ville et gem
  // kunne sende brugerens første træk afsted FØR den gemte værdi er læst, og
  // dermed overskrive historikken med fladens medfødte tal.
  const [revisionHentet, setRevisionHentet] = useState(false)
  const [gemtRevision, setGemtRevision] = useState<number | null>(null)
  // Grundlaget for det næste gem: den revision brugeren redigerede oven på.
  // En ref og ikke state — gemmet ligger i en 600 ms-debounce, og en closure
  // ville sende det grundlag der gjaldt da håndtaget blev grebet, ikke det der
  // gælder når POST'en faktisk går.
  const gemtRevisionRef = useRef<number | null>(null)
  // Sat når serveren afviser et gem fordi grundlaget er forældet. Fladen
  // beholder sin lokale state, men brugeren skal kunne SE at den ikke blev
  // gemt — ellers ser et tabt gem ud som et gemt gem.
  const [revisionsKonflikt, setRevisionsKonflikt] = useState(false)
  // `gemtRevision` vises som et lille mærke: en flade der gemmer sig selv skal
  // kunne ses at have gjort det, ellers er historikken usynlig for brugeren.
  // Gemmet er debounced: en slider der trækkes hen over 40 trin ville ellers
  // give 40 POSTs og 40 revisioner af samme flade. 600 ms er længe nok til at
  // brugeren har sluppet håndtaget, og kort nok til at det føles gemt.
  const gemTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const gemSeneste = useRef<Record<string, number | string | boolean>>({})
  // Fladens bind-navne — grundlaget for både hentning og gem. `null` betyder
  // «denne fladetype har ingen lokal state», og så rører vi hverken netværk
  // eller historik.
  const revisionsBinds = (() => {
    if (spec.type === 'control' || spec.type === 'form' || spec.type === 'scene') {
      const navne = spec.fields.filter((f) => 'bind' in f && f.bind).map((f) => String((f as { bind: string }).bind))
      return navne.length ? navne.sort().join(',') : null
    }
    return null
  })()
  // Hent den gemte revision ÉN gang pr. flade. Uden `revisionHentet` ville
  // effekten køre igen ved hvert træk og overskrive brugerens state med den
  // gemte værdi midt i en interaktion.
  useEffect(() => {
    if (!apiConfig || !revisionsBinds || revisionHentet) return
    let afbrudt = false
    void (async () => {
      const fundet = await hentFladeRevision(apiConfig, spec.type, revisionsBinds, {
        identitet: { sessionId: pSes, beskedId: pBes, instans: pIns },
      })
      if (afbrudt) return
      if (fundet) {
        // Kun felter fladen faktisk har: en gammel revision kan mangle et
        // bind der er kommet til siden, og et ukendt bind ville gøre
        // `kontrolVaerdier` til en blanding af to flade-versioner.
        const kendte = new Set(revisionsBinds.split(','))
        const brugbar: Record<string, number | string | boolean> = {}
        for (const [k, v] of Object.entries(fundet.state)) {
          if (kendte.has(k) && (typeof v === 'number' || typeof v === 'string' || typeof v === 'boolean')) {
            brugbar[k] = v
          }
        }
        if (Object.keys(brugbar).length) setKontrolVaerdi((forrige) => ({ ...brugbar, ...forrige }))
        gemtRevisionRef.current = fundet.revision
        setGemtRevision(fundet.revision)
      }
      setRevisionHentet(true)
    })()
    return () => { afbrudt = true }
  }, [apiConfig, revisionsBinds, revisionHentet, spec.type, pSes, pBes, pIns])
  // Gem brugerens ændring. Kaldes fra håndtagets onChange, så fladen gemmer
  // sig selv uden et modelkald — det er hele pointen i G5.
  const gemState = (naeste: Record<string, number | string | boolean>) => {
    if (!apiConfig || !revisionsBinds) return
    // GPT's review 8/12-2026: POST sendte kun de ÆNDREDE nøgler mens GET læste
    // alle. En revision der kun bærer den flyttede slider er en halv flade ved
    // hentning. Vi sender derfor et fuldt øjebliksbillede af alle bind.
    const fuld: Record<string, number | string | boolean> = {}
    for (const navn of revisionsBinds.split(',')) {
      const v = naeste[navn] !== undefined ? naeste[navn] : kontrolVaerdier[navn]
      if (typeof v === 'number' || typeof v === 'string' || typeof v === 'boolean') fuld[navn] = v
    }
    gemSeneste.current = Object.keys(fuld).length ? fuld : naeste
    if (gemTimer.current) clearTimeout(gemTimer.current)
    gemTimer.current = setTimeout(() => {
      void (async () => {
        const gemt = await gemFladeRevision(apiConfig, spec.type, gemSeneste.current, {
          identitet: { sessionId: pSes, beskedId: pBes, instans: pIns },
          // Uden grundlaget kan serveren ikke afvise et gem fra en forældet
          // fane, og den nyeste revision ville blive overskrevet i tavshed.
          expectedBaseRevision: gemtRevisionRef.current,
          onKonflikt: () => setRevisionsKonflikt(true),
        })
        if (gemt) {
          setRevisionsKonflikt(false)
          gemtRevisionRef.current = gemt.revision
          setGemtRevision(gemt.revision)
        }
      })()
    }, 600)
  }
  // Ryd timeren ved unmount: ellers kan et gem fyre efter fladen er væk, og
  // en sen tilbagevenden ville skrive en revision ingen har set.
  useEffect(() => () => {
    if (gemTimer.current) clearTimeout(gemTimer.current)
  }, [])
  // Rollback-handtaget. En rollback sker i værktøjslinjen, men state og
  // debounce bor her. Uden denne registrering ville fladen blive staaende paa
  // de gamle tal mens historikken fik en ny revision — og den ventende
  // debounce ville gemme de gamle tal oven paa rollback-revisionen.
  const rollbackRef = useContext(FladeRollbackContext)
  useEffect(() => {
    if (!rollbackRef) return
    rollbackRef.current = (state, revision) => {
      if (gemTimer.current) { clearTimeout(gemTimer.current); gemTimer.current = null }
      gemSeneste.current = {}
      gemtRevisionRef.current = revision
      setGemtRevision(revision)
      setRevisionsKonflikt(false)
      setKontrolVaerdi((forrige) => ({ ...forrige, ...state }))
    }
    return () => { rollbackRef.current = null }
  }, [rollbackRef])
  // Sortering for `table` (14/11-2026). Også en hook, og af samme grund som
  // ovenfor: den står før alle betingede returns, så rækkefølgen er konstant.
  // Sorteringen er LOKAL — den rører ikke data og sender intet afsted.
  const [sortering, setSortering] = useState<{ kolonne: number; retning: 1 | -1 } | null>(null)
  // Fanevalg for `tabs` (14/11-2026). Samme krav som ovenfor: hooken står før
  // alle betingede returns, så rækkefølgen er konstant uanset fladetype.
  const [valgtFane, setValgtFane] = useState(0)
  // Udfaldet af den seneste handling fladen selv satte i gang (14/11-2026).
  // Også en hook, og af samme grund: den står før alle betingede returns.
  // `null` = ingen handling forsøgt endnu, hvilket er forskelligt fra
  // «forsøgt og gik galt» — fladen skal ikke bebrejde nogen noget den ikke har
  // prøvet.
  const [handlingUdfald, setHandlingUdfald] = useState<FladeUdfald | null>(null)
  const [toolUdfald, setToolUdfald] = useState<DeferredToolUdfald | null>(null)
  const [toolResultat, setToolResultat] = useState<unknown>(null)
  const [toolRevision, setToolRevision] = useState(0)
  const [toolKoerer, setToolKoerer] = useState(false)
  if (spec.type === 'box') return <section className="native-rich native-box" aria-label={spec.title || 'Samling'}>
    <Heading title={spec.title} />
    <div className={`native-box-boern${spec.retning === 'kolonne' ? '' : ` native-box-boern--${spec.retning}`}`}>{spec.children.map((c, i) => <FladeNode key={`${c.type}-${i}`} spec={c} />)}</div>
  </section>
  if (spec.type === 'callout') {
    const Icon = spec.tone === 'success' ? CheckCircle2 : spec.tone === 'warning' ? AlertTriangle : spec.tone === 'danger' ? CircleAlert : Info
    return <aside className={`native-rich native-card native-callout tone-${spec.tone}`} aria-label={spec.title || 'Bemærkning'}>
      <Icon size={20} aria-hidden="true" /><div><Heading title={spec.title} />{spec.body && <p>{spec.body}</p>}</div>
    </aside>
  }
  if (spec.type === 'stats') return <section className="native-rich" aria-label={spec.title || 'Nøgletal'}>
    <Heading title={spec.title} /><dl className="native-stats">{spec.items.map((x, i) => <div key={`${x.label}-${i}`}><dt>{x.label}</dt><dd>{x.value}</dd>{x.detail && <small>{x.detail}</small>}</div>)}</dl>
  </section>
  if (spec.type === 'timeline') return <section className="native-rich" aria-label={spec.title || 'Tidslinje'}>
    <Heading title={spec.title} /><ol className="native-timeline">{spec.items.map((x, i) => <li className={`status-${x.status}`} key={`${x.title}-${i}`}><span className="native-timeline-dot" aria-hidden="true" /><div>{x.time && <time>{x.time}</time>}<strong>{x.title}</strong>{x.detail && <p>{x.detail}</p>}</div></li>)}</ol>
  </section>
  if (spec.type === 'comparison') return <section className="native-rich" aria-label={spec.title || 'Sammenligning'}>
    <Heading title={spec.title} /><div className="native-comparison-scroll"><table className="native-comparison"><thead><tr><th scope="col">Punkt</th>{spec.columns.map((x) => <th scope="col" key={x}>{x}</th>)}</tr></thead><tbody>{spec.rows.map((r, i) => <tr key={`${r.label}-${i}`}><th scope="row">{r.label}</th>{r.values.map((v, j) => <td key={j}>{v}</td>)}</tr>)}</tbody></table></div>
  </section>
  if (spec.type === 'choices') {
    // (14/11-2026) To tilstande, og forskellen er hele pointen:
    //
    // * CHAT MODE (`kontrolTilladt`): knappen er ALDRIG død. En flade der ser
    //   handlingsdygtig ud men har en tom indgangsbetingelse er den fejlform
    //   Bjørn kalder teater — så her forsøger den, og siger ærligt hvad der
    //   skete hvis det ikke gik. `delivered` viser intet: en tavs succes er
    //   korrekt, for turen fortsætter af sig selv i tråden.
    // * CODE MODE: uændret. Uden provider er knappen deaktiveret, som før.
    //   Maskinrummet skal ikke ændre adfærd fordi samtalen fik et udfald.
    const tryk = (prompt: string) => {
      // Uden modtager er knappen stadig trykbar i chat mode — så den må ikke
      // tie. Den gamle gren (`if (!send) return`) gjorde præcis det.
      let ud: FladeUdfald
      try {
        ud = normalisérUdfald(send?.(`[fra valgkort] ${prompt}`))
      } catch (e) {
        ud = { status: 'failed', kode: 'tool_failed', besked: String((e as Error)?.message || e), retryable: true }
      }
      setHandlingUdfald(ud.status === 'failed' ? ud : null)
    }
    const fejlTekst = handlingUdfald ? beskrivUdfald(handlingUdfald) : ''
    return <section className="native-rich native-card" aria-label={spec.title || 'Valgmuligheder'}>
      <Heading title={spec.title} />
      <div className="native-choices">{spec.options.map((x, i) => <button
        type="button"
        key={`${x.label}-${i}`}
        disabled={!kontrolTilladt && !send}
        onClick={() => tryk(x.prompt)}
      >{x.label}</button>)}</div>
      {fejlTekst && <p className="native-handling-fejl" role="note">{fejlTekst}</p>}
    </section>
  }
  if (spec.type === 'tool') {
    if (!kontrolTilladt) return null
    const kør = async () => {
      if (!deferred || toolKoerer) return
      setToolKoerer(true)
      const udfald = await deferred.run({
        address: {
          accountId: deferred.accountId,
          conversationId: deferred.conversationId,
          sourceMessageId: deferred.sourceMessageId,
          widgetInstanceId,
          contentRevision: toolRevision,
        },
        tool: spec.tool,
        arguments: spec.arguments,
      })
      setToolUdfald(udfald)
      if (udfald.status === 'delivered') {
        setToolResultat(udfald.result)
        setToolRevision(udfald.address.contentRevision)
      }
      setToolKoerer(false)
    }
    const fejl = toolUdfald?.status === 'failed' ? beskrivUdfald(toolUdfald) : ''
    return <section className="native-rich native-card native-tool" aria-label={spec.title || spec.label}>
      <Heading title={spec.title} />
      <button type="button" disabled={toolKoerer || !deferred} onClick={() => void kør()}>
        {toolKoerer ? 'Arbejder…' : spec.label}
      </button>
      {toolResultat !== null && <pre data-content-revision={toolRevision}>{JSON.stringify(toolResultat, null, 2)}</pre>}
      {fejl && <p className="native-handling-fejl" role="note">{fejl}</p>}
      {toolUdfald?.status === 'failed' && toolUdfald.retryable
        && <button type="button" onClick={() => void kør()}>Prøv igen</button>}
    </section>
  }
  if (spec.type === 'control') {
    // Gaten: code mode må ikke se den. Default er falsk (se
    // `FladeKontrolContext`), så kun chat-visningen sætter flaget.
    if (!kontrolTilladt) return null
    // Sliderens værdi: lokal state først, ellers den værdi fladen kom med.
    // Der er ingen `useEffect` der synkroniserer — state ER sandheden så snart
    // brugeren har rørt håndtaget, og ellers er den medfødte værdi.
    const aktuel = (bind: string, fallback: number): number => {
      // `kontrolVaerdier` bærer nu også tekst og bool (for `form`). Uden
      // typetjekket ville en `select`-værdi kunne lande i en slider.
      const v = kontrolVaerdier[bind]
      return typeof v === 'number' ? v : fallback
    }
    // `{bind}` og `{udtryk}` i et tekstfelt interpoleres fra felterne. Det er
    // her fladen svarer brugeren uden et modelkald: teksten regnes om ved
    // hvert træk. Siden 14/11-2026 gennem den lukkede evaluator, så
    // `{seats*29}` også virker — og så et ugyldigt udtryk degraderer til sin
    // egen tekst i stedet for at fjerne hele fladen.
    const interpolér = (s: string) => {
      const kontekst: Record<string, unknown> = { ...kontrolVaerdier }
      for (const f of spec.fields) if (f.kind === 'slider') kontekst[f.bind] = aktuel(f.bind, f.value)
      return interpolérUdtryk(s, kontekst).tekst
    }
    return <section className="native-rich native-control" aria-label={spec.title || 'Kontrol'}>
      <Heading title={spec.title} />
      <div className="native-control-felter">
        {spec.fields.map((f, i) => f.kind === 'slider' ? (
          <label className="native-control-slider" key={`${f.bind}-${i}`}>
            <span className="native-control-label">{f.label}</span>
            <input type="range" min={f.min} max={f.max} step={f.step}
              value={aktuel(f.bind, f.value)}
              onChange={(e) => {
                const n = Number(e.currentTarget.value)
                // Samme værn som i parseren: `Number('')` er 0, og en NaN ville
                // gøre håndtaget usynligt uden en fejl nogen steder.
                if (Number.isFinite(n)) {
                  setKontrolVaerdi((forrige) => {
                    const naeste = { ...forrige, [f.bind]: n }
                    gemState(naeste)
                    return naeste
                  })
                }
              }} />
            <output className="native-control-vaerdi">{aktuel(f.bind, f.value)}</output>
          </label>
        ) : <p key={`t-${i}`}>{interpolér(f.text)}</p>)}
      </div>
      {revisionsKonflikt && (
        <p className="native-control-gemt" role="status">
          Ikke gemt — fladen er ændret et andet sted. Dine værdier står stadig her.
        </p>
      )}
      {gemtRevision !== null && !revisionsKonflikt && (
        <p className="native-control-gemt" aria-live="polite">Gemt som revision {gemtRevision}</p>
      )}
    </section>
  }
  if (spec.type === 'html') {
    // (2/12-2026) Dokumentet er pakket af SERVEREN med CSP — vi pakker ikke
    // her. Sandkassen er den samme som widget-vejens: `allow-scripts` UDEN
    // `allow-same-origin`, så iframen har en uigennemsigtig origin og ikke
    // kan nå desks DOM, token eller storage. De to må aldrig stå sammen.
    //
    // Højden kommer fra dokumentet selv via `HOEJDE_SCRIPT` — samme script
    // som widget-vejen bruger, så der ikke findes to kopier der kan drive
    // fra hinanden.
    return <HtmlFlade spec={spec} />
  }
  if (spec.type === 'scene') {
    // (2/12-2026) FRI GEOMETRI — INGEN GATE. Historikken er værd at kende:
    // først sad gaten på hele grenen, og code mode fik en TOM beholder (og
    // efterkontrollen kaldte den «fladen blev tegnet uden synlig tekst»).
    // Så flyttede den ned på slideren, og fladen blev et STILLBILLEDE ved
    // feltets startværdi. Bjørn 2/12-2026: «vis slideren i code mode også —
    // du skal kunne tegne som du gjorde i chat mode». Gaten er derfor væk
    // helt: en scene er en visning med et håndtag, og den er den samme i
    // begge visninger. De to andre interaktive typer (`control`, `form`)
    // har stadig deres gate — den beslutning er ikke taget her.
    // Konteksten er ÉN state for alle fire projektioner — tekst, beregning,
    // farve og placering læser de samme nøgler. Det er pointen: der er ikke
    // et state-lag for formen og et andet for teksten.
    const kontekst: Record<string, unknown> = { ...kontrolVaerdier }
    for (const f of spec.fields) {
      const v = kontrolVaerdier[f.bind]
      kontekst[f.bind] = typeof v === 'number' ? v : f.value
    }
    // DYNAMISK POLITIK (2/12-2026) — én regel, ordret den samme i mobilen:
    //
    //   1. Et udtryk der REGNER, men lander uden for rammen, klemmes ind i
    //      den. Klemningen er IKKE tavs: elementet får `data-justeret`, så
    //      den kan ses i inspektionen og i testen. Uden klemningen ville en
    //      bredde på 200 tegne ud over rammen og skjule resten af fladen.
    //   2. Et udtryk der IKKE kan regnes (division med nul, tom streng,
    //      tekst) tegnes IKKE, og fladen viser én synlig linje om hvorfor.
    //      En form der stiltiende forsvinder er den fejl Bjørn kalder teater.
    //
    // Guarden har allerede afvist det den kunne BEVISE ved byggetid — den
    // sampler hele slidernes rum, ikke kun startværdien. Klemningen er
    // backstoppet for det den ikke kunne bevise.
    type Laest = { vaerdi: number; justeret: boolean; fejl: string }
    const laes = (s: string, lav: number, hoej: number, navn: string, standard: number): Laest => {
      if (!s) return { vaerdi: standard, justeret: false, fejl: '' }
      const r = interpolérUdtryk(s, kontekst)
      // Evaluatoren DEGRADERER selv — fx bliver `10 / (effekt - 100)` til 0 med
      // advarslen «"/" med nul — brugt som 0». Læste jeg kun `tekst`, ville
      // formen blive tegnet med en OPFUNDET værdi, og det er netop den tavse
      // fallback politikken forbyder. En advarsel er derfor en fejl her.
      if (r.advarsler.length) return { vaerdi: standard, justeret: false, fejl: `${navn}: ${r.advarsler[0]}` }
      const n = Number(String(r.tekst).replace(',', '.'))
      if (!Number.isFinite(n)) return { vaerdi: standard, justeret: false, fejl: navn }
      if (n < lav || n > hoej) return { vaerdi: Math.min(hoej, Math.max(lav, n)), justeret: true, fejl: '' }
      return { vaerdi: n, justeret: false, fejl: '' }
    }
    // Elementerne regnes FØR de tegnes, så et fejlet element kan udelades uden
    // at efterlade et hul i rækkefølgen. `i` er den oprindelige indeksværdi og
    // bruges som `key`, så en nabos DOM-node bevarer sin identitet når en
    // anden elements værdi ændrer sig.
    const tegnede: ReactNode[] = []
    const fejlede: string[] = []
    const justerede: string[] = []
    spec.elements.forEach((el, i) => {
      const x = laes(el.x, 0, 100, `x (element ${i + 1})`, 0)
      const y = laes(el.y, 0, 100, `y (element ${i + 1})`, 0)
      const w = laes(el.w, 0, 100, `w (element ${i + 1})`, 0)
      const h = laes(el.h, 0, 100, `h (element ${i + 1})`, 0)
      const r = laes(el.r, 0, 100, `r (element ${i + 1})`, 0)
      const hue = laes(el.hue, 0, 360, `hue (element ${i + 1})`, 210)
      const op = laes(el.opacity, 0, 1, `opacity (element ${i + 1})`, 1)
      const stroke = el.stroke ? laes(el.stroke, 0.1, 10, `stroke (element ${i + 1})`, 0.8) : null
      const rot = el.rotation ? laes(el.rotation, -360, 360, `rotation (element ${i + 1})`, 0) : null
      const skala = el.scale ? laes(el.scale, 0.1, 4, `scale (element ${i + 1})`, 1) : null
      const punkter = el.kind === 'polygon'
        ? el.points.map(([px, py], j) => [
            laes(px, 0, 100, `points[${j}].x (element ${i + 1})`, 0),
            laes(py, 0, 100, `points[${j}].y (element ${i + 1})`, 0),
          ])
        : []
      const fejl = [x, y, w, h, r, hue, op, stroke, rot, skala, ...punkter.flat()]
        .map((t) => t?.fejl).filter((f): f is string => Boolean(f))
      if (fejl.length) { fejlede.push(...fejl); return }
      const justeret = ([
        ['x', x], ['y', y], ['w', w], ['h', h], ['r', r], ['hue', hue], ['opacity', op],
        ['stroke', stroke], ['rotation', rot], ['scale', skala],
        ...punkter.flat().map((t, k) => [`points[${k >> 1}].${k % 2 ? 'y' : 'x'}`, t]),
      ] as Array<[string, Laest | null]>).filter(([, t]) => t?.justeret).map(([navn]) => navn).join(' ')
      if (justeret) justerede.push(`element ${i + 1}: ${justeret}`)
      const farve = `hsl(${Math.round(hue.vaerdi)}, 70%, 55%)`
      const opac = op.vaerdi
      // Streg/fyld: uden `stroke` og med fyld er et element tegnet præcis som
      // før. `fill: none` er en kontur og får altid en streg (default 0.8), så
      // den aldrig bliver usynlig.
      const fyldFarve = el.fill === 'none' ? 'none' : farve
      const kontur = el.stroke || el.fill === 'none'
        ? { stroke: farve, strokeWidth: stroke ? stroke.vaerdi : 0.8 }
        : {}
      // Rotation/skala om elementets centrum (rect/line: midten af boksen,
      // polygon: gennemsnit af punkterne, circle/text: (x, y)).
      let cx = x.vaerdi
      let cy = y.vaerdi
      if (el.kind === 'rect' || el.kind === 'line') { cx += w.vaerdi / 2; cy += h.vaerdi / 2 }
      if (el.kind === 'polygon') {
        cx = punkter.reduce((s, p) => s + p[0]!.vaerdi, 0) / punkter.length
        cy = punkter.reduce((s, p) => s + p[1]!.vaerdi, 0) / punkter.length
      }
      const transform = rot || skala
        ? `translate(${cx} ${cy}) rotate(${rot ? rot.vaerdi : 0}) scale(${skala ? skala.vaerdi : 1}) translate(${-cx} ${-cy})`
        : undefined
      if (el.kind === 'polygon') {
        tegnede.push(<polygon key={i} points={punkter.map((p) => `${p[0]!.vaerdi},${p[1]!.vaerdi}`).join(' ')}
          fill={fyldFarve} opacity={opac} data-justeret={justeret || undefined} {...kontur} transform={transform} />)
        return
      }
      if (el.kind === 'rect') {
        tegnede.push(<rect key={i} x={x.vaerdi} y={y.vaerdi} width={w.vaerdi} height={h.vaerdi}
          rx={1} fill={fyldFarve} opacity={opac} data-justeret={justeret || undefined} {...kontur} transform={transform} />)
        return
      }
      if (el.kind === 'circle') {
        tegnede.push(<circle key={i} cx={x.vaerdi} cy={y.vaerdi} r={r.vaerdi}
          fill={fyldFarve} opacity={opac} data-justeret={justeret || undefined} {...kontur} transform={transform} />)
        return
      }
      if (el.kind === 'line') {
        tegnede.push(<line key={i} x1={x.vaerdi} y1={y.vaerdi} x2={x.vaerdi + w.vaerdi}
          y2={y.vaerdi + h.vaerdi} stroke={farve} strokeWidth={stroke ? stroke.vaerdi : 0.8} strokeLinecap="round"
          opacity={opac} data-justeret={justeret || undefined} transform={transform} />)
        return
      }
      tegnede.push(<text key={i} x={x.vaerdi} y={y.vaerdi} fill={farve}
        fontSize={Math.max(2.5, Math.min(7, r.vaerdi || 4))} opacity={opac}
        data-justeret={justeret || undefined} transform={transform}>
        {interpolérUdtryk(el.label, kontekst).tekst}
      </text>)
    })
    return <section className="native-rich native-scene" aria-label={spec.title || 'Scene'}>
      <Heading title={spec.title} />
      {/* Kun håndtaget er interaktivt; geometrien er en visning og tegnes
          også i code mode. */}
      <div className="native-control-felter">
        {spec.fields.map((f, i) => {
          const v = kontrolVaerdier[f.bind]
          const aktuelVaerdi = typeof v === 'number' ? v : f.value
          return (
            <label className="native-control-slider" key={`${f.bind}-${i}`}>
              <span className="native-control-label">{f.label}</span>
              <input type="range" min={f.min} max={f.max} step={f.step}
                value={aktuelVaerdi}
                onChange={(e) => {
                  const n = Number(e.currentTarget.value)
                  if (Number.isFinite(n)) {
                    setKontrolVaerdi((forrige) => {
                      const naeste = { ...forrige, [f.bind]: n }
                      gemState(naeste)
                      return naeste
                    })
                  }
                }} />
              <output className="native-control-vaerdi">{aktuelVaerdi}</output>
            </label>
          )
        })}
      </div>
      <svg className="native-scene-flade" viewBox="0 0 100 100" role="img"
        aria-label={spec.title || 'Fri geometri'} preserveAspectRatio="xMidYMid meet">
        {tegnede}
      </svg>
      {fejlede.length > 0 && <p className="native-scene-fejl" role="note">
        {fejlede.length === 1
          ? `Et element kan ikke beregnes ved denne værdi: ${fejlede[0]}`
          : `${fejlede.length} elementer kan ikke beregnes ved denne værdi: ${fejlede.join(', ')}`}
      </p>}
      {justerede.length > 0 && <p className="native-scene-fejl" role="note">
        {`Klemt til rammen: ${justerede.join(' · ')}`}
      </p>}
    </section>
  }
  if (spec.type === 'keyvalue') return <section className="native-rich" aria-label={spec.title || 'Fakta'}>
    <Heading title={spec.title} /><dl className="native-keyvalue">{spec.items.map((x, i) => <div key={`${x.key}-${i}`}><dt>{x.key}</dt><dd>{x.value}{x.detail && <small>{x.detail}</small>}</dd></div>)}</dl>
  </section>
  if (spec.type === 'progress') return <section className="native-rich" aria-label={spec.title || 'Status'}>
    <Heading title={spec.title} /><div className="native-progress">{spec.items.map((x, i) => {
      // Klemt til 0–100: en værdi over `max` ville give en bjælke der løb ud
      // over rammen, og en negativ en bjælke der pegede baglæns.
      const pct = Math.max(0, Math.min(100, (x.value / x.max) * 100))
      return <div className="native-progress-post" key={`${x.label}-${i}`}>
        <div className="native-progress-hoved"><span>{x.label}</span><output>{x.value} / {x.max}</output></div>
        <div className="native-progress-bjaelke" role="progressbar" aria-label={x.label}
          aria-valuenow={x.value} aria-valuemin={0} aria-valuemax={x.max}>
          <span style={{ width: `${pct}%` }} />
        </div>
        {x.detail && <small>{x.detail}</small>}
      </div>
    })}</div>
  </section>
  if (spec.type === 'quote') return <blockquote className="native-rich native-quote" aria-label={spec.title || 'Citat'}>
    <Heading title={spec.title} /><p>{spec.text}</p>
    {spec.source && (spec.href
      ? <cite><button type="button" onClick={() => openExternalUrl(spec.href)}>{spec.source}</button></cite>
      : <cite>{spec.source}</cite>)}
  </blockquote>
  if (spec.type === 'code') return <section className="native-rich native-code" aria-label={spec.title || 'Kode'}>
    {(spec.title || spec.path) && <div className="native-code-hoved">
      <Heading title={spec.title} />{spec.path && <code className="native-code-sti">{spec.path}</code>}
    </div>}
    <pre className="native-code-blok">{spec.code.split('\n').map((l, i) => <span className="native-code-linje" key={i}>
      <span className="native-code-nr" aria-hidden="true">{spec.start + i}</span>
      <span className="native-code-tekst">{l || ' '}</span>
    </span>)}</pre>
  </section>
  if (spec.type === 'tabs') {
    // `Math.min` fordi antallet af faner kan ændre sig mellem to flader i samme
    // samtale: uden klemningen ville et gemt indeks pege ud i tomrummet og
    // fladen ville rendere ingenting — uden fejl.
    const idx = Math.min(valgtFane, spec.tabs.length - 1)
    const aktiv = spec.tabs[idx]
    // Parser og guard kræver mindst to faner, så grenen er i praksis uopnåelig.
    // Den står her fordi `noUncheckedIndexedAccess` ellers gør opslaget
    // «muligvis undefined» — og et typetjek er billigere end en tom flade.
    if (!aktiv) return null
    return <section className="native-rich native-tabs" aria-label={spec.title || 'Faner'}>
      <Heading title={spec.title} />
      <div className="native-tabs-liste" role="tablist">
        {spec.tabs.map((t, i) => <button type="button" role="tab" key={`${t.label}-${i}`}
          aria-selected={i === idx} className={i === idx ? 'native-tab aktiv' : 'native-tab'}
          onClick={() => setValgtFane(i)}>{t.label}</button>)}
      </div>
      <div className="native-tabs-indhold" role="tabpanel">
        {aktiv.children.map((c, i) => <FladeNode key={`${c.type}-${i}`} spec={c} />)}
      </div>
    </section>
  }
  if (spec.type === 'table') {
    // Sorteringen er LOKAL (14/11-2026): et klik på en kolonne ændrer kun
    // rækkefølgen i denne visning. Det er hele forskellen til en GFM-tabel, og
    // det koster nul modelkald.
    const raekker = sortering
      ? [...spec.rows].sort((a, b) => {
        const x = a[sortering.kolonne] ?? ''
        const y = b[sortering.kolonne] ?? ''
        // Tal sorteres som tal, ikke som tekst: ellers ville «10» komme før «9».
        const nx = Number(x.replace(',', '.'))
        const ny = Number(y.replace(',', '.'))
        const beggeTal = x.trim() !== '' && y.trim() !== ''
          && Number.isFinite(nx) && Number.isFinite(ny)
        const cmp = beggeTal ? nx - ny : x.localeCompare(y, 'da')
        return cmp * sortering.retning
      })
      : spec.rows
    return <section className="native-rich native-table" aria-label={spec.title || 'Tabel'}>
      <Heading title={spec.title} />
      <div className="native-table-ramme">
        <table>
          <thead><tr>{spec.columns.map((k, i) => <th key={`${k}-${i}`} scope="col">
            <button type="button" className="native-table-sorter"
              onClick={() => setSortering((forrige) => forrige?.kolonne === i
                ? { kolonne: i, retning: forrige.retning === 1 ? -1 : 1 }
                : { kolonne: i, retning: 1 })}>
              {k}{sortering?.kolonne === i && <span aria-hidden="true">{sortering.retning === 1 ? ' ▲' : ' ▼'}</span>}
            </button>
          </th>)}</tr></thead>
          <tbody>{raekker.map((r, i) => <tr key={i}>
            {r.map((c, j) => <td key={j}>{c}</td>)}
          </tr>)}</tbody>
        </table>
      </div>
    </section>
  }
  if (spec.type === 'chart') {
    // Inline SVG, ingen værktøjskald. Aksen og etiketterne regnes fra SAMME
    // geometri som søjlerne (9/12-2026): før lå kategorierne i en separat
    // flex-række med `space-between`, så de aldrig kunne flugte med
    // søjlepositionerne. Nu tegnes de inde i SVG'en på kategoriens centrum.
    const alle = spec.series.flatMap((s) => s.values)
    const dataMin = Math.min(...alle)
    const dataMaks = Math.max(...alle)
    // Søjler skal måles fra nul, ellers lyver højden om forholdet. Linjer
    // må gerne bruge data-spændet, så små udsving stadig er synlige.
    const nul = spec.kind === 'bar' ? Math.min(0, dataMin) : dataMin
    const top = spec.kind === 'bar' ? Math.max(0, dataMaks) : dataMaks
    const spaend = top - nul || 1
    const B = 360, H = 176, L = 40, R = 10, T = 12, Bm = 24
    const plotW = B - L - R
    const plotH = H - T - Bm
    const antal = Math.max(...spec.series.map((s) => s.values.length))
    const kategoriB = plotW / Math.max(1, antal)
    const perSerie = kategoriB / spec.series.length
    const px = (i: number) => antal <= 1 ? L + plotW / 2 : L + (i / (antal - 1)) * plotW
    const py = (v: number) => T + plotH - ((v - nul) / spaend) * plotH
    const xCenter = (i: number) => L + (i + 0.5) * kategoriB
    const fmt = (v: number): string => {
      if (Math.abs(v) >= 1000) return `${Math.round(v / 100) / 10}k`
      if (Number.isInteger(v)) return String(v)
      return String(Math.round(v * 10) / 10)
    }
    // Fire hjælpelinjer inkl. bund — nok til at aflæse, ikke så mange at de
    // konkurrerer med data.
    const gitter = [0, 0.25, 0.5, 0.75, 1].map((f) => nul + f * spaend)
    return <section className="native-rich native-chart" aria-label={spec.title || 'Graf'}>
      <Heading title={spec.title} />
      <svg viewBox={`0 0 ${B} ${H}`} className="native-chart-svg" role="img"
        aria-label={`${spec.kind === 'bar' ? 'Søjler' : 'Linje'}: ${spec.series.map((s) => s.name).join(', ')}`}>
        {gitter.map((v, gi) => {
          const y = py(v)
          return <g key={`g${gi}`}>
            <line x1={L} y1={y} x2={B - R} y2={y} className="native-chart-gitter" />
            <text x={L - 6} y={y + 3.5} className="native-chart-akse-tekst" textAnchor="end">{fmt(v)}</text>
          </g>
        })}
        <line x1={L} y1={H - Bm} x2={B - R} y2={H - Bm} className="native-chart-akse" />
        {spec.series.map((s, si) => s.values.length < 2 ? null : spec.kind === 'bar'
          ? s.values.map((v, i) => <rect key={`${si}-${i}`} className={`native-chart-soejle native-chart-serie-${si}`}
              x={xCenter(i) - (perSerie * spec.series.length) / 2 + si * perSerie + perSerie * 0.1}
              y={py(Math.max(nul, v))} width={Math.max(1, perSerie * 0.8)}
              height={Math.max(0, Math.abs(py(v) - py(nul)))}>
              <title>{`${s.name || `Serie ${si + 1}`}: ${v}${spec.labels[i] ? ` (${spec.labels[i]})` : ''}`}</title>
            </rect>
          )
          : <g key={si}>
              <polyline className={`native-chart-linje native-chart-serie-${si}`} fill="none"
                points={s.values.map((v, i) => `${px(i)},${py(v)}`).join(' ')} />
              {s.values.map((v, i) => <circle key={i} cx={px(i)} cy={py(v)} r={2.4}
                className={`native-chart-punkt native-chart-serie-${si}`}>
                <title>{`${s.name || `Serie ${si + 1}`}: ${v}${spec.labels[i] ? ` (${spec.labels[i]})` : ''}`}</title>
              </circle>)}
            </g>
        )}
        {spec.labels.slice(0, 8).map((l, i) => antal <= 8 || i % Math.ceil(antal / 8) === 0
          ? <text key={`x${i}`} x={spec.kind === 'bar' ? xCenter(i) : px(i)} y={H - 7}
              className="native-chart-akse-tekst" textAnchor="middle">{l}</text>
          : null)}
      </svg>
      <div className="native-chart-forklaring">
        {spec.series.map((s, i) => <span key={`${s.name}-${i}`} className={`native-chart-noegle native-chart-serie-${i}`}>
          {s.name || `Serie ${i + 1}`}
        </span>)}
      </div>
    </section>
  }
  if (spec.type === 'form') {
    // Samme gate som `control`: code mode må ikke se den.
    if (!kontrolTilladt) return null
    const talV = (bind: string, fallback: number): number => {
      const v = kontrolVaerdier[bind]
      return typeof v === 'number' ? v : fallback
    }
    const tekstV = (bind: string, fallback: string): string => {
      const v = kontrolVaerdier[bind]
      return typeof v === 'string' ? v : fallback
    }
    const boolV = (bind: string, fallback: boolean): boolean => {
      const v = kontrolVaerdier[bind]
      return typeof v === 'boolean' ? v : fallback
    }
    // Alle felt-typer i konteksten — ikke kun sliderne. `form` har tekst,
    // select og toggle, og et udtryk som `{enheder * pris}` må ikke se en
    // tekst-værdi som 0 fordi den ikke blev lagt ind.
    const interpolér = (s: string) => {
      const kontekst: Record<string, unknown> = { ...kontrolVaerdier }
      for (const f of spec.fields) {
        if (f.kind === 'text') continue
        if (f.kind === 'slider') kontekst[f.bind] = talV(f.bind, f.value)
        else if (f.kind === 'select') kontekst[f.bind] = tekstV(f.bind, f.value)
        else kontekst[f.bind] = boolV(f.bind, f.value)
      }
      return interpolérUdtryk(s, kontekst).tekst
    }
    return <section className="native-rich native-form" aria-label={spec.title || 'Formular'}>
      <Heading title={spec.title} />
      <div className="native-control-felter">
        {spec.fields.map((f, i) => {
          if (f.kind === 'text') return <p key={`t-${i}`}>{interpolér(f.text)}</p>
          if (f.kind === 'slider') return <label className="native-control-slider" key={`${f.bind}-${i}`}>
            <span className="native-control-label">{f.label}</span>
            <input type="range" min={f.min} max={f.max} step={f.step}
              value={talV(f.bind, f.value)}
              onChange={(e) => {
                const n = Number(e.currentTarget.value)
                if (Number.isFinite(n)) setKontrolVaerdi((forrige) => ({ ...forrige, [f.bind]: n }))
              }} />
            <output className="native-control-vaerdi">{talV(f.bind, f.value)}</output>
          </label>
          if (f.kind === 'select') return <label className="native-form-select" key={`${f.bind}-${i}`}>
            <span className="native-control-label">{f.label}</span>
            <select value={tekstV(f.bind, f.value)}
              onChange={(e) => {
                // `currentTarget` nulstilles når handleren returnerer. Læses den
                // inde i opdateringsfunktionen — som kører under render, bagefter —
                // er den `null`, og React kaster «Cannot read properties of null».
                const v = e.currentTarget.value
                setKontrolVaerdi((forrige) => {
                  const naeste = { ...forrige, [f.bind]: v }
                  gemState(naeste)
                  return naeste
                })
              }}>
              {f.options.map((o) => <option key={o} value={o}>{o}</option>)}
            </select>
          </label>
          return <label className="native-form-toggle" key={`${f.bind}-${i}`}>
            <input type="checkbox" checked={boolV(f.bind, f.value)}
              onChange={(e) => {
                // Samme fælde som select: værdien skal ud af eventet FØR state-kaldet.
                const v = e.currentTarget.checked
                setKontrolVaerdi((forrige) => {
                  const naeste = { ...forrige, [f.bind]: v }
                  gemState(naeste)
                  return naeste
                })
              }} />
            <span>{f.label}</span>
          </label>
        })}
      </div>
      {revisionsKonflikt && (
        <p className="native-control-gemt" role="status">
          Ikke gemt — fladen er ændret et andet sted. Dine værdier står stadig her.
        </p>
      )}
      {gemtRevision !== null && !revisionsKonflikt && (
        <p className="native-control-gemt" aria-live="polite">Gemt som revision {gemtRevision}</p>
      )}
    </section>
  }
  if (spec.type === 'tree') {
    return <section className="native-rich native-tree" aria-label={spec.title || 'Struktur'}>
      <Heading title={spec.title} />
      <ul className="native-tree-liste">
        {spec.items.map((x, i) => <li key={`${x.name}-${i}`} className={`native-tree-item native-tree-${x.kind}`}
          style={{ paddingLeft: `${x.depth * 16}px` }}>
          <span className="native-tree-navn">{x.name}</span>
          {x.note && <small className="native-tree-note">{x.note}</small>}
        </li>)}
      </ul>
    </section>
  }
  if (spec.type === 'diff') {
    return <section className="native-rich" aria-label={spec.title || 'Ændring'}>
      <Heading title={spec.title} />
      <DiffView oldText={spec.old} newText={spec.new} filename={spec.path} />
    </section>
  }
  if (spec.type === 'leverance-status') {
    // Ikon OG tekst pr. tilstand. Farve alene er ikke en etiket — den forsvinder
    // for en farveblind læser og i en kopi af skærmbilledet.
    return <section className="native-rich" aria-label={spec.title || 'Leverance'}>
      <Heading title={spec.title} />
      <ul className="native-leverance">
        {spec.items.map((x, i) => (
          <li key={`${x.label}-${i}`} className={`native-leverance-post er-${x.status}`}>
            <span className="native-leverance-status">
              {x.status === 'leveret' ? <CheckCircle2 size={14} aria-hidden="true" />
                : x.status === 'blokeret' ? <AlertTriangle size={14} aria-hidden="true" />
                : x.status === 'igang' ? <CircleAlert size={14} aria-hidden="true" />
                : <Info size={14} aria-hidden="true" />}
              {LEVERANCE_ETIKET[x.status]}
            </span>
            <div className="native-leverance-indhold">
              <span className="native-leverance-navn">{x.label}</span>
              {x.bevis && <small className="native-leverance-bevis">{x.bevis}</small>}
            </div>
          </li>
        ))}
      </ul>
    </section>
  }
  const q = spec.latitude !== undefined && spec.longitude !== undefined ? `${spec.latitude},${spec.longitude}` : spec.address
  const href = `https://www.openstreetmap.org/search?query=${encodeURIComponent(q)}`
  return <section className="native-rich native-card native-location" aria-label={spec.title || 'Lokation'}>
    <MapPin size={22} aria-hidden="true" /><div><Heading title={spec.title} />{spec.address && <p>{spec.address}</p>}<button type="button" onClick={() => openExternalUrl(href)}>Åbn kort</button></div>
  </section>
}
