/**
 * Eksport af en flade til HTML, JSON og Markdown. Ren logik — returnerer strenge.
 *
 * `spec` er den FÆRDIGE flade (fx `kompilérFlade(...).rod`): `{#each}`/`data` udfoldes ikke her.
 * Ikke-JSON-indhold (funktioner, NaN, cykler) kaster `TypeError`.
 *
 * ## HTML
 * Dokumentets markup og script er KONSTANTE. Det eneste der varierer er indholdet af
 * `<script type="application/json">`, hvor hvert `<` står som `<` — samme greb som
 * `core/services/widget_dokument.py::_data_tag`. Scriptet tegner med `textContent`, så en
 * streng i dataene aldrig bliver til markup. En `html`-flade vises derfor som kildetekst.
 */
import { erJsonObjekt, frysSpec, type FladeSpec, type JsonVaerdi } from './fladeRevisioner'

export const EKSPORT_SKEMA = 'jarvis-flade'
export const EKSPORT_SKEMAVERSION = 1

/** Tegn for tegn sandkassens politik (`CSP` i `widget_dokument.py`); testen holder dem ens. */
export const EKSPORT_CSP =
  "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; " +
  "media-src data:; font-src data:; form-action 'none'; base-uri 'none'"

/** Nøgler sorteres, så samme flade altid giver samme bytes. */
function sorteret(v: JsonVaerdi): JsonVaerdi {
  if (Array.isArray(v)) return v.map(sorteret)
  if (!erJsonObjekt(v)) return v
  const o = v as Record<string, JsonVaerdi>
  return Object.fromEntries(Object.keys(o).sort().map((k) => [k, sorteret(o[k] as JsonVaerdi)]))
}

/** Gyldig JSON uden de tegn der betyder noget for en HTML-parser eller for JS-linjeskift. */
function sikkerJson(v: JsonVaerdi, indryk?: number): string {
  return JSON.stringify(sorteret(v), null, indryk).replace(
    /[<\u2028\u2029]/g,
    (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, '0')}`,
  )
}

export function eksportérSomJson(spec: FladeSpec): string {
  return sikkerJson({ skema: EKSPORT_SKEMA, skemaversion: EKSPORT_SKEMAVERSION, spec: frysSpec(spec) }, 2)
}

const TEGNER = `(function () {
  var spec = JSON.parse(document.getElementById('jarvis-data').textContent);
  function el(navn, tekst) {
    var e = document.createElement(navn);
    if (tekst !== undefined) e.textContent = tekst;
    return e;
  }
  function tegn(v) {
    if (v === null || typeof v !== 'object') return el('span', String(v));
    if (Array.isArray(v)) {
      var ol = el('ol');
      v.forEach(function (x) { ol.appendChild(el('li')).appendChild(tegn(x)); });
      return ol;
    }
    var dl = el('dl');
    Object.keys(v).forEach(function (k) {
      dl.appendChild(el('dt', k));
      dl.appendChild(el('dd')).appendChild(tegn(v[k]));
    });
    return dl;
  }
  function tabel(hoved, raekker) {
    var t = el('table');
    var h = t.appendChild(el('tr'));
    hoved.forEach(function (c) { h.appendChild(el('th', String(c))); });
    raekker.forEach(function (r) {
      var tr = t.appendChild(el('tr'));
      r.forEach(function (c) { tr.appendChild(el('td')).appendChild(tegn(c)); });
    });
    return t;
  }
  var rod = document.getElementById('flade');
  if (typeof spec.title === 'string' && spec.title) {
    document.title = spec.title;
    rod.appendChild(el('h1', spec.title));
  }
  var cols = spec.columns, rows = spec.rows;
  if (spec.type === 'table' && Array.isArray(cols) && Array.isArray(rows) && rows.every(Array.isArray)) {
    rod.appendChild(tabel(cols, rows));
  } else if (spec.type === 'comparison' && Array.isArray(cols) && Array.isArray(rows) &&
      rows.every(function (r) { return r && Array.isArray(r.values); })) {
    rod.appendChild(tabel([''].concat(cols), rows.map(function (r) { return [r.label].concat(r.values); })));
  } else {
    rod.appendChild(tegn(spec));
  }
})();`

export function eksportérSomHtml(spec: FladeSpec): string {
  return [
    '<!doctype html>',
    '<html lang="da"><head><meta charset="utf-8">',
    '<meta name="viewport" content="width=device-width, initial-scale=1">',
    `<meta http-equiv="Content-Security-Policy" content="${EKSPORT_CSP}">`,
    '<title>Eksporteret flade</title>',
    '<style>',
    '  :root { color-scheme: light dark; }',
    '  body { font: 14px/1.5 system-ui, sans-serif; margin: 24px; }',
    '  table { border-collapse: collapse; }',
    '  th, td { border: 1px solid #8884; padding: 4px 8px; text-align: left; vertical-align: top; }',
    '  span { white-space: pre-wrap; }',
    '</style>',
    '</head><body>',
    '<main id="flade"></main>',
    `<script type="application/json" id="jarvis-data">${sikkerJson(frysSpec(spec))}</script>`,
    `<script>${TEGNER}</script>`,
    '</body></html>',
    '',
  ].join('\n')
}

/** En værdi der kan stå i én linje/celle. `null` = kan ikke, og så gætter vi ikke. */
function md(v: unknown): string | null {
  if (v === undefined || v === null) return ''
  if (typeof v !== 'string' && typeof v !== 'number' && typeof v !== 'boolean') return null
  return String(v)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/[\\`*_[\]|#~]/g, '\\$&')
    .replace(/[\r\n\u2028\u2029]+/g, ' ')
    .trim()
    // Ellers ville teksten selv starte en ny liste inde i punktet.
    .replace(/^([-+])/, '\\$1')
    .replace(/^(\d+)([.)])/, '$1\\$2')
}

