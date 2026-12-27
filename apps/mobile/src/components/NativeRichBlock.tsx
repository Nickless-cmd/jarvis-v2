import { createContext, useContext, useEffect, useId, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import { Animated, Image, Linking, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native'
import { useFladeAnkomst } from '../lib/fladeAnkomst'
import LottieView from 'lottie-react-native'
import { AlertTriangle, Book, CheckCircle2, CircleAlert, Clock, File, Flag, Folder, Heart, Info, Link, Mail, MapPin, Shield, Star, User, Zap } from 'lucide-react-native'
import Svg, { Circle, G, Line, Polygon, Polyline, Rect as SvgRect, Text as SvgText } from 'react-native-svg'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { WidgetFlade, WidgetPrompt } from './WidgetFlade'
import { beskrivUdfald, normalisérUdfald, type FladeUdfald } from '../lib/fladeHandling'
import { FladeDeferredTurnContext } from '../lib/fladeDeferredTurn'
import type { DeferredToolUdfald } from '../lib/fladeHandling'
import { lineDiff } from '../lib/diff'
import { interpolérUdtryk } from '../lib/udtryk'
import { validerFelt } from '../lib/formValidering'
import { kompilérFlade, type FladeProgram } from '../lib/fladeProgram'
import { fladeStatus, settleKontrol, vaelgVisning } from '../lib/fladeVisning'
import { getRenderAck, subscribeRenderAck } from '../lib/renderAckStore'
import type { ResolvedSource } from '../lib/renderAckSource'
import { logFlade, type FladeUdfald as FladeLogUdfald } from '../lib/fladeLog'
import { hentRenderAck, identitetNoegle, type FladeIdentitet } from '../lib/renderAck'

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
  | { type: 'control'; title: string; fields: Array<
      | { kind: 'slider'; bind: string; label: string; min: number; max: number; step: number; value: number }
      | { kind: 'text'; text: string }
    > }
  // `scene` (2/12-2026): FRI GEOMETRI — samme kontrakt som desk. Én
  // slider-state driver tekst, beregning, farve og placering samtidigt. De to
  // kopier må ikke drive fra hinanden: ellers ser den samme flade forskellig
  // ud alt efter hvilken app den åbnes i.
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
  // `box` + katalogudvidelsen (14/11-2026). Samme fem typer som desk — og
  // samme krav: hver type SKAL have en gren i `jarvis_ui_guard.py`, ellers
  // erklaerer guarden den doed og fyrer et modelkald for at «rette» den.
  // `html` (2/12-2026): et PAKKET dokument fra serveren — samme bytes som
  // desk faar. Guarden pakker det med CSP, saa klienten skal blot vise det i
  // en WebView. Uden denne gren forsvandt fladen paa telefonen mens den
  // virkede i desk, og det er praecis den slags divergens typen skal forhindre.
  | { type: 'html'; title: string; html: string }
  | { type: 'box'; title: string; children: NativeSpec[]; retning: 'kolonne' | 'raekke' | 'grid' }
  | { type: 'keyvalue'; title: string; items: Array<{ key: string; value: string; detail: string }> }
  | { type: 'progress'; title: string; items: Array<{ label: string; value: number; max: number; detail: string }> }
  | { type: 'quote'; title: string; text: string; source: string; href: string }
  | { type: 'code'; title: string; path: string; language: string; code: string; start: number }
  | { type: 'tabs'; title: string; tabs: Array<{ label: string; children: NativeSpec[] }> }
  // (14/11-2026) Anden boelge — de sidste fem, samme som desk. En type uden
  // guard-gren erklaeres doed og koster et modelkald; en type uden mobil-gren
  // forsvinder paa telefonen mens den virker i desk. Begge dele er fejl.
  | { type: 'table'; title: string; columns: string[]; rows: string[][] }
  | { type: 'chart'; title: string; kind: 'line' | 'bar'; labels: string[]; series: Array<{ name: string; values: number[] }> }
  | { type: 'form'; title: string; fields: Array<
      | { kind: 'slider'; bind: string; label: string; min: number; max: number; step: number; value: number }
      | { kind: 'select'; bind: string; label: string; options: string[]; value: string }
      | { kind: 'toggle'; bind: string; label: string; value: boolean }
      | { kind: 'input'; bind: string; label: string; value: string; placeholder: string; required: boolean; numeric: boolean; email: boolean; pattern: string; minLength: number; maxLength: number }
      | { kind: 'text'; text: string }
    > }
  | { type: 'tree'; title: string; items: Array<{ name: string; kind: 'dir' | 'file'; depth: number; note: string }> }
  | { type: 'diff'; title: string; path: string; old: string; new: string }
  // Katalogets første skabelon (14/11-2026). Samme kontrakt som desk — de to
  // kopier må ikke drive fra hinanden, ellers ser den samme flade forskellig ud
  // alt efter hvilken app den åbnes i.
  | { type: 'leverance-status'; title: string; items: Array<{ label: string; status: 'leveret' | 'igang' | 'blokeret' | 'naeste'; bevis: string }> }
  // Tredje bølge (19/12-2026): gauge · heatmap · board — samme kontrakt som desk.
  | { type: 'gauge'; title: string; items: Array<{ label: string; value: number; max: number; detail: string }> }
  | { type: 'heatmap'; title: string; xLabels: string[]; rows: Array<{ label: string; values: Array<number | null> }> }
  | { type: 'board'; title: string; columns: Array<{ label: string; items: Array<{ title: string; detail: string }> }> }
  // Fjerde bølge (19/12-2026): tjekliste · tabelsøgning · kalendergitter ·
  // netværksgraf · kort med flere punkter — samme kontrakt som desk.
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
  | { type: 'mapview'; title: string; points: Array<{ label: string; latitude: number; longitude: number; address: string }>; route: string[] }
  | { type: 'image'; title: string; src: string; alt: string; caption: string }
  | { type: 'lottie'; title: string; src: string; loop: boolean }
  | { type: 'youtube'; title: string; videoId: string; caption: string }
  | { type: 'carousel'; title: string; items: Array<{ label: string; detail: string; src: string }> }
  | { type: 'icon'; title: string; name: string; label: string }
  | { type: 'badge'; title: string; items: Array<{ label: string; tone: 'info' | 'success' | 'warning' | 'danger' }> }
  | { type: 'list'; title: string; ordered: boolean; items: Array<{ label: string; detail: string }> }
  | { type: 'flashcard'; title: string; front: string; back: string }
  | { type: 'tooltip'; title: string; label: string; text: string }
  | { type: 'popover'; title: string; label: string; body: string }

const text = (v: unknown, max = 500) => typeof v === 'string' ? v.trim().slice(0, max) : ''
const tal = (v: unknown): number | null => typeof v === 'number' && Number.isFinite(v) ? v : null
const list = (v: unknown, max: number): Json[] => Array.isArray(v)
  ? v.filter((x): x is Json => Boolean(x) && typeof x === 'object' && !Array.isArray(x)).slice(0, max)
  : []

/** Lofterne for de typer der baerer boern. Skal matche desk og guarden. */
const BOX_MAX_DYBDE = 3
const BOX_MAX_BOERN = 8
// Anden boelge (14/11-2026). Skal matche `_TABLE_MAX_*` m.fl. i guarden.
const TABLE_MAX_KOLONNER = 12
const TABLE_MAX_RAEKKER = 100
const CHART_MAX_SERIER = 4
const CHART_MAX_PUNKTER = 40
const TREE_MAX_DYBDE = 8
// Tredje boelge (19/12-2026). Skal matche desk og guarden.
const GAUGE_MAX_ITEMS = 4
const HEATMAP_MAX_RAEKKER = 12
const HEATMAP_MAX_KOLONNER = 24
const BOARD_MAX_KOLONNER = 5
const BOARD_MAX_POSTER = 20
// Fjerde boelge (19/12-2026). Skal matche desk og guarden.
const CHECKLIST_MAX_ITEMS = 12
const SEARCHTABLE_MAX_KOLONNER = 12
const SEARCHTABLE_MAX_RAEKKER = 100
const CALENDAR_MAX_MARKS = 31
const NETWORK_MAX_NODER = 12
const NETWORK_MAX_KANTER = 20
const MAP_MAX_PUNKTER = 8
// Femte boelge (19/12-2026). Skal matche `_SPARKLINE_MAX_ITEMS` m.fl. i guarden.
const SPARKLINE_MAX_ITEMS = 6
const SPARKLINE_MAX_PUNKTER = 30
const STATDELTA_MAX_ITEMS = 8
const CITATION_MAX_ITEMS = 12
const IMAGE_MAX_SRC = 2000
const YOUTUBE_ID_RE = /^[A-Za-z0-9_-]{11}$/
const CAROUSEL_MAX_ITEMS = 12
const BADGE_MAX_ITEMS = 8
const LIST_MAX_ITEMS = 24
const FOLLOWUP_MAX_ITEMS = 6
const AGENDA_MAX_ITEMS = 12
const MAPVIEW_MAX_PUNKTER = 8
const MAPVIEW_MAX_RUTE = 8

/** Er beskeden fladen sidder i stadig ved at blive streamet? Sat af `MessageBubble`. */
export const FladeStreamingContext = createContext(false)
/**
 * Render-ACK-attribution: den FULDE identitet for netop denne forekomst af
 * fladen — session, run, blokkens oprindelige strømindeks (fanget før
 * `withoutPauseAsk`/pacering filtrerer visningslisten, se
 * `medOprindeligtIndeks` i lib/renderAck) og fencens span.
 *
 * Bevidst IKKE et opslag på `code`: to identiske fences ville dele opslag,
 * og mount af den anden ville kvittere den førstes tilbud. Udbyderen
 * (boblen) pakker hver forekomst i sin egen provider med dens egen
 * identitet. Null = kan ikke bevises = ingen kvittering.
 */
export const FladeAckContext = createContext<FladeIdentitet | null>(null)
/**
 * En FRISK besked: den gemte besked der netop afløste den levende (eller en der lige er kommet). Dens flader glider ind,
 * selv om beskeden ikke længere streamer — det er HER en flade lander, for den levende række viser den ikke (målt 22/12-2026).
 * Gamle beskeder og genindlæsning animerer ikke. Sat af `MessageBubble`.
 */
export const FladeFriskContext = createContext(false)

/** Compile-laget (DIL lag 3). Mobil manglede delvis-JSON helt: en halv blok faldt til rå kode.
 *  `delvis` er KUN sat mens blokken streames — se `lib/delvisJson.ts`. */
export function parseNativeRichSpec(code: string, delvis = false): NativeSpec | null {
  return parseNativeRichProgram(code, delvis).spec
}

export function parseNativeRichProgram(code: string, delvis = false): { spec: NativeSpec | null; program: FladeProgram | null } {
  const program = kompilérFlade(code, delvis)
  if (!program) return { spec: null, program: null }
  return { spec: parseNode(program.rod, 1), program }
}

// Rekursion (14/11-2026): mobil-parseren var FLAD, saa `box` kunne ikke
// parses her — den faldt til `return null` og forsvandt paa telefonen mens
// den saa rigtig ud i desk. Samme flade, to svar. `depth` baeres nu med, saa
// dybde-graensen kan haandhaeves praecis som i desk.
/** Som `list`, men med det rå indeks: serveren adresserer noder efter det. */
const listMedIndeks = (v: unknown, max: number): Array<[number, Json]> => Array.isArray(v)
  ? v.map((x, i): [number, unknown] => [i, x])
    .filter((p): p is [number, Json] => Boolean(p[1]) && typeof p[1] === 'object' && !Array.isArray(p[1]))
    .slice(0, max)
  : []

function parseNode(raw: unknown, depth: number, sti: Array<string | number> = []): NativeSpec | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  return parseNodeObj(raw as Json, depth, sti)
}

function parseNodeObj(raw: Json, depth: number, sti: Array<string | number> = []): NativeSpec | null {
  const type = text(raw.type, 30); const title = text(raw.title, 120)
  if (type === 'box') {
    if (depth > BOX_MAX_DYBDE) return null
    const children = listMedIndeks(raw.children, BOX_MAX_BOERN)
      .map(([i, x]) => parseNode(x, depth + 1, [...sti, 'children', i]))
      .filter((x): x is NativeSpec => x !== null)
    // `retning` er valgfri: kun `raekke`/`grid` kendes; alt andet = kolonne (gammel adfærd).
    const r = text(raw.retning, 10)
    const retning = r === 'raekke' || r === 'grid' ? r : 'kolonne'
    return children.length ? { type, title, children, retning } : null
  }
  if (type === 'tabs') {
    if (depth > BOX_MAX_DYBDE) return null
    const tabs = listMedIndeks(raw.tabs, 5).map(([f, x]) => ({
      label: text(x.label, 60),
      children: listMedIndeks(x.children, BOX_MAX_BOERN)
        .map(([i, c]) => parseNode(c, depth + 1, [...sti, 'tabs', f, 'children', i]))
        .filter((c): c is NativeSpec => c !== null),
    })).filter((x) => x.label && x.children.length)
    return tabs.length >= 2 ? { type, title, tabs } : null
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
    return { type, title, points, route }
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
    if (!src) return null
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
  if (type === 'callout') {
    const body = text(raw.body, 1200)
    const tone = ['info', 'success', 'warning', 'danger'].includes(String(raw.tone)) ? String(raw.tone) as 'info' | 'success' | 'warning' | 'danger' : 'info'
    return title || body ? { type, tone, title, body } : null
  }
  if (type === 'stats') {
    const items = list(raw.items, 8).map((x) => ({ label: text(x.label, 80), value: text(x.value, 120), detail: text(x.detail, 240) })).filter((x) => x.label && x.value)
    return items.length ? { type, title, items } : null
  }
  if (type === 'timeline') {
    const items = list(raw.items, 12).map((x) => ({ time: text(x.time, 60), title: text(x.title, 120), detail: text(x.detail, 500), status: ['done', 'current', 'next'].includes(String(x.status)) ? x.status as 'done' | 'current' | 'next' : 'next' })).filter((x) => x.title)
    return items.length ? { type, title, items } : null
  }
  if (type === 'comparison') {
    const columns = Array.isArray(raw.columns) ? raw.columns.map((x) => text(x, 80)).filter(Boolean).slice(0, 4) : []
    // 14/11-2026: PAD i stedet for at kassere — samme regel som desk fik
    // 30/10-2026. Mobil kasserede stadig rækker hvis values var kortere end
    // columns, så den samme flade så rigtig ud i desk og død ud på telefonen.
    const rows = list(raw.rows, 12).map((x) => {
      const givne = Array.isArray(x.values) ? x.values.map((v) => text(v, 240)) : []
      return { label: text(x.label, 100), values: Array.from({ length: columns.length }, (_, i) => givne[i] ?? '') }
    }).filter((x) => x.label && x.values.some(Boolean))
    return columns.length >= 2 && rows.length ? { type, title, columns, rows } : null
  }
  if (type === 'choices') {
    const options = list(raw.options, 6).map((x) => ({ label: text(x.label, 100), prompt: text(x.prompt, 1000) })).filter((x) => x.label && x.prompt)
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
      if (min === null || max === null || max <= min) return null
      const step = tal(x.step)
      const raaVaerdi = tal(x.value) ?? min
      return {
        kind: 'slider' as const, bind, label, min, max,
        step: step !== null && step > 0 ? step : 1,
        value: Math.min(max, Math.max(min, raaVaerdi)),
      }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    // Mindst ÉN slider: uden et `bind` er der ingen lokal state.
    return fields.some((f) => f.kind === 'slider') ? { type, title, fields } : null
  }
  if (type === 'table') {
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
    // Ét kanonisk skema (1/12-2026, d1c068858): serien hedder `values`, x-aksen
    // hedder `xLabels`. `points` og `labels` accepteres som aliaser — præcis som
    // i desk (`rich/NativeRichBlock.tsx:296`). Læste denne gren kun `labels`, faldt
    // x-aksen tilbage til 1..n på telefonen mens den var korrekt i desk: samme
    // flade, to svar. Rækkefølgen er den samme i begge kopier.
    const labels = (Array.isArray(raw.xLabels) ? raw.xLabels : Array.isArray(raw.labels) ? raw.labels : [])
      .map((l) => text(l, 40)).slice(0, CHART_MAX_PUNKTER)
    const series = list(raw.series, CHART_MAX_SERIER).map((s) => ({
      name: text(s.name, 60),
      // `points` er aliaset for `values` — samme fald som i desk og i guardens
      // chart-gren (målt 2/12-2026: mobil var den eneste kopi der manglede det).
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
        const raaVaerdi = tal(x.value) ?? min
        return {
          kind: 'slider' as const, bind, label, min, max,
          step: step !== null && step > 0 ? step : 1,
          value: Math.min(max, Math.max(min, raaVaerdi)),
        }
      }
      if (art === 'select') {
        const options = (Array.isArray(x.options) ? x.options : [])
          .map((o) => text(o, 80)).filter(Boolean).slice(0, 12)
        if (options.length < 2) return null
        const val = text(x.value, 80)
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
    return fields.some((f) => f.kind !== 'text') ? { type, title, fields } : null
  }
  if (type === 'scene') {
    // (2/12-2026) Fri geometri — samme kontrakt som desk. Værdierne gemmes som
    // udtryksstrenge og regnes først i render, så slideren flytter formen.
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
    return fields.some((f) => f.kind === 'slider') && elements.length
      ? { type, title, fields, elements }
      : null
  }
  if (type === 'tree') {
    const items = list(raw.items, 60).map((x) => {
      const name = text(x.name, 200)
      if (!name) return null
      const d = tal(x.depth)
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
  if (type === 'fil-diff') {
    // Skabelon-alias (14/11-2026): navnet er genvejen, formen er `diff`s.
    const foer = text(raw.old, 20000)
    const efter = text(raw.new, 20000)
    if (!foer && !efter) return null
    return { type: 'diff', title: text(raw.title, 200), path: text(raw.path, 300), old: foer, new: efter }
  }
  if (type === 'maaling-over-tid') {
    // Alias for `chart`. `points` er aliasets navn for `values`.
    const series = list(raw.series, 4).map((x) => {
      const name = text(x.name, 80)
      const kilde = Array.isArray(x.values) ? x.values : (Array.isArray(x.points) ? x.points : [])
      const values = kilde
        .filter((v): v is number => typeof v === 'number' && Number.isFinite(v))
        .slice(0, CHART_MAX_PUNKTER)
      // Et enkelt punkt tegner ingen udvikling over tid. Derfor følger
      // aliaset guardens mindst-to-regel frem for chartets tidligere tomme prik.
      return values.length >= 2 ? { name, values } : null
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    if (!series.length) return null
    const labels = Array.isArray(raw.xLabels)
      ? raw.xLabels.map((v) => text(v, 40)).slice(0, CHART_MAX_PUNKTER)
      : []
    return { type: 'chart', title: text(raw.title, 200), kind: 'line', labels, series }
  }
  if (type === 'beslutningsvalg') {
    // Alias for `choices`.
    const options = list(raw.options, 6).map((x) => {
      const label = text(x.label, 120)
      if (!label) return null
      return { label, prompt: text(x.prompt, 500) }
    }).filter((x): x is NonNullable<typeof x> => Boolean(x))
    if (!options.length) return null
    return { type: 'choices', title: text(raw.title, 200), options }
  }
  if (type === 'leverance-status') {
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
    // Dokumentet er ALLEREDE pakket af serveren (`widget_dokument.pak` med
    // CSP og doctype). Vi pakker ikke igen her — vi afviser kun det der ikke
    // kan vises, saa en tom eller absurd stor blok ikke giver en tavs ramme.
    const dokument = text(raw.html, 400_000)
    if (!dokument.trim()) return null
    return { type, title, html: dokument }
  }
  return null
}

// Slideren er diskrete trykfelter, ikke en kontinuerlig skyder: pakken
// `@react-native-community/slider` er ikke installeret, og en ny native-
// afhaengighed til ét felt er ikke prisen vaerd. Trinene regnes fra min/max/step.
const trinVaerdier = (f: { min: number; max: number; step: number }): number[] => {
  const antal = Math.floor((f.max - f.min) / f.step) + 1
  const maks = Math.min(antal, 12)
  return Array.from({ length: maks }, (_, i) => Number((f.min + i * f.step).toFixed(4)))
}

function logRenderbeslutning(udfald: FladeLogUdfald, code: string): void {
  logFlade({
    udfald,
    foer: code,
    efter: code,
    blok: code,
    className: 'language-jarvis-ui',
    lang: 'jarvis-ui',
    kode: code,
  })
}

const noAckSubscribe = (): (() => void) => () => undefined
const noAckSnapshot = (): number => 0

export function NativeRichBlock({
  code,
  hostMessageIsStreaming = false,
  fallbackNode = null,
  renderSource,
}: {
  /** Render-ack: fladens adresse i serverens strømblok. Uden den kvitteres intet. */
  renderSource?: ResolvedSource
  code: string
  hostMessageIsStreaming?: boolean
  /** Vises kun når der hverken er en ny eller en sidst virkende flade. */
  fallbackNode?: ReactNode
}) {
  // DIL lag 4: et nyt program der fejler lader det SIDST VIRKENDE stå.
  const { spec: ny, program } = parseNativeRichProgram(code, hostMessageIsStreaming)
  logRenderbeslutning(
    ny ? (hostMessageIsStreaming && program?.trunkeret ? 'native-delvis' : 'native') : 'parse-null',
    code,
  )
  const sidst = useRef<NativeSpec | null>(null)
  if (ny) sidst.current = ny
  const visning = vaelgVisning(ny, sidst.current)
  const isSourceStreaming = hostMessageIsStreaming && (program === null || program.trunkeret)
  const afsluttet = !isSourceStreaming && !hostMessageIsStreaming
  const [afvigelser, setAfvigelser] = useState<string[]>([])
  // S3: efterkontrol af det tolkede resultat når streamen er stoppet (mobil har ingen DOM-tekst).
  useEffect(() => {
    if (!afsluttet || !ny || !program) { setAfvigelser([]); return }
    const fundet = settleKontrol(program, ny).afvigelser
    setAfvigelser(fundet)
    if (fundet.length) logRenderbeslutning('settle-afvigelse', code)
  }, [afsluttet, code]) // eslint-disable-line react-hooks/exhaustive-deps
  const ackIdentitet = useContext(FladeAckContext)
  const ackKoordinator = hentRenderAck()
  // Tilbud kan ankomme efter mount, og en genforbindelse udsteder et nyt
  // tilbud til en flade der stadig står monteret. Abonnementet får effekten
  // nedenfor til at prøve igen ved begge dele i stedet for at tabe
  // kvitteringen tavst.
  const [ackKoordinatorVersion, setAckKoordinatorVersion] = useState(0)
  useEffect(
    () => ackKoordinator?.subscribe(() => setAckKoordinatorVersion((v) => v + 1)),
    [ackKoordinator],
  )
  const ackSendt = useRef('')
  useEffect(() => {
    if (!ackKoordinator || !ackIdentitet) return
    // Nøglen bærer hele identiteten plus forbindelses-epoken: genbruges
    // komponenten til en anden flade (anden session/run/indeks), er det en
    // ny kvittering — og efter en genforbindelse er det nye tilbud også en
    // ny kvittering, mens den gamle forbindelses aldrig gentages.
    const noegle = `${ackKoordinator.forbindelsesEpoke}|${identitetNoegle(ackIdentitet)}`
    if (ackSendt.current === noegle) return
    // Markér først som sendt når koordinatoren faktisk accepterede den.
    // Ellers ville en mount før tilbuddets ankomst spærre for den rigtige
    // kvittering, når tilbuddet lander.
    if (ny && !program?.trunkeret) {
      if (ackKoordinator.mounted(ackIdentitet)) ackSendt.current = noegle
    } else if (!ny && afsluttet) {
      if (ackKoordinator.failed(ackIdentitet)) ackSendt.current = noegle
    }
  }, [ackKoordinator, ackIdentitet, ackKoordinatorVersion, code, ny, program?.trunkeret, afsluttet])
  // Render-ack (som desks NativeRichBlock): `rendered` når fladen er tolket og monteret, `interactive_ready` kun for betjenelige typer og først efter
  // `rendered`, `render_failed` kun når et KOMPLET JSON-dokument ikke kan tolkes. Delvise/ufærdige flader forbliver ukendte.
  const ack = useSyncExternalStore(subscribeRenderAck, getRenderAck)
  const ackVersion = useSyncExternalStore(ack?.subscribe ?? noAckSubscribe, ack?.snapshot ?? noAckSnapshot)
  useEffect(() => {
    if (!ack || !renderSource) return
    if (!ny) {
      try { JSON.parse(code) } catch { return }
      ack.failed(renderSource.blockIndex, renderSource.start, renderSource.end, renderSource.turn)
      return
    }
    if (!program || program.trunkeret || visning.fallback) return
    ack.mounted(renderSource.blockIndex, renderSource.start, renderSource.end, renderSource.turn)
    if (visning.spec?.type === 'control' || visning.spec?.type === 'form' || visning.spec?.type === 'scene') {
      ack.interactive(renderSource.blockIndex, renderSource.start, renderSource.end, renderSource.turn)
    }
  }, [ack, ackVersion, renderSource?.turn, renderSource?.blockIndex, renderSource?.start, renderSource?.end, code, ny, program, visning.fallback]) // eslint-disable-line react-hooks/exhaustive-deps
  const styles = useStyles(makeStyles)
  // Visningstilstande (arkitektur-gab 1, 19/12/2026): inline · fuldskærm.
  // Hooken staar foer den betingede return nedenfor — ellers skifter
  // hook-raekkefoelgen med fladetypen og React kaster ved naeste render.
  const [fuldskaerm, setFuldskaerm] = useState(false)
  // Som desks `.flade-ankomst`: en flade der lander LIVE glider ind (180 ms, 10 px). Hooken står før den betingede return.
  const frisk = useContext(FladeFriskContext)
  const ankomst = useFladeAnkomst(hostMessageIsStreaming || frisk, !!visning.spec, code)
  if (!visning.spec) return <>{fallbackNode}</>
  const status = fladeStatus({ isSourceStreaming, hostMessageIsStreaming, fallback: visning.fallback, afvigelser })
  return (
    <Animated.View style={ankomst} testID="flade-ankomst">
      <FladeNode spec={visning.spec} />
      {status ? <Text style={styles.muted} accessibilityLiveRegion="polite">{status}</Text> : null}
      {!isSourceStreaming ? (
        <Pressable accessibilityRole="button" accessibilityLabel="Vis i fuldskærm"
          onPress={() => setFuldskaerm(true)} style={styles.visKnap}>
          <Text style={styles.muted}>Fuldskærm</Text>
        </Pressable>
      ) : null}
      <Modal visible={fuldskaerm} animationType="slide" onRequestClose={() => setFuldskaerm(false)}>
        <View style={styles.fuldskaermRamme}>
          <Pressable accessibilityRole="button" accessibilityLabel="Luk fuldskærm"
            onPress={() => setFuldskaerm(false)} style={styles.visKnap}>
            <Text style={styles.muted}>Luk</Text>
          </Pressable>
          <ScrollView><FladeNode spec={visning.spec} /></ScrollView>
        </View>
      </Modal>
    </Animated.View>
  )
}

// Fjerde boelge (19/12-2026): tjekliste · soegetabel · kalender · netvaerk · kort.
function TjeklisteFlade({ spec }: { spec: Extract<NativeSpec, { type: 'checklist' }> }) {
  const styles = useStyles(makeStyles)
  const [krydset, setKrydset] = useState<boolean[]>(() => spec.items.map((x) => x.checked))
  return <View accessibilityLabel={spec.title || 'Tjekliste'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    {spec.items.map((x, i) => <Pressable key={`${x.label}-${i}`} accessibilityRole="checkbox"
      accessibilityState={{ checked: krydset[i] ?? false }}
      onPress={() => setKrydset((v) => v.map((b, j) => (j === i ? !b : b)))}
      style={styles.checkPost}>
      <View style={[styles.checkBoks, krydset[i] && styles.checkBoksValgt]}>
        {krydset[i] ? <Text style={styles.checkKryds}>✓</Text> : null}
      </View>
      <Text style={styles.checkTekst}>{x.label}</Text>
    </Pressable>)}
  </View>
}

function SoegetabelFlade({ spec }: { spec: Extract<NativeSpec, { type: 'searchtable' }> }) {
  const styles = useStyles(makeStyles); const theme = useTheme()
  const [soeg, setSoeg] = useState('')
  const q = soeg.trim().toLowerCase()
  const raekker = q ? spec.rows.filter((r) => r.some((c) => c.toLowerCase().includes(q))) : spec.rows
  return <View accessibilityLabel={spec.title || 'Tabel'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <TextInput style={styles.soegeFelt} value={soeg} placeholder="Søg…"
      placeholderTextColor={theme.color.fg3} accessibilityLabel="Søg i tabel"
      onChangeText={setSoeg} />
    <View style={styles.soegeRaekke}>
      {spec.columns.map((c, i) => <Text key={i} style={styles.soegeHoved}>{c}</Text>)}
    </View>
    {raekker.length === 0
      ? <Text style={styles.muted}>{`Ingen rækker matcher «${soeg}»`}</Text>
      : raekker.map((r, ri) => <View key={ri} style={styles.soegeRaekke}>
          {r.map((c, ci) => <Text key={ci} style={styles.soegeCelle}>{c}</Text>)}
        </View>)}
  </View>
}

function KalenderFlade({ spec }: { spec: Extract<NativeSpec, { type: 'calendar' }> }) {
  const styles = useStyles(makeStyles)
  const foerste = new Date(spec.year, spec.month - 1, 1)
  const dage = new Date(spec.year, spec.month, 0).getDate()
  const forskydning = (foerste.getDay() + 6) % 7
  const maerker = new Map(spec.marks.map((m) => [m.day, m.label]))
  const ugedage = ['man', 'tir', 'ons', 'tor', 'fre', 'lør', 'søn']
  return <View accessibilityLabel={spec.title || 'Kalender'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <View style={styles.kalRaekke}>{ugedage.map((u) => <Text key={u} style={styles.kalUgedag}>{u}</Text>)}</View>
    <View style={styles.kalGitter}>
      {Array.from({ length: forskydning }, (_, i) => <View key={`t${i}`} style={styles.kalDag} />)}
      {Array.from({ length: dage }, (_, i) => {
        const dag = i + 1
        const note = maerker.get(dag)
        return <View key={dag} style={[styles.kalDag, note && styles.kalDagMaerket]}>
          <Text style={styles.kalTal}>{dag}</Text>
          {note ? <Text style={styles.kalNote} numberOfLines={2}>{note}</Text> : null}
        </View>
      })}
    </View>
  </View>
}

function NetvaerkFlade({ spec }: { spec: Extract<NativeSpec, { type: 'network' }> }) {
  const styles = useStyles(makeStyles); const theme = useTheme()
  const n = Math.max(1, spec.nodes.length)
  const pos = new Map(spec.nodes.map((node, i) => {
    const vinkel = (2 * Math.PI * i) / n - Math.PI / 2
    return [node.id, { x: 50 + 34 * Math.cos(vinkel), y: 50 + 34 * Math.sin(vinkel) }] as const
  }))
  return <View accessibilityLabel={spec.title || 'Netværk'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <Svg viewBox="0 0 100 100" width={300} height={300}>
      {spec.edges.map((e, i) => {
        const a = pos.get(e.from), b = pos.get(e.to)
        if (!a || !b) return null
        return <Line key={`e${i}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={theme.color.line} strokeWidth={1.5} />
      })}
      {spec.nodes.map((node) => {
        const p = pos.get(node.id)
        if (!p) return null
        return <G key={node.id}>
          <Circle cx={p.x} cy={p.y} r={7} fill={theme.color.bg2} stroke={theme.color.accent} strokeWidth={1.5} />
          <SvgText x={p.x} y={p.y + 2} textAnchor="middle" fill={theme.color.fg1} fontSize="7">{node.label}</SvgText>
        </G>
      })}
    </Svg>
  </View>
}

function KortFlade({ spec }: { spec: Extract<NativeSpec, { type: 'map' }> }) {
  const styles = useStyles(makeStyles)
  return <View accessibilityLabel={spec.title || 'Kort'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    {spec.points.map((p, i) => {
      const q = p.latitude !== undefined && p.longitude !== undefined ? `${p.latitude},${p.longitude}` : p.address
      return <View key={`${p.label}-${i}`} style={styles.kortPunkt}>
        <Text style={styles.strong}>{p.label}</Text>
        {p.address ? <Text style={styles.muted}>{p.address}</Text> : null}
        <Pressable accessibilityRole="link" accessibilityLabel={`Åbn kort: ${p.label}`}
          onPress={() => void Linking.openURL(`https://www.openstreetmap.org/search?query=${encodeURIComponent(q)}`)}>
          <Text style={styles.muted}>Åbn kort</Text>
        </Pressable>
      </View>
    })}
  </View>
}

// Femte boelge (19/12-2026): gnistlinje · tal med retning · tom-tilstand ·
// kilder · naeste skridt · dagsorden · kortvisning med rute.
function GnistlinjeFlade({ spec }: { spec: Extract<NativeSpec, { type: 'sparkline' }> }) {
  const styles = useStyles(makeStyles); const theme = useTheme()
  return <View accessibilityLabel={spec.title || 'Gnistlinje'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    {spec.items.map((x, i) => {
      const min = Math.min(...x.values)
      const max = Math.max(...x.values)
      const spaend = max - min || 1
      const punkter = x.values.map((v, j) => `${(j / (x.values.length - 1)) * 100},${22 - ((v - min) / spaend) * 20}`).join(' ')
      return <View key={`${x.label}-${i}`} style={styles.gnistPost}>
        <Text style={styles.gnistNavn}>{x.label}</Text>
        <Svg width="40%" height={26} viewBox="0 0 100 24" accessibilityLabel={`${x.label}: ${x.values.join(', ')}`}>
          <Polyline points={punkter} fill="none" stroke={theme.color.accent} strokeWidth={2} />
        </Svg>
        <Text style={styles.strong}>{String(x.values[x.values.length - 1])}</Text>
        {x.detail ? <Text style={styles.muted}>{x.detail}</Text> : null}
      </View>
    })}
  </View>
}

function RetningFlade({ spec }: { spec: Extract<NativeSpec, { type: 'statdelta' }> }) {
  const styles = useStyles(makeStyles); const theme = useTheme()
  const pil = { up: '↑', down: '↓', flat: '→' } as const
  return <View accessibilityLabel={spec.title || 'Tal med retning'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <View style={styles.retningRaekke}>{spec.items.map((x, i) => <View key={`${x.label}-${i}`} style={styles.retningPost}>
      <Text style={styles.muted}>{x.label}</Text>
      <Text style={styles.retningVaerdi}>{x.value}</Text>
      {x.delta ? <Text style={[styles.retningDelta, { color: x.direction === 'down' ? theme.color.error : x.direction === 'up' ? theme.color.ok : theme.color.fg3 }]}>{`${pil[x.direction]} ${x.delta}`}</Text> : null}
      {x.detail ? <Text style={styles.muted}>{x.detail}</Text> : null}
    </View>)}</View>
  </View>
}

function TomTilstandFlade({ spec }: { spec: Extract<NativeSpec, { type: 'emptystate' }> }) {
  const styles = useStyles(makeStyles)
  return <View accessibilityLabel={spec.title || 'Ingen data'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    {spec.loading ? <View style={styles.skeleton} accessibilityLabel="Indlæser">
      <View style={styles.skeletonBar} /><View style={[styles.skeletonBar, styles.skeletonBar2]} /><View style={[styles.skeletonBar, styles.skeletonBar3]} />
    </View> : null}
    {spec.body ? <Text style={styles.muted}>{spec.body}</Text> : null}
  </View>
}

function KildeFlade({ spec }: { spec: Extract<NativeSpec, { type: 'citation' }> }) {
  const styles = useStyles(makeStyles)
  return <View accessibilityLabel={spec.title || 'Kilder'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    {spec.items.map((x, i) => <View key={`${x.id}-${i}`} style={styles.kildePost}>
      <Text style={styles.kildeNr}>{`[${x.id}]`}</Text>
      {x.href
        ? <Pressable accessibilityRole="link" accessibilityLabel={x.source} onPress={() => void Linking.openURL(x.href)}>
            <Text style={styles.kildeNavn}>{x.source}</Text>
          </Pressable>
        : <Text style={styles.kildeNavn}>{x.source}</Text>}
      {x.quote ? <Text style={styles.muted}>{x.quote}</Text> : null}
    </View>)}
  </View>
}

const IKONER: Record<string, typeof Info> = {
  check: CheckCircle2, alert: AlertTriangle, info: Info, star: Star, flag: Flag,
  clock: Clock, user: User, folder: Folder, file: File, link: Link, pin: MapPin,
  heart: Heart, bolt: Zap, shield: Shield, book: Book, mail: Mail,
}

function BilledeFlade({ spec }: { spec: Extract<NativeSpec, { type: 'image' }> }) {
  const styles = useStyles(makeStyles)
  return <View accessibilityLabel={spec.title || spec.alt || 'Billede'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <Image source={{ uri: spec.src }} accessibilityLabel={spec.alt || spec.title || 'Billede'} style={styles.billede} resizeMode="contain" />
    {spec.caption ? <Text style={styles.muted}>{spec.caption}</Text> : null}
  </View>
}

function LottieFlade({ spec }: { spec: Extract<NativeSpec, { type: 'lottie' }> }) {
  const styles = useStyles(makeStyles)
  return <View accessibilityLabel={spec.title || 'Animation'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <LottieView source={{ uri: spec.src }} autoPlay loop={spec.loop} style={styles.lottie} />
  </View>
}

function YoutubeFlade({ spec }: { spec: Extract<NativeSpec, { type: 'youtube' }> }) {
  const styles = useStyles(makeStyles)
  // Mobil har ingen WebView-grænse der er bevist for tredjeparts-indhold
  // (WidgetFlade er fail-closed). Vi viser en knap der åbner videoen i
  // YouTube-appen/browseren — nul netværk i klienten.
  const åbn = () => { void Linking.openURL(`https://www.youtube-nocookie.com/embed/${spec.videoId}`) }
  return <View accessibilityLabel={spec.title || 'Video'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <Pressable accessibilityRole="button" accessibilityLabel="Åbn video" onPress={åbn} style={styles.pill}>
      <Text style={styles.buttonText}>▶ Åbn video</Text>
    </Pressable>
    {spec.caption ? <Text style={styles.muted}>{spec.caption}</Text> : null}
  </View>
}

function GalleriFlade({ spec }: { spec: Extract<NativeSpec, { type: 'carousel' }> }) {
  const styles = useStyles(makeStyles)
  const [aktiv, setAktiv] = useState(0)
  const i = Math.min(aktiv, spec.items.length - 1)
  const x = spec.items[i] ?? spec.items[0]!
  return <View accessibilityLabel={spec.title || 'Galleri'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <View style={styles.galleriKort}>
      {x.src ? <Image source={{ uri: x.src }} accessibilityLabel={x.label} style={styles.billede} resizeMode="contain" /> : null}
      <Text style={styles.strong}>{x.label}</Text>
      {x.detail ? <Text style={styles.muted}>{x.detail}</Text> : null}
    </View>
    <View style={styles.galleriStyring}>
      <Pressable accessibilityRole="button" accessibilityLabel="Forrige" onPress={() => setAktiv((n) => (n - 1 + spec.items.length) % spec.items.length)} style={styles.pill}><Text style={styles.buttonText}>‹</Text></Pressable>
      <Text style={styles.muted}>{i + 1} / {spec.items.length}</Text>
      <Pressable accessibilityRole="button" accessibilityLabel="Næste" onPress={() => setAktiv((n) => (n + 1) % spec.items.length)} style={styles.pill}><Text style={styles.buttonText}>›</Text></Pressable>
    </View>
  </View>
}

function IkonFlade({ spec }: { spec: Extract<NativeSpec, { type: 'icon' }> }) {
  const styles = useStyles(makeStyles)
  const theme = useTheme()
  const Ikon = IKONER[spec.name] ?? Info
  return <View accessibilityLabel={spec.title || spec.label || spec.name} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <View style={styles.ikonRack}><Ikon size={20} color={theme.color.fg2} />{spec.label ? <Text style={styles.body}>{spec.label}</Text> : null}</View>
  </View>
}

function MaerkatFlade({ spec }: { spec: Extract<NativeSpec, { type: 'badge' }> }) {
  const styles = useStyles(makeStyles)
  return <View accessibilityLabel={spec.title || 'Mærkater'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <View style={styles.badgeRack}>{spec.items.map((x, i) => <View key={`${x.label}-${i}`} style={styles.badgePill}><Text style={styles.badgeTekst}>{x.label}</Text></View>)}</View>
  </View>
}

function ListeFlade({ spec }: { spec: Extract<NativeSpec, { type: 'list' }> }) {
  const styles = useStyles(makeStyles)
  return <View accessibilityLabel={spec.title || 'Liste'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    {spec.items.map((x, i) => <View key={`${x.label}-${i}`} style={styles.listPunkt}>
      <Text style={styles.strong}>{spec.ordered ? `${i + 1}. ` : '• '}{x.label}</Text>
      {x.detail ? <Text style={styles.muted}>{x.detail}</Text> : null}
    </View>)}
  </View>
}

function VendekortFlade({ spec }: { spec: Extract<NativeSpec, { type: 'flashcard' }> }) {
  const styles = useStyles(makeStyles)
  const [vendt, setVendt] = useState(false)
  return <View accessibilityLabel={spec.title || 'Vendekort'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <Pressable accessibilityRole="button" accessibilityState={{ expanded: vendt }} onPress={() => setVendt((v) => !v)} style={styles.vendekort}>
      <Text style={styles.body}>{vendt ? spec.back : spec.front}</Text>
      <Text style={styles.muted}>{vendt ? 'Tryk for forsiden' : 'Tryk for bagsiden'}</Text>
    </Pressable>
  </View>
}

function TipFlade({ spec }: { spec: Extract<NativeSpec, { type: 'tooltip' }> }) {
  const styles = useStyles(makeStyles)
  return <View accessibilityLabel={spec.title || 'Tip'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <Text style={styles.strong}>{spec.label}</Text>
    <Text style={styles.muted}>{spec.text}</Text>
  </View>
}

function PopoverFlade({ spec }: { spec: Extract<NativeSpec, { type: 'popover' }> }) {
  const styles = useStyles(makeStyles)
  const [aaben, setAaben] = useState(false)
  return <View accessibilityLabel={spec.title || 'Popover'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <Pressable accessibilityRole="button" accessibilityState={{ expanded: aaben }} onPress={() => setAaben((v) => !v)} style={styles.pill}><Text style={styles.buttonText}>{spec.label}</Text></Pressable>
    {aaben ? <Text style={styles.body}>{spec.body}</Text> : null}
  </View>
}

function DagsordenFlade({ spec }: { spec: Extract<NativeSpec, { type: 'agenda' }> }) {
  const styles = useStyles(makeStyles)
  return <View accessibilityLabel={spec.title || 'Dagsorden'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    {spec.items.map((x, i) => <View key={`${x.time}-${i}`} style={styles.agendaPost}>
      <Text style={styles.agendaTid}>{x.time}</Text>
      <View style={styles.agendaTekst}>
        <Text style={styles.strong}>{x.title}</Text>
        {x.detail ? <Text style={styles.muted}>{x.detail}</Text> : null}
      </View>
    </View>)}
  </View>
}

function KortvisningFlade({ spec }: { spec: Extract<NativeSpec, { type: 'mapview' }> }) {
  const styles = useStyles(makeStyles); const theme = useTheme()
  const minLat = Math.min(...spec.points.map((p) => p.latitude))
  const maxLat = Math.max(...spec.points.map((p) => p.latitude))
  const minLon = Math.min(...spec.points.map((p) => p.longitude))
  const maxLon = Math.max(...spec.points.map((p) => p.longitude))
  // Ét punkt har intet spænd: klemt op på 1 så delingen aldrig bliver NaN.
  const spaendLat = maxLat - minLat || 1
  const spaendLon = maxLon - minLon || 1
  const pos = (p: { latitude: number; longitude: number }) => ({
    x: 8 + ((p.longitude - minLon) / spaendLon) * 84,
    y: 92 - ((p.latitude - minLat) / spaendLat) * 84,
  })
  const vedNavn = new Map(spec.points.map((p) => [p.label, pos(p)]))
  const rute = spec.route.map((n) => vedNavn.get(n)).filter((p): p is { x: number; y: number } => Boolean(p))
  return <View accessibilityLabel={spec.title || 'Kortvisning'} style={styles.card}>
    {spec.title ? <Text style={styles.title}>{spec.title}</Text> : null}
    <Svg width="100%" height={220} viewBox="0 0 100 100" accessibilityLabel={spec.points.map((p) => p.label).join(', ')}>
      {rute.length > 1 ? <Polyline points={rute.map((p) => `${p.x},${p.y}`).join(' ')} fill="none" stroke={theme.color.accent} strokeWidth={1.2} /> : null}
      {spec.points.map((p, i) => {
        const { x, y } = pos(p)
        return <Circle key={`${p.label}-${i}`} cx={x} cy={y} r={3.2} fill={theme.color.accent} />
      })}
    </Svg>
    {spec.points.map((p, i) => <View key={`${p.label}-${i}`} style={styles.kortPunkt}>
      <Text style={styles.strong}>{p.label}</Text>
      {p.address ? <Text style={styles.muted}>{p.address}</Text> : null}
    </View>)}
  </View>
}

// Hver node er sin EGEN komponent (14/11-2026), saa `control` og `tabs` i et
// barn har deres egen state, og hook-raekkefoelgen er konstant uanset
// fladetype. Foer laa alt i een funktion, hvilket gjorde rekursion umulig.
function FladeNode({ spec }: { spec: NativeSpec }) {
  const styles = useStyles(makeStyles); const theme = useTheme(); const send = useContext(WidgetPrompt)
  const deferred = useContext(FladeDeferredTurnContext)
  const widgetInstanceId = useId()
  const [kontrolVaerdier, setKontrolVaerdi] = useState<Record<string, number | string | boolean>>({})
  const [valgtFane, setValgtFane] = useState(0)
  // Udfaldet af den seneste handling fladen selv satte i gang (14/11-2026).
  // Hooken staar FOER alle betingede returns, saa raekkefoelgen er konstant.
  const [handlingUdfald, setHandlingUdfald] = useState<FladeUdfald | null>(null)
  const [toolUdfald, setToolUdfald] = useState<DeferredToolUdfald | null>(null)
  const [toolResultat, setToolResultat] = useState<unknown>(null)
  const [toolRevision, setToolRevision] = useState(0)
  const [toolKoerer, setToolKoerer] = useState(false)
  // Sortering for `table` (14/11-2026). LOKAL — rører ikke data, sender intet.
  const [sortering, setSortering] = useState<{ kolonne: number; retning: 1 | -1 } | null>(null)
  // `control` har ingen titel — den er et lille haandtag, ikke et kort.
  const heading = 'title' in spec && spec.title ? <Text style={styles.title}>{spec.title}</Text> : null
  if (spec.type === 'box') return <View accessibilityLabel={spec.title || 'Samling'} style={[styles.card, spec.retning === 'raekke' && styles.boxRaekke, spec.retning === 'grid' && styles.boxGrid]}>{heading}
    {spec.children.map((c, i) => <FladeNode key={`${c.type}-${i}`} spec={c} />)}
  </View>
  if (spec.type === 'tabs') {
    // `Math.min` klemmer et gemt indeks der peger ud i tomrummet efter en
    // kortere flade — uden den ville fane-indholdet rendere ingenting.
    const idx = Math.min(valgtFane, spec.tabs.length - 1)
    const aktiv = spec.tabs[idx]
    if (!aktiv) return null
    return <View accessibilityLabel={spec.title || 'Faner'} style={styles.card}>{heading}
      <View style={styles.tabsListe}>{spec.tabs.map((t, i) => (
        <Pressable key={`${t.label}-${i}`} accessibilityRole="tab" accessibilityLabel={t.label}
          accessibilityState={{ selected: i === idx }} onPress={() => setValgtFane(i)}
          style={({ pressed }) => [styles.tab, i === idx && styles.tabAktiv, pressed && styles.pressed]}>
          <Text style={[styles.tabTekst, i === idx && styles.tabTekstAktiv]}>{t.label}</Text>
        </Pressable>
      ))}</View>
      <View style={styles.tabsIndhold}>{aktiv.children.map((c, i) => <FladeNode key={`${idx}-${c.type}-${i}`} spec={c} />)}</View>
    </View>
  }
  if (spec.type === 'keyvalue') return <View accessibilityLabel={spec.title || 'Fakta'} style={styles.card}>{heading}
    {spec.items.map((x, i) => <View key={`${x.key}-${i}`} style={styles.kvRaekke}>
      <Text style={styles.kvNoegle}>{x.key}</Text>
      <View style={styles.flex}><Text style={styles.kvVaerdi}>{x.value}</Text>{x.detail ? <Text style={styles.body}>{x.detail}</Text> : null}</View>
    </View>)}
  </View>
  if (spec.type === 'progress') return <View accessibilityLabel={spec.title || 'Status'} style={styles.card}>{heading}
    {spec.items.map((x, i) => {
      // Klemt til 0-100: en vaerdi over `max` ville loebe ud over rammen.
      const pct = Math.max(0, Math.min(100, (x.value / x.max) * 100))
      return <View key={`${x.label}-${i}`} style={styles.progressPost}>
        <View style={styles.progressHoved}><Text style={styles.muted}>{x.label}</Text><Text style={styles.strong}>{x.value} / {x.max}</Text></View>
        <View style={styles.progressBjaelke}><View style={[styles.progressFyld, { width: `${pct}%` }]} /></View>
        {x.detail ? <Text style={styles.muted}>{x.detail}</Text> : null}
      </View>
    })}
  </View>
  if (spec.type === 'gauge') return <View accessibilityLabel={spec.title || 'Måler'} style={styles.card}>{heading}
    <View style={styles.gaugeRaekke}>{spec.items.map((x, i) => {
      const pct = Math.max(0, Math.min(100, (x.value / x.max) * 100))
      const r = 38, omkreds = 2 * Math.PI * r
      return <View key={`${x.label}-${i}`} style={styles.gaugePost}>
        <Svg viewBox="0 0 100 100" width={92} height={92}>
          <Circle cx="50" cy="50" r={r} fill="none" stroke={theme.color.bg2} strokeWidth={10} />
          <Circle cx="50" cy="50" r={r} fill="none" stroke={theme.color.accent} strokeWidth={10}
            strokeDasharray={`${(pct / 100) * omkreds} ${omkreds}`} strokeLinecap="round" transform="rotate(-90 50 50)" />
          <SvgText x="50" y="56" textAnchor="middle" fill={theme.color.fg1} fontSize="20">{`${Math.round(pct)}%`}</SvgText>
        </Svg>
        <Text style={styles.strong}>{x.label}</Text>
        <Text style={styles.muted}>{`${x.value} / ${x.max}`}</Text>
        {x.detail ? <Text style={styles.muted}>{x.detail}</Text> : null}
      </View>
    })}</View>
  </View>
  if (spec.type === 'heatmap') {
    const alle = spec.rows.flatMap((r) => r.values).filter((v): v is number => v !== null)
    const min = alle.length ? Math.min(...alle) : 0
    const maks = alle.length ? Math.max(...alle) : 0
    const spaend = maks - min || 1
    const kolonner = Math.max(1, ...spec.rows.map((r) => r.values.length), spec.xLabels.length)
    return <View accessibilityLabel={spec.title || 'Varmekort'} style={styles.card}>{heading}
      {spec.xLabels.length > 0 && <View style={styles.heatRaekke}>
        <Text style={styles.heatNavn} />
        {Array.from({ length: kolonner }, (_, i) => <Text key={`x${i}`} style={styles.heatAkse}>{spec.xLabels[i] ?? ''}</Text>)}
      </View>}
      {spec.rows.map((r, ri) => <View key={`${r.label}-${ri}`} style={styles.heatRaekke}>
        <Text style={styles.heatNavn}>{r.label}</Text>
        {Array.from({ length: kolonner }, (_, ci) => {
          const v = r.values[ci]
          if (v === null || v === undefined) return <View key={ci} style={[styles.heatCelle, styles.heatTom]} />
          return <View key={ci} style={[styles.heatCelle, { opacity: 0.18 + 0.82 * ((v - min) / spaend) }]} />
        })}
      </View>)}
    </View>
  }
  if (spec.type === 'board') return <View accessibilityLabel={spec.title || 'Tavle'} style={styles.card}>{heading}
    <ScrollView horizontal showsHorizontalScrollIndicator={false}>
      <View style={styles.boardRaekke}>{spec.columns.map((k, i) => <View key={`${k.label}-${i}`} style={styles.boardKolonne}>
        <View style={styles.boardHoved}><Text style={styles.strong}>{k.label}</Text><Text style={styles.muted}>{k.items.length}</Text></View>
        {k.items.map((p, j) => <View key={`${p.title}-${j}`} style={styles.boardPost}>
          <Text style={styles.strong}>{p.title}</Text>
          {p.detail ? <Text style={styles.muted}>{p.detail}</Text> : null}
        </View>)}
      </View>)}</View>
    </ScrollView>
  </View>
  if (spec.type === 'checklist') return <TjeklisteFlade spec={spec} />
  if (spec.type === 'searchtable') return <SoegetabelFlade spec={spec} />
  if (spec.type === 'calendar') return <KalenderFlade spec={spec} />
  if (spec.type === 'network') return <NetvaerkFlade spec={spec} />
  if (spec.type === 'map') return <KortFlade spec={spec} />
  if (spec.type === 'sparkline') return <GnistlinjeFlade spec={spec} />
  if (spec.type === 'statdelta') return <RetningFlade spec={spec} />
  if (spec.type === 'emptystate') return <TomTilstandFlade spec={spec} />
  if (spec.type === 'citation') return <KildeFlade spec={spec} />
  if (spec.type === 'agenda') return <DagsordenFlade spec={spec} />
  if (spec.type === 'mapview') return <KortvisningFlade spec={spec} />
  if (spec.type === 'image') return <BilledeFlade spec={spec} />
  if (spec.type === 'lottie') return <LottieFlade spec={spec} />
  if (spec.type === 'youtube') return <YoutubeFlade spec={spec} />
  if (spec.type === 'carousel') return <GalleriFlade spec={spec} />
  if (spec.type === 'icon') return <IkonFlade spec={spec} />
  if (spec.type === 'badge') return <MaerkatFlade spec={spec} />
  if (spec.type === 'list') return <ListeFlade spec={spec} />
  if (spec.type === 'flashcard') return <VendekortFlade spec={spec} />
  if (spec.type === 'tooltip') return <TipFlade spec={spec} />
  if (spec.type === 'popover') return <PopoverFlade spec={spec} />
  if (spec.type === 'followup') {
    const tryk = (prompt: string) => {
      let ud: FladeUdfald
      try {
        ud = normalisérUdfald(send?.(`[fra opfølgning] ${prompt}`))
      } catch (e) {
        ud = { status: 'failed', kode: 'tool_failed', besked: String((e as Error)?.message || e), retryable: true }
      }
      setHandlingUdfald(ud.status === 'failed' ? ud : null)
    }
    const fejlTekst = handlingUdfald ? beskrivUdfald(handlingUdfald) : ''
    return <View accessibilityLabel={spec.title || 'Næste skridt'} style={styles.card}>{heading}
      <View style={styles.wrap}>{spec.items.map((x, i) => <Pressable key={`${x.label}-${i}`} accessibilityRole="button" accessibilityLabel={x.label} onPress={() => tryk(x.prompt)} style={({ pressed }) => [styles.pill, pressed && styles.pressed]}><Text style={styles.buttonText}>{x.label}</Text></Pressable>)}</View>
      {fejlTekst ? <Text style={styles.muted} accessibilityRole="text">{fejlTekst}</Text> : null}
    </View>
  }
  if (spec.type === 'quote') return <View accessibilityLabel={spec.title || 'Citat'} style={styles.quote}>{heading}
    <Text style={styles.quoteTekst}>{spec.text}</Text>
    {spec.source ? (spec.href
      ? <Pressable accessibilityRole="link" accessibilityLabel={spec.source} onPress={() => void Linking.openURL(spec.href)}>
          <Text style={styles.quoteKilde}>{spec.source}</Text>
        </Pressable>
      : <Text style={styles.quoteKilde}>{spec.source}</Text>) : null}
  </View>
  if (spec.type === 'code') return <View accessibilityLabel={spec.title || 'Kode'} style={styles.codeKasse}>
    {(spec.title || spec.path) ? <View style={styles.codeHoved}>{heading}{spec.path ? <Text style={styles.codeSti}>{spec.path}</Text> : null}</View> : null}
    <ScrollView horizontal showsHorizontalScrollIndicator>
      <View>{spec.code.split('\n').map((l, i) => <View key={i} style={styles.codeLinje}>
        <Text style={styles.codeNr}>{spec.start + i}</Text>
        <Text style={styles.codeTekst}>{l || ' '}</Text>
      </View>)}</View>
    </ScrollView>
  </View>
  if (spec.type === 'callout') {
    const Icon = spec.tone === 'success' ? CheckCircle2 : spec.tone === 'warning' ? AlertTriangle : spec.tone === 'danger' ? CircleAlert : Info
    const color = spec.tone === 'success' ? theme.color.ok : spec.tone === 'warning' ? theme.color.warn : spec.tone === 'danger' ? theme.color.error : theme.color.accent
    return <View accessibilityLabel={spec.title || 'Bemærkning'} style={[styles.card, styles.cardBox, styles.callout, { borderLeftColor: color }]}><Icon size={20} color={color} /><View style={styles.flex}>{heading}{spec.body ? <Text style={styles.body}>{spec.body}</Text> : null}</View></View>
  }
  if (spec.type === 'stats') return <View accessibilityLabel={spec.title || 'Nøgletal'} style={styles.card}>{heading}<View style={styles.wrap}>{spec.items.map((x, i) => <View key={`${x.label}-${i}`} style={styles.stat}><Text style={styles.muted}>{x.label}</Text><Text style={styles.value}>{x.value}</Text>{x.detail ? <Text style={styles.body}>{x.detail}</Text> : null}</View>)}</View></View>
  if (spec.type === 'timeline') return <View accessibilityLabel={spec.title || 'Tidslinje'} style={styles.card}>{heading}{spec.items.map((x, i) => <View key={`${x.title}-${i}`} style={styles.timelineRow}><View style={[styles.dot, x.status === 'done' && styles.dotDone, x.status === 'current' && styles.dotCurrent]} /><View style={styles.flex}>{x.time ? <Text style={styles.muted}>{x.time}</Text> : null}<Text style={styles.strong}>{x.title}</Text>{x.detail ? <Text style={styles.body}>{x.detail}</Text> : null}</View></View>)}</View>
  if (spec.type === 'comparison') return <View accessibilityLabel={spec.title || 'Sammenligning'} style={styles.card}>{heading}<ScrollView horizontal showsHorizontalScrollIndicator><View><View style={styles.tableRow}><Text style={[styles.cell, styles.rowHead]}>Punkt</Text>{spec.columns.map((x) => <Text key={x} style={[styles.cell, styles.strong]}>{x}</Text>)}</View>{spec.rows.map((r, i) => <View key={`${r.label}-${i}`} style={styles.tableRow}><Text style={[styles.cell, styles.rowHead]}>{r.label}</Text>{r.values.map((v, j) => <Text key={j} style={styles.cell}>{v}</Text>)}</View>)}</View></ScrollView></View>
  if (spec.type === 'choices') {
    // (14/11-2026) Samme kontrakt som desk: knappen er ikke tavst doed, og en
    // afvist handling siger det. Mobilen har ingen code mode, saa her er der
    // ingen gate at respektere — fladen er altid i samtalen.
    const tryk = (prompt: string) => {
      // Uden modtager er knappen stadig trykbar — så den må ikke tie. Den
      // gamle gren (`if (!send) return`) gjorde præcis det: en aktiv knap der
      // intet gjorde og intet sagde.
      let ud: FladeUdfald
      try {
        ud = normalisérUdfald(send?.(`[fra valgkort] ${prompt}`))
      } catch (e) {
        ud = { status: 'failed', kode: 'tool_failed', besked: String((e as Error)?.message || e), retryable: true }
      }
      setHandlingUdfald(ud.status === 'failed' ? ud : null)
    }
    const fejlTekst = handlingUdfald ? beskrivUdfald(handlingUdfald) : ''
    return <View accessibilityLabel={spec.title || 'Valgmuligheder'} style={[styles.card, styles.cardBox]}>{heading}
      <View style={styles.wrap}>{spec.options.map((x, i) => <Pressable key={`${x.label}-${i}`} accessibilityRole="button" accessibilityLabel={x.label} onPress={() => tryk(x.prompt)} style={({ pressed }) => [styles.button, pressed && styles.pressed]}><Text style={styles.buttonText}>{x.label}</Text></Pressable>)}</View>
      {fejlTekst ? <Text style={styles.muted} accessibilityRole="text">{fejlTekst}</Text> : null}
    </View>
  }
  if (spec.type === 'tool') {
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
        // Uden DOM kendes ordinal ikke: to identiske flader afvises som flertydige.
        node: { sti: spec.sti },
      })
      setToolUdfald(udfald)
      if (udfald.status === 'delivered') setToolResultat(udfald.result)
      // Også et afslag bærer serverens revision; ellers er næste tryk forældet.
      setToolRevision(udfald.address?.contentRevision ?? toolRevision)
      setToolKoerer(false)
    }
    const fejl = toolUdfald?.status === 'failed' ? beskrivUdfald(toolUdfald) : ''
    return <View accessibilityLabel={spec.title || spec.label} style={[styles.card, styles.cardBox]}>{heading}
      <Pressable accessibilityRole="button" accessibilityLabel={spec.label}
        disabled={toolKoerer || !deferred} onPress={() => void kør()}
        style={({ pressed }) => [styles.button, pressed && styles.pressed]}>
        <Text style={styles.buttonText}>{toolKoerer ? 'Arbejder…' : spec.label}</Text>
      </Pressable>
      {toolResultat !== null ? <Text style={styles.body}>{JSON.stringify(toolResultat, null, 2)}</Text> : null}
      {fejl ? <Text style={styles.muted}>{fejl}</Text> : null}
      {toolUdfald?.status === 'failed' && toolUdfald.retryable ? (
        <Pressable accessibilityRole="button" accessibilityLabel="Prøv igen" onPress={() => void kør()}
          style={({ pressed }) => [styles.button, pressed && styles.pressed]}>
          <Text style={styles.buttonText}>Prøv igen</Text>
        </Pressable>
      ) : null}
    </View>
  }
  if (spec.type === 'control') {
    // Sliderens værdi: lokal state først, ellers den værdi fladen kom med.
    const aktuel = (bind: string, fallback: number): number => {
      // `kontrolVaerdier` baerer nu ogsaa tekst og bool (for `form`). Uden
      // typetjekket kunne en `select`-vaerdi lande i en slider.
      const v = kontrolVaerdier[bind]
      return typeof v === 'number' ? v : fallback
    }
    const interpolér = (t: string) => {
      const kontekst: Record<string, unknown> = { ...kontrolVaerdier }
      for (const f of spec.fields) if (f.kind === 'slider') kontekst[f.bind] = aktuel(f.bind, f.value)
      return interpolérUdtryk(t, kontekst).tekst
    }
    return <View style={styles.controlFelter}>{heading}
      {spec.fields.map((f, i) => f.kind === 'slider' ? (
        <View key={`${f.bind}-${i}`} style={styles.controlFelt}>
          <Text style={styles.muted}>{f.label}</Text>
          <View style={styles.controlSkinne}>
            {trinVaerdier(f).map((vaerdi) => {
              const valgt = aktuel(f.bind, f.value) === vaerdi
              return (
                <Pressable
                  key={`${f.bind}-${vaerdi}`}
                  accessibilityRole="adjustable"
                  accessibilityLabel={`${f.label}: ${vaerdi}`}
                  accessibilityState={{ selected: valgt }}
                  onPress={() => setKontrolVaerdi((forrige) => ({ ...forrige, [f.bind]: vaerdi }))}
                  style={[styles.controlTrin, valgt && styles.controlTrinValgt]}
                >
                  <Text style={[styles.controlTrinTekst, valgt && styles.controlTrinTekstValgt]}>{vaerdi}</Text>
                </Pressable>
              )
            })}
          </View>
          <Text style={styles.strong}>{aktuel(f.bind, f.value)}</Text>
        </View>
      ) : <Text key={`t-${i}`} style={styles.body}>{interpolér(f.text)}</Text>)}
    </View>
  }
  if (spec.type === 'scene') {
    // (2/12-2026) FRI GEOMETRI — samme kontrakt som desk. Én state, fire
    // projektioner: tekst, beregning, farve og placering læser de samme nøgler.
    const kontekst: Record<string, unknown> = { ...kontrolVaerdier }
    for (const f of spec.fields) {
      const v = kontrolVaerdier[f.bind]
      kontekst[f.bind] = typeof v === 'number' ? v : f.value
    }
    // DYNAMISK POLITIK — ordret den samme som i desk: et udtryk der REGNER,
    // men lander uden for rammen, klemmes ind i den; et udtryk der IKKE kan
    // regnes, tegnes ikke og meldes synligt. `data-justeret` findes ikke i
    // React Native, så klemningen meldes i noten nedenfor i stedet for på
    // elementet — samme information, forskellig bærer.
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
    // Regnet FØR det tegnes, så et fejlet element kan udelades uden at
    // efterlade et hul i rækkefølgen. `i` er den oprindelige indeksværdi og
    // bruges som `key`, så en nabos node bevarer sin identitet når en anden
    // elements værdi ændrer sig.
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
        tegnede.push(<Polygon key={i} points={punkter.map((p) => `${p[0]!.vaerdi},${p[1]!.vaerdi}`).join(' ')}
          fill={fyldFarve} opacity={opac} {...kontur} transform={transform} />)
        return
      }
      if (el.kind === 'rect') {
        tegnede.push(<SvgRect key={i} x={x.vaerdi} y={y.vaerdi} width={w.vaerdi} height={h.vaerdi}
          rx={1} fill={fyldFarve} opacity={opac} {...kontur} transform={transform} />)
        return
      }
      if (el.kind === 'circle') {
        tegnede.push(<Circle key={i} cx={x.vaerdi} cy={y.vaerdi} r={r.vaerdi}
          fill={fyldFarve} opacity={opac} {...kontur} transform={transform} />)
        return
      }
      if (el.kind === 'line') {
        tegnede.push(<Line key={i} x1={x.vaerdi} y1={y.vaerdi} x2={x.vaerdi + w.vaerdi}
          y2={y.vaerdi + h.vaerdi} stroke={farve} strokeWidth={stroke ? stroke.vaerdi : 0.8} opacity={opac}
          transform={transform} />)
        return
      }
      tegnede.push(<SvgText key={i} x={x.vaerdi} y={y.vaerdi} fill={farve}
        fontSize={Math.max(2.5, Math.min(7, r.vaerdi || 4))} opacity={opac} transform={transform}>
        {interpolérUdtryk(el.label, kontekst).tekst}
      </SvgText>)
    })
    return <View style={styles.controlFelter}>
      {heading}
      {spec.fields.map((f, i) => {
        const v = kontrolVaerdier[f.bind]
        const aktuelVaerdi = typeof v === 'number' ? v : f.value
        return (
          <View key={`${f.bind}-${i}`} style={styles.controlFelt}>
            <Text style={styles.muted}>{f.label}</Text>
            <View style={styles.controlSkinne}>
              {trinVaerdier(f).map((vaerdi) => {
                const valgt = aktuelVaerdi === vaerdi
                return (
                  <Pressable
                    key={`${f.bind}-${vaerdi}`}
                    accessibilityRole="adjustable"
                    accessibilityLabel={`${f.label}: ${vaerdi}`}
                    accessibilityState={{ selected: valgt }}
                    onPress={() => setKontrolVaerdi((forrige) => ({ ...forrige, [f.bind]: vaerdi }))}
                    style={[styles.controlTrin, valgt && styles.controlTrinValgt]}
                  >
                    <Text style={[styles.controlTrinTekst, valgt && styles.controlTrinTekstValgt]}>{vaerdi}</Text>
                  </Pressable>
                )
              })}
            </View>
            <Text style={styles.strong}>{aktuelVaerdi}</Text>
          </View>
        )
      })}
      <Svg width="100%" height={220} viewBox="0 0 100 100">
        {tegnede}
      </Svg>
      {fejlede.length > 0 && <Text style={styles.muted} accessibilityRole="text">
        {fejlede.length === 1
          ? `Et element kan ikke beregnes ved denne værdi: ${fejlede[0]}`
          : `${fejlede.length} elementer kan ikke beregnes ved denne værdi: ${fejlede.join(', ')}`}
      </Text>}
      {justerede.length > 0 && <Text style={styles.muted} accessibilityRole="text">
        {`Klemt til rammen: ${justerede.join(' · ')}`}
      </Text>}
    </View>
  }
  if (spec.type === 'html') {
    // (2/12-2026) Et pakket dokument fra serveren. `WidgetFlade` ER den
    // sandkasse der allerede findes paa telefonen: egen CSP fra serveren,
    // `originWhitelist={[]}`, ingen baseUrl og intet token i WebView'en.
    // Vi bygger ikke en anden vej — vi kalder den der er maalt.
    return <WidgetFlade html={spec.html} titel={spec.title} />
  }
  if (spec.type === 'table') {
    // Sorteringen er LOKAL (14/11-2026): et tryk paa en kolonne aendrer kun
    // raekkefoelgen her. Det er forskellen til en GFM-tabel, og det koster
    // nul modelkald.
    const raekker = sortering
      ? [...spec.rows].sort((a, b) => {
        const x = a[sortering.kolonne] ?? ''
        const y = b[sortering.kolonne] ?? ''
        const nx = Number(x.replace(',', '.'))
        const ny = Number(y.replace(',', '.'))
        const beggeTal = x.trim() !== '' && y.trim() !== ''
          && Number.isFinite(nx) && Number.isFinite(ny)
        const cmp = beggeTal ? nx - ny : x.localeCompare(y, 'da')
        return cmp * sortering.retning
      })
      : spec.rows
    return <View accessibilityLabel={spec.title || 'Tabel'} style={styles.card}>{heading}
      <ScrollView horizontal showsHorizontalScrollIndicator>
        <View>
          <View style={styles.tableRow}>
            {spec.columns.map((k, i) => <Pressable key={`${k}-${i}`} accessibilityRole="button"
              accessibilityLabel={`Sortér efter ${k}`}
              onPress={() => setSortering((forrige) => forrige?.kolonne === i
                ? { kolonne: i, retning: forrige.retning === 1 ? -1 : 1 }
                : { kolonne: i, retning: 1 })}
              style={styles.tabelHovedCelle}>
              <Text style={styles.rowHead}>{k}{sortering?.kolonne === i ? (sortering.retning === 1 ? ' ▲' : ' ▼') : ''}</Text>
            </Pressable>)}
          </View>
          {raekker.map((r, i) => <View key={i} style={styles.tableRow}>
            {r.map((c, j) => <Text key={j} style={styles.cell}>{c}</Text>)}
          </View>)}
        </View>
      </ScrollView>
    </View>
  }
  if (spec.type === 'chart') {
    // Inline SVG, intet vaerktoejskald. Skalaen regnes fra data, saa en serie
    // der kun aendrer sig lidt stadig fylder hele hoejden.
    const alle = spec.series.flatMap((s) => s.values)
    const min = Math.min(...alle); const maks = Math.max(...alle)
    const spaend = maks - min || 1
    const B = 320, H = 120, P = 8
    const antal = Math.max(...spec.series.map((s) => s.values.length))
    const px = (i: number) => antal <= 1 ? B / 2 : P + (i / (antal - 1)) * (B - 2 * P)
    const py = (v: number) => H - P - ((v - min) / spaend) * (H - 2 * P)
    const bjBredde = (B - 2 * P) / Math.max(1, antal)
    const perSerie = bjBredde / spec.series.length
    return <View accessibilityLabel={spec.title || 'Graf'} style={styles.card}>{heading}
      <Svg viewBox={`0 0 ${B} ${H}`} width="100%" height={H}>
        <Line x1={P} y1={H - P} x2={B - P} y2={H - P} stroke={theme.color.line} strokeWidth={1} />
        {spec.series.map((s, si) => s.values.length < 2 ? null : spec.kind === 'bar'
          ? s.values.map((v, i) => <SvgRect key={`${si}-${i}`} fill={theme.color.accent} opacity={1 - si * 0.22}
              x={P + i * bjBredde + si * perSerie + perSerie * 0.1}
              y={py(v)} width={Math.max(1, perSerie * 0.8)} height={Math.max(0, H - P - py(v))} />
          )
          : <Polyline key={si} fill="none" stroke={theme.color.accent} opacity={1 - si * 0.22}
              strokeWidth={2} strokeLinejoin="round" strokeLinecap="round"
              points={s.values.map((v, i) => `${px(i)},${py(v)}`).join(' ')} />
        )}
      </Svg>
      <View style={styles.wrap}>{spec.series.map((s, i) => (
        <Text key={`${s.name}-${i}`} style={styles.muted}>{s.name || `Serie ${i + 1}`}</Text>
      ))}</View>
    </View>
  }
  if (spec.type === 'form') {
    // Ingen gate her: mobilen har kun chat-visning (`MessageBubble`), ingen
    // code mode — praecis som `control`, der heller ikke er gatet her.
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
    // Alle felt-typer i konteksten — ikke kun sliderne (14/11-2026).
    const interpolér = (s: string) => {
      const kontekst: Record<string, unknown> = { ...kontrolVaerdier }
      for (const f of spec.fields) {
        if (f.kind === 'text') continue
        if (f.kind === 'slider') kontekst[f.bind] = talV(f.bind, f.value)
        else if (f.kind === 'select' || f.kind === 'input') kontekst[f.bind] = tekstV(f.bind, f.value)
        else kontekst[f.bind] = boolV(f.bind, f.value)
      }
      return interpolérUdtryk(s, kontekst).tekst
    }
    return <View accessibilityLabel={spec.title || 'Formular'} style={styles.card}>{heading}
      <View style={styles.controlFelter}>
        {spec.fields.map((f, i) => {
          if (f.kind === 'text') return <Text key={`t-${i}`} style={styles.body}>{interpolér(f.text)}</Text>
          if (f.kind === 'slider') {
            // Samme diskrete trykfelter som `control` — husets moenster for
            // justering uden modelkald.
            const nu = talV(f.bind, f.value)
            const trin: number[] = []
            for (let v = f.min; v <= f.max && trin.length < 12; v += f.step) trin.push(v)
            return <View key={`${f.bind}-${i}`} style={styles.controlFelt}>
              <Text style={styles.muted}>{f.label}</Text>
              <View style={styles.controlSkinne}>{trin.map((vaerdi) => (
                <Pressable key={`${f.bind}-${vaerdi}`} accessibilityRole="adjustable"
                  accessibilityLabel={`${f.label}: ${vaerdi}`} accessibilityState={{ selected: vaerdi === nu }}
                  onPress={() => setKontrolVaerdi((forrige) => ({ ...forrige, [f.bind]: vaerdi }))}
                  style={[styles.controlTrin, vaerdi === nu && styles.controlTrinValgt]}>
                  <Text style={[styles.controlTrinTekst, vaerdi === nu && styles.controlTrinTekstValgt]}>{vaerdi}</Text>
                </Pressable>
              ))}</View>
            </View>
          }
          if (f.kind === 'select') {
            const nu = tekstV(f.bind, f.value)
            return <View key={`${f.bind}-${i}`} style={styles.controlFelt}>
              <Text style={styles.muted}>{f.label}</Text>
              <View style={styles.controlSkinne}>{f.options.map((o) => (
                <Pressable key={o} accessibilityRole="radio" accessibilityLabel={o}
                  accessibilityState={{ selected: o === nu }}
                  onPress={() => setKontrolVaerdi((forrige) => ({ ...forrige, [f.bind]: o }))}
                  style={[styles.controlTrin, o === nu && styles.controlTrinValgt]}>
                  <Text style={[styles.controlTrinTekst, o === nu && styles.controlTrinTekstValgt]}>{o}</Text>
                </Pressable>
              ))}</View>
            </View>
          }
          if (f.kind === 'input') {
            const vaerdi = tekstV(f.bind, f.value)
            const fejl = validerFelt(vaerdi, f)
            return <View key={`${f.bind}-${i}`} style={styles.controlFelt}>
              <Text style={styles.muted}>{f.label}</Text>
              <TextInput value={vaerdi} placeholder={f.placeholder || undefined}
                accessibilityLabel={f.label}
                onChangeText={(v) => setKontrolVaerdi((forrige) => ({ ...forrige, [f.bind]: v }))}
                style={styles.formInput} />
              {fejl ? <Text style={styles.formFejl} accessibilityLiveRegion="polite">{fejl}</Text> : null}
            </View>
          }
          const til = boolV(f.bind, f.value)
          return <Pressable key={`${f.bind}-${i}`} accessibilityRole="switch" accessibilityLabel={f.label}
            accessibilityState={{ checked: til }}
            onPress={() => setKontrolVaerdi((forrige) => ({ ...forrige, [f.bind]: !til }))}
            style={[styles.controlTrin, til && styles.controlTrinValgt]}>
            <Text style={[styles.controlTrinTekst, til && styles.controlTrinTekstValgt]}>{f.label}</Text>
          </Pressable>
        })}
      </View>
    </View>
  }
  if (spec.type === 'tree') {
    return <View accessibilityLabel={spec.title || 'Struktur'} style={styles.card}>{heading}
      {spec.items.map((x, i) => <View key={`${x.name}-${i}`} style={[styles.treeItem, { paddingLeft: x.depth * 16 }]}>
        <Text style={x.kind === 'dir' ? styles.treeDir : styles.treeNavn}>
          {x.name}{x.kind === 'dir' ? '/' : ''}
        </Text>
        {x.note ? <Text style={styles.muted}>{x.note}</Text> : null}
      </View>)}
    </View>
  }
  if (spec.type === 'diff') {
    // Samme `lineDiff` som desk — filen er kopieret, saa diffen ser ens ud.
    const linjer = lineDiff(spec.old, spec.new)
    const adds = linjer.filter((l) => l.type === 'add').length
    const dels = linjer.filter((l) => l.type === 'del').length
    return <View accessibilityLabel={spec.title || 'Ændring'} style={styles.card}>{heading}
      <View style={styles.diffHoved}>
        {spec.path ? <Text style={styles.codeSti}>{spec.path}</Text> : null}
        <Text style={styles.muted}>+{adds} −{dels}</Text>
      </View>
      <View style={styles.codeKasse}>
        {linjer.map((l, i) => <View key={i} style={[styles.diffLinje,
          l.type === 'add' && styles.diffAdd, l.type === 'del' && styles.diffDel]}>
          <Text style={styles.codeNr}>{l.type === 'add' ? '+' : l.type === 'del' ? '−' : ' '}</Text>
          <Text style={styles.codeTekst}>{l.text || ' '}</Text>
        </View>)}
      </View>
    </View>
  }
  if (spec.type === 'leverance-status') {
    // Samme kontrakt som desk. Ikonet bærer tilstanden sammen med etiketten —
    // farve alene er ikke en etiket.
    const farve = (s: string) => s === 'leveret' ? theme.color.ok : s === 'blokeret' ? theme.color.warn : s === 'igang' ? theme.color.fg2 : theme.color.fg3
    const Ikon = (s: string) => s === 'leveret' ? CheckCircle2 : s === 'blokeret' ? AlertTriangle : s === 'igang' ? CircleAlert : Info
    const ETIKET: Record<string, string> = { leveret: 'Leveret', igang: 'I gang', blokeret: 'Blokeret', naeste: 'Næste' }
    return <View accessibilityLabel={spec.title || 'Leverance'} style={styles.card}>{heading}
      {spec.items.map((x, i) => {
        const I = Ikon(x.status)
        return <View key={`${x.label}-${i}`} style={styles.levRow}>
          <View style={styles.levStatus}>
            <I size={13} color={farve(x.status)} />
            <Text style={[styles.muted, { color: farve(x.status) }]}>{ETIKET[x.status]}</Text>
          </View>
          <View style={styles.flex}>
            <Text style={styles.body}>{x.label}</Text>
            {x.bevis ? <Text style={styles.muted}>{x.bevis}</Text> : null}
          </View>
        </View>
      })}
    </View>
  }
  const q = spec.latitude !== undefined && spec.longitude !== undefined ? `${spec.latitude},${spec.longitude}` : spec.address
  const href = `https://www.openstreetmap.org/search?query=${encodeURIComponent(q)}`
  return <View accessibilityLabel={spec.title || 'Lokation'} style={[styles.card, styles.cardBox, styles.callout]}><MapPin size={22} color={theme.color.accent} /><View style={styles.flex}>{heading}{spec.address ? <Text style={styles.body}>{spec.address}</Text> : null}<Pressable accessibilityRole="link" accessibilityLabel="Åbn kort" onPress={() => void Linking.openURL(href)} style={({ pressed }) => [styles.button, styles.mapButton, pressed && styles.pressed]}><Text style={styles.buttonText}>Åbn kort</Text></Pressable></View></View>
}

const makeStyles = (t: Theme) => StyleSheet.create({
  billede: { width: '100%', height: 220, borderRadius: t.radius.lg, backgroundColor: t.color.bg2 },
  lottie: { width: '100%', height: 220 },
  galleriKort: { gap: 6, marginBottom: 8 },
  galleriStyring: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  ikonRack: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  badgeRack: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  badgePill: { paddingHorizontal: 8, paddingVertical: 2, borderRadius: 999, backgroundColor: t.color.bg2, borderWidth: 1, borderColor: t.color.line },
  badgeTekst: { color: t.color.fg1, fontSize: 12, fontWeight: '600' },
  listPunkt: { marginBottom: 6 },
  vendekort: { padding: 12, borderRadius: t.radius.lg, borderWidth: 1, borderColor: t.color.line, backgroundColor: t.color.bg2, gap: 6 },
  popoverPanel: { marginTop: 6, padding: 10, borderRadius: t.radius.lg, borderWidth: 1, borderColor: t.color.line, backgroundColor: t.color.bg2 },
  // `card` er kun luft og mellemrum — data (comparison/timeline/stats) skal
  // ligge i tekstens materiale. `cardBox` er for objekter der skal skille sig
  // ud (callout/choices/location). Målt 24/10-2026 mod DSH's tabel.
  card: { marginVertical: t.spacing.xs, gap: t.spacing.sm },
  // `leverance-status` (14/11-2026): status-kolonne med fast bredde, så
  // etiketterne står på linje uanset ordlængde.
  levRow: { flexDirection: 'row', gap: t.spacing.sm, alignItems: 'flex-start', paddingVertical: 4 },
  levStatus: { flexDirection: 'row', alignItems: 'center', gap: 4, minWidth: 86 },
  boxRaekke: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-start' },
  boxGrid: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-start' },
  cardBox: { backgroundColor: t.color.bg1, borderWidth: 1, borderColor: t.color.line, borderRadius: t.radius.lg, padding: t.spacing.md },
  callout: { flexDirection: 'row', alignItems: 'flex-start', borderLeftWidth: 3 },
  flex: { flex: 1, minWidth: 0 }, title: { color: t.color.fg1, fontWeight: '800', fontSize: 15, marginBottom: 4 },
  body: { color: t.color.fg2, lineHeight: 20 }, muted: { color: t.color.fg3, fontSize: 12 }, strong: { color: t.color.fg1, fontWeight: '700' },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: t.spacing.sm },
  stat: { minWidth: 120, flexGrow: 1, flexBasis: 130, backgroundColor: t.color.bg0, borderWidth: 1, borderColor: t.color.line, borderRadius: t.radius.md, padding: t.spacing.sm },
  value: { color: t.color.fg1, fontWeight: '800', fontSize: 20, marginVertical: 2 },
  timelineRow: { flexDirection: 'row', gap: t.spacing.sm, paddingBottom: t.spacing.sm },
  dot: { width: 11, height: 11, borderRadius: 6, borderWidth: 2, borderColor: t.color.fg3, marginTop: 4 },
  dotDone: { backgroundColor: t.color.ok, borderColor: t.color.ok }, dotCurrent: { borderColor: t.color.accent },
  tableRow: { flexDirection: 'row', borderBottomWidth: 1, borderColor: t.color.line },
  cell: { color: t.color.fg2, width: 150, padding: t.spacing.sm }, rowHead: { color: t.color.fg1, fontWeight: '700', width: 120 },
  button: { minHeight: 44, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 9, borderWidth: 1, borderColor: t.color.line, borderRadius: t.radius.md, backgroundColor: t.color.bg2 },
  buttonText: { color: t.color.fg1, fontWeight: '700' }, pressed: { opacity: .7 }, mapButton: { alignSelf: 'flex-start', marginTop: t.spacing.sm },
  controlFelter: { gap: t.spacing.sm },
  controlFelt: { gap: 4 },
  formInput: { minHeight: 44, borderWidth: 1, borderColor: t.color.line, borderRadius: t.radius.md, paddingHorizontal: 10, paddingVertical: 8, color: t.color.fg1, backgroundColor: t.color.bg2 },
  formFejl: { color: t.color.error, fontSize: 12 },
  visKnap: { alignSelf: 'flex-start', paddingVertical: 6 },
  fuldskaermRamme: { flex: 1, padding: t.spacing.md, backgroundColor: t.color.bg0 },
  controlSkinne: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  controlTrin: { minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: t.color.line, borderRadius: t.radius.md, backgroundColor: t.color.bg2 },
  controlTrinValgt: { borderColor: t.color.accent, backgroundColor: t.color.bg1 },
  controlTrinTekst: { color: t.color.fg2, fontSize: 13 },
  controlTrinTekstValgt: { color: t.color.fg1, fontWeight: '700' },
  // Katalogudvidelse (14/11-2026): keyvalue · progress · quote · code · tabs
  kvRaekke: { flexDirection: 'row', gap: t.spacing.sm, paddingVertical: 6, borderTopWidth: 1, borderColor: t.color.line },
  kvNoegle: { color: t.color.fg3, fontSize: 13, minWidth: 90 },
  kvVaerdi: { color: t.color.fg1 },
  progressPost: { gap: 4 },
  progressHoved: { flexDirection: 'row', justifyContent: 'space-between', gap: t.spacing.sm },
  progressBjaelke: { height: 7, borderRadius: 4, backgroundColor: t.color.bg2, overflow: 'hidden' },
  progressFyld: { height: 7, borderRadius: 4, backgroundColor: t.color.accent },
  // Tredje boelge (19/12-2026): gauge · heatmap · board
  gaugeRaekke: { flexDirection: 'row', flexWrap: 'wrap', gap: t.spacing.md },
  gaugePost: { alignItems: 'center', gap: 4, minWidth: 100 },
  heatRaekke: { flexDirection: 'row', alignItems: 'center', gap: 2 },
  heatNavn: { width: 56, color: t.color.fg2, fontSize: 12 },
  heatAkse: { flex: 1, color: t.color.fg3, fontSize: 10, textAlign: 'center' },
  heatCelle: { flex: 1, aspectRatio: 1, borderRadius: 2, backgroundColor: t.color.accent },
  heatTom: { backgroundColor: t.color.bg2, opacity: 0.5 },
  boardRaekke: { flexDirection: 'row', gap: t.spacing.sm, alignItems: 'flex-start' },
  boardKolonne: { width: 150, gap: 6, padding: 8, borderRadius: t.radius.md, backgroundColor: t.color.bg2 },
  boardHoved: { flexDirection: 'row', justifyContent: 'space-between', gap: 8 },
  boardPost: { padding: 6, borderRadius: 6, backgroundColor: t.color.bg1 },
  // Fjerde boelge (19/12-2026): tjekliste · soegetabel · kalender · netvaerk · kort
  checkPost: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, paddingVertical: 4 },
  checkBoks: { width: 18, height: 18, borderRadius: 4, borderWidth: 1, borderColor: t.color.line, alignItems: 'center', justifyContent: 'center', marginTop: 1 },
  checkBoksValgt: { backgroundColor: t.color.accent, borderColor: t.color.accent },
  checkKryds: { color: t.color.bg1, fontSize: 12, fontWeight: '700' },
  checkTekst: { color: t.color.fg1, fontSize: 14, flex: 1 },
  soegeFelt: { borderWidth: 1, borderColor: t.color.line, borderRadius: t.radius.md, paddingHorizontal: 10, paddingVertical: 6, color: t.color.fg1, backgroundColor: t.color.bg1, marginBottom: 8 },
  soegeRaekke: { flexDirection: 'row', gap: 8, paddingVertical: 6, borderTopWidth: 1, borderColor: t.color.line },
  soegeHoved: { color: t.color.fg3, fontSize: 12, fontWeight: '600', flex: 1 },
  soegeCelle: { color: t.color.fg1, fontSize: 13, flex: 1 },
  kalRaekke: { flexDirection: 'row', gap: 3 },
  kalUgedag: { flex: 1, color: t.color.fg3, fontSize: 10, textAlign: 'center', textTransform: 'uppercase' },
  kalGitter: { flexDirection: 'row', flexWrap: 'wrap', gap: 3 },
  kalDag: { width: '13.4%', minHeight: 38, padding: 3, borderRadius: 6, backgroundColor: t.color.bg2, alignItems: 'center' },
  kalDagMaerket: { borderWidth: 1, borderColor: t.color.accent },
  kalTal: { color: t.color.fg1, fontSize: 12 },
  kalNote: { color: t.color.accent, fontSize: 9, textAlign: 'center' },
  kortPunkt: { gap: 2, paddingVertical: 6, borderTopWidth: 1, borderColor: t.color.line },
  // Femte boelge (19/12-2026): gnistlinje · tal med retning · tom-tilstand · kilder · naeste skridt · dagsorden · kortvisning
  gnistPost: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  gnistNavn: { color: t.color.fg2, fontSize: 13, width: 84 },
  retningRaekke: { flexDirection: 'row', flexWrap: 'wrap', gap: t.spacing.md },
  retningPost: { gap: 2, minWidth: 110 },
  retningVaerdi: { color: t.color.fg1, fontSize: 20, fontWeight: '700' },
  retningDelta: { fontSize: 13 },
  skeleton: { gap: 7, marginVertical: 6 },
  skeletonBar: { height: 10, borderRadius: 5, backgroundColor: t.color.bg2 },
  skeletonBar2: { width: '82%' },
  skeletonBar3: { width: '61%' },
  kildePost: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, paddingVertical: 4 },
  kildeNr: { color: t.color.accent, fontSize: 13, fontWeight: '700' },
  kildeNavn: { color: t.color.fg1, fontSize: 13, textDecorationLine: 'underline' },
  agendaPost: { flexDirection: 'row', gap: 10, paddingVertical: 4 },
  agendaTid: { color: t.color.accent, fontSize: 13, fontWeight: '700', width: 52 },
  agendaTekst: { flex: 1, gap: 2 },
  pill: { minHeight: 36, justifyContent: 'center', paddingHorizontal: 12, borderWidth: 1, borderColor: t.color.line, borderRadius: 18, backgroundColor: t.color.bg1 },
  // quote: venstrekant i stedet for citationstegn — et uddrag, ikke pynt.
  quote: { marginVertical: t.spacing.xs, paddingLeft: t.spacing.md, borderLeftWidth: 3, borderColor: t.color.line, gap: 4 },
  quoteTekst: { color: t.color.fg1, fontStyle: 'italic', lineHeight: 21 },
  quoteKilde: { color: t.color.fg3, fontSize: 13, textDecorationLine: 'underline' },
  codeKasse: { marginVertical: t.spacing.xs, borderWidth: 1, borderColor: t.color.line, borderRadius: t.radius.md, backgroundColor: t.color.bg1, overflow: 'hidden' },
  codeHoved: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'baseline', gap: 8, paddingHorizontal: t.spacing.sm, paddingVertical: 8, borderBottomWidth: 1, borderColor: t.color.line },
  codeSti: { color: t.color.fg3, fontSize: 12 },
  codeLinje: { flexDirection: 'row', gap: 10, paddingHorizontal: t.spacing.sm },
  codeNr: { color: t.color.fg3, fontSize: 12, minWidth: 30, textAlign: 'right' },
  codeTekst: { color: t.color.fg2, fontSize: 12, fontFamily: 'monospace' },
  tabsListe: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: t.spacing.sm },
  tab: { minHeight: 36, justifyContent: 'center', paddingHorizontal: 12, borderWidth: 1, borderColor: t.color.line, borderRadius: t.radius.md, backgroundColor: t.color.bg1 },
  tabAktiv: { borderColor: t.color.accent, backgroundColor: t.color.bg2 },
  tabTekst: { color: t.color.fg2, fontSize: 13 },
  tabTekstAktiv: { color: t.color.fg1, fontWeight: '700' },
  tabsIndhold: { gap: t.spacing.sm },
  // Anden boelge (14/11-2026): table · chart · form · tree · diff
  tabelHovedCelle: { justifyContent: 'center', paddingHorizontal: t.spacing.sm, paddingVertical: 6, backgroundColor: t.color.bg1 },
  treeItem: { flexDirection: 'row', alignItems: 'baseline', gap: 8, paddingVertical: 2 },
  treeNavn: { color: t.color.fg2, fontFamily: 'monospace', fontSize: 13 },
  treeDir: { color: t.color.fg1, fontFamily: 'monospace', fontSize: 13, fontWeight: '700' },
  diffHoved: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'baseline', gap: 8 },
  diffLinje: { flexDirection: 'row', gap: 10, paddingHorizontal: t.spacing.sm },
  diffAdd: { backgroundColor: t.color.bg2 },
  diffDel: { backgroundColor: t.color.bg0 },
})