function mdAlle(vaerdier: readonly unknown[]): string[] | null {
  const ud = vaerdier.map(md)
  return ud.every((x): x is string => x !== null) ? ud : null
}

function mdTabel(hoved: readonly unknown[], raekker: readonly (readonly unknown[])[]): string | null {
  const h = mdAlle(hoved)
  if (!h || h.length === 0) return null
  const linjer = [`| ${h.join(' | ')} |`, `| ${h.map(() => '---').join(' | ')} |`]
  for (const raekke of raekker) {
    // En række med et andet antal celler ville tavst miste indhold i Markdown.
    const celler = raekke.length === h.length ? mdAlle(raekke) : null
    if (!celler) return null
    linjer.push(`| ${celler.join(' | ')} |`)
  }
  return linjer.join('\n')
}

/** Listetyperne: hvilke felter hvert punkt har, i den rækkefølge de skrives. */
const LISTER: Readonly<Record<string, readonly string[]>> = {
  keyvalue: ['key', 'value', 'detail'],
  stats: ['label', 'value', 'detail'],
  timeline: ['time', 'title', 'detail', 'status'],
  progress: ['label', 'value', 'max', 'detail'],
  'leverance-status': ['label', 'status', 'bevis'],
}

/** Typenavnet renses, så det ikke kan lukke kommentaren (`-->`). */
const kommentar = (tekst: string): string => `<!-- ${tekst} -->`
const renNavn = (s: unknown): string => String(s).replace(/[^\p{L}\p{N}_]+/gu, '-').slice(0, 60)

const kanIkke = (type: unknown): string =>
  kommentar(`Fladen af typen "${renNavn(type)}" kan ikke repræsenteres som Markdown. Brug HTML- eller JSON-eksport.`)

function udeladt(o: Record<string, unknown>, kendte: readonly string[]): string[] {
  return Object.keys(o).filter((k) => !kendte.includes(k)).map(renNavn)
}

function mdKrop(spec: Record<string, unknown>): { tekst: string; udeladte: string[] } | null {
  const type = String(spec.type)
  const { columns, rows, items, children } = spec

  if (type === 'table') {
    if (!Array.isArray(columns) || !Array.isArray(rows) || !rows.every(Array.isArray)) return null
    const tekst = mdTabel(columns, rows as unknown[][])
    return tekst === null ? null : { tekst, udeladte: udeladt(spec, ['type', 'title', 'columns', 'rows']) }
  }

  if (type === 'comparison') {
    if (!Array.isArray(columns) || !Array.isArray(rows)) return null
    if (!rows.every((r) => erJsonObjekt(r) && Array.isArray(r.values))) return null
    const poster = rows as Array<Record<string, unknown> & { values: unknown[] }>
    const tekst = mdTabel(['', ...columns], poster.map((r) => [r.label, ...r.values]))
    if (tekst === null) return null
    const udeladte = udeladt(spec, ['type', 'title', 'columns', 'rows'])
    for (const r of poster) udeladte.push(...udeladt(r, ['label', 'values']))
    return { tekst, udeladte }
  }

  const felter = Object.hasOwn(LISTER, type) ? LISTER[type] : undefined
  if (felter) {
    if (!Array.isArray(items) || !items.every(erJsonObjekt)) return null
    const udeladte = udeladt(spec, ['type', 'title', 'items'])
    const linjer: string[] = []
    for (const post of items as Record<string, unknown>[]) {
      const dele = mdAlle(felter.map((f) => post[f]))
      if (!dele) return null
      linjer.push(`- ${felter.flatMap((f, i) => (dele[i] ? [`${f}: ${dele[i]}`] : [])).join(' · ')}`)
      udeladte.push(...udeladt(post, felter))
    }
    return { tekst: linjer.join('\n'), udeladte }
  }

  if (type === 'box') {
    if (!Array.isArray(children) || !children.every(erJsonObjekt)) return null
    // Et barn der ikke kan repræsenteres får sin egen kommentar; søskende bevares.
    const tekst = (children as Record<string, unknown>[]).map((c) => mdFlade(c, 3)).join('\n\n')
    return { tekst, udeladte: udeladt(spec, ['type', 'title', 'children', 'retning']) }
  }

  return null
}

function mdFlade(spec: Record<string, unknown>, niveau: number): string {
  const krop = mdKrop(spec)
  const titel = md(spec.title)
  const dele = titel ? [`${'#'.repeat(niveau)} ${titel}`] : []
  if (!krop) return [...dele, kanIkke(spec.type)].join('\n\n')
  dele.push(krop.tekst)
  const udeladte = [...new Set(krop.udeladte)]
  if (udeladte.length > 0) dele.push(kommentar(`Felter udeladt i Markdown: ${udeladte.join(', ')}`))
  return dele.join('\n\n')
}

export function eksportérSomMarkdown(spec: FladeSpec): string {
  return `${mdFlade(frysSpec(spec), 2)}\n`
}
