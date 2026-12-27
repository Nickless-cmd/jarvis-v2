import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { CodeBlock } from './CodeBlock'

/** Bærer «er denne blok stadig levende?» ned til diagrammet.
 *
 *  Context og ikke en prop, fordi `KOMPONENTER` i MarkdownRenderer er en
 *  modul-konstant med vilje: et nyt `components`-objekt ved hver render ville
 *  få react-markdown til at bygge hele træet om, også de frosne blokke. En
 *  context lader objektet stå stille mens værdien følger med ned. */
export const MermaidStreamingContext = createContext(false)

/** Mermaid er ~4 MB. Den loades først når et diagram faktisk skal tegnes —
 *  ellers betaler hver desk-opstart for et bibliotek de fleste svar ikke rører. */
let mermaidModul: Promise<typeof import('mermaid')> | null = null

function hentMermaid(): Promise<typeof import('mermaid')> {
  if (!mermaidModul) {
    mermaidModul = import('mermaid').then((m) => {
      m.default.initialize({
        startOnLoad: false,
        theme: 'dark',
        // Vi indsætter mermaid's EGEN SVG med dangerouslySetInnerHTML.
        // strict saniterer labels/klik-handlere i det output, så en
        // fjendtlig diagram-titel ikke bliver en script-vektor.
        securityLevel: 'strict',
      })
      return m
    })
  }
  return mermaidModul
}

/** Mermaid lægger loopende CSS-animationer i sit output (kant-flow, puls).
 *  De kører for evigt og stjæler opmærksomhed i en samtale der står stille.
 *
 *  **Reglen SKAL scopes til diagrammets eget id.** En `<style>` inde i et
 *  INLINE svg er ikke scopet til svg'en — den er et dokument-niveau stylesheet
 *  som alle andre. Et bart `* { animation: none !important }` dér slog derfor
 *  hver animation og transition i HELE desk ud, og `!important` gjorde den
 *  uovervindelig. Bjørn så det med det samme på 0.6.202: «desk animationer er
 *  stuck dem alle sammen på det nye build». Fejlen var usynlig i test, fordi
 *  ingen test renderer et diagram OG en animation i samme dokument.
 *
 *  `id` er `mermaid-<base36>` og dermed en gyldig CSS-identifikator. */
function udenAnimation(svg: string, id: string): string {
  return svg.replace(
    /(<style[^>]*>)/,
    `$1#${id} * { animation: none !important; transition: none !important; }`,
  )
}

/** Zoom-grænser for diagrammet. `1` betyder TILPAS — ikke «100 % af den
 *  naturlige bredde» — se `anvendZoom`. */
const ZOOM_MIN = 0.5
const ZOOM_MAX = 3
const ZOOM_TRIN = 1.25

const klampZoom = (n: number) =>
  Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Number(n.toFixed(3))))

/** Fuldbredde-kolon: tegnes som kolon, parses ikke som grammatik-token. */
const FULDBREDDE_KOLON = '：'

/** Et klokkeslæt (`HH:mm`, evt. med sekunder) og en dato, evt. med
 *  klokkeslæt. Med `dateFormat HH:mm` er klokkeslæt opgavernes start/slut,
 *  og deres kolon er IKKE grammatik — den må aldrig renses væk. */
const GANTT_TID = '\\d{1,2}:\\d{2}(?::\\d{2})?'
const GANTT_DATO_TID = `(?:\\d{4}-\\d{2}-\\d{2}(?:[ ]${GANTT_TID})?|${GANTT_TID})`
const GANTT_VARIGHED = '\\d+(?:\\.\\d+)?\\s*(?:ms|[dwmyhs])'
const GANTT_ID = '[A-Za-z_][A-Za-z0-9_-]*'

/** Hele metadata-delen efter en gantt-opgaves kolon, forankret i begge
 *  ender: status-flag, så enten `after <id>`, `<id>, start, slut`,
 *  `start, slut` eller en varighed. Forankringen er pointen — den afgør
 *  HVILKEN kolon der er metadata-kolonnet. Den gamle regel tog den SIDSTE
 *  kolon på linjen, så `QA :t2, 10:00, 11:15` fik alle sine kolonner
 *  (også klokkeslætets og metadataens) skiftet til fuldbredde, og et
 *  gyldigt diagram blev ødelagt af rensningen selv. */
const GANTT_METADATA_LINJE = new RegExp(
  '^\\s*(?:(?:done|active|crit|milestone)\\s*,\\s*)*' +
    `(?:after\\s+${GANTT_ID}(?:\\s*,\\s*(?:${GANTT_DATO_TID}|${GANTT_VARIGHED}))?` +
    `|${GANTT_ID}\\s*,\\s*(?:${GANTT_DATO_TID}|${GANTT_VARIGHED})` +
    `(?:\\s*,\\s*(?:${GANTT_DATO_TID}|${GANTT_VARIGHED}))?` +
    `|${GANTT_DATO_TID}(?:\\s*,\\s*(?:${GANTT_DATO_TID}|${GANTT_VARIGHED}))?` +
    `|${GANTT_VARIGHED})` +
    '\\s*$',
  'i',
)

/** Løs metadata-genkendelse til fallback: status, dato, klokkeslæt,
 *  varighed eller `after` et sted efter kolonnet. */
const GANTT_METADATA = new RegExp(
  `\\b(?:done|active|crit|milestone|after)\\b|\\d{4}-\\d{2}-\\d{2}|${GANTT_TID}|\\d+\\s*(?:ms|[dwmyhs])\\b`,
)

/** Uescapede koloner i gantt-titler/sektioner/opgavenavne → fuldbredde.
 *
 *  Kendt fejl (companion-paritet, 27/12-2026): modellen skriver naturligt
 *  `title Plan: Q1` eller `Review: kode :a1, 2026-01-01, 3d`, men i
 *  gantt-grammatikken starter kolonnet opgavens metadata, så mermaid
 *  afviser hele diagrammet og blokken falder tilbage til rå kode.
 *  Tekst-kolonner renses; metadata-kolonnet på en opgavelinje står urørt.
 *  Det findes som den første kolon, hvor resten af linjen ER metadata —
 *  ikke som den sidste kolon, for med `dateFormat HH:mm` er den sidste
 *  kolon klokkeslætets (`QA :t2, 10:00, 11:15` er gyldig og skal stå helt
 *  urørt). Genkendes metadataen ikke af den strenge regel, bruges en
 *  løsere: den sidste kolon, der ikke sidder inde i et klokkeslæt (ciffer
 *  på begge sider), og hvor resten indeholder metadata. Kun gantt røres.
 *
 *  Samme regel server-side i `rens_gantt_kolonner`
 *  (core/services/mermaid_render.py), fordi mobilens diagram rendres dér.
 *  Ændres reglen her, skal den ændres dér — testene bruger samme eksempler. */
export function rensGanttKolonner(kilde: string): string {
  const linjer = kilde.split('\n')
  const foerste = linjer.map((ln) => ln.trim()).find((ln) => ln.length > 0) ?? ''
  if (!foerste.toLowerCase().startsWith('gantt')) return kilde
  return linjer
    .map((ln) => {
      const strippet = ln.trim()
      if (/^(title|section)\b/i.test(strippet)) {
        return ln.replace(/:/g, FULDBREDDE_KOLON)
      }
      if (
        !ln.includes(':') ||
        /^(dateformat|axisformat|tickinterval|excludes|includes|todaymarker|weekday|weekend|%%)/i.test(strippet)
      ) {
        return ln
      }
      const kolonner = [...ln].flatMap((tegn, i) => (tegn === ':' ? [i] : []))
      // Metadata-kolonnet: første kolon hvor resten af linjen er metadata.
      // Tekst-kolonner før det renses; metadataen (inkl. klokkeslætets
      // kolonner) står urørt.
      let valgt = kolonner.find((i) => GANTT_METADATA_LINJE.test(ln.slice(i + 1)))
      if (valgt === undefined) {
        // Løsere fallback til metadata den strenge regel ikke kender (fx
        // et id der starter med et ciffer): sidste kolon der ikke sidder
        // inde i et klokkeslæt, med metadata efter sig.
        valgt = [...kolonner]
          .reverse()
          .find(
            (i) =>
              !(
                i > 0 &&
                i < ln.length - 1 &&
                /\d/.test(ln[i - 1] ?? '') &&
                /\d/.test(ln[i + 1] ?? '')
              ) && GANTT_METADATA.test(ln.slice(i + 1)),
          )
      }
      if (valgt === undefined) return ln.replace(/:/g, FULDBREDDE_KOLON)
      return (
        ln.slice(0, valgt).replace(/:/g, FULDBREDDE_KOLON) + ':' + ln.slice(valgt + 1)
      )
    })
    .join('\n')
}

/** Modul-niveau: overlever StrictMode's dobbelt-mount og remounts uden flicker.
 *  Værdi `null` = «denne kilde kan ikke parses» — så prøver vi ikke igen. */
const svgCache = new Map<string, string | null>()

function erFejlet(code: string): boolean {
  return svgCache.has(code) && svgCache.get(code) === null
}

/** Mermaid-diagram, lazy-loaded og kun tegnet når blokken er færdig.
 *
 *  Under streaming vises en placeholder i stedet for et halvt diagram: en
 *  uafsluttet fence kan ikke parses, og et forsøg ville skifte blokken fra
 *  kode til diagram midt i turen. Kan kilden ikke parses, falder vi tilbage
 *  til en rå kodeblok — et dårligt diagram bliver kode, ikke en tom rude. */
export function MermaidBlock({ code }: { code: string }) {
  const streaming = useContext(MermaidStreamingContext)
  const [svg, setSvg] = useState<string | null>(() => svgCache.get(code) ?? null)
  const [fejlet, setFejlet] = useState(() => erFejlet(code))

  useEffect(() => {
    if (streaming) return

    if (svgCache.has(code)) {
      const cachet = svgCache.get(code) ?? null
      setSvg(cachet)
      setFejlet(cachet === null)
      return
    }

    let alive = true
    // Unikt id: mermaid's render skriver til DOM'en under dette navn, og to
    // diagrammer med samme id kolliderer i StrictMode's dobbelt-mount.
    const id = `mermaid-${Math.random().toString(36).slice(2)}`
    hentMermaid()
      .then((m) => m.default.render(id, rensGanttKolonner(code)))
      .then(({ svg: tegnet }) => {
        const ren = udenAnimation(tegnet, id)
        svgCache.set(code, ren)
        if (alive) {
          setSvg(ren)
          setFejlet(false)
        }
      })
      .catch(() => {
        svgCache.set(code, null)
        if (alive) setFejlet(true)
      })
    return () => {
      alive = false
    }
  }, [code, streaming])

  const beholder = useRef<HTMLDivElement | null>(null)
  const [zoom, setZoom] = useState(1)
  // Diagrammets EGEN bredde, læst fra dets viewBox. Uden den kan vi hverken
  // tilpasse eller zoome meningsfuldt — en procent-sats ville betyde noget
  // forskelligt for hvert diagram.
  const [naturlig, setNaturlig] = useState(0)

  const saetZoom = useCallback((n: number) => setZoom(klampZoom(n)), [])

  useEffect(() => {
    const el = beholder.current?.querySelector('svg')
    if (!el) {
      setNaturlig(0)
      return
    }
    const vb = (el.getAttribute('viewBox') || '').trim().split(/[\s,]+/).map(Number)
    const bredde = vb.length === 4 ? vb[2] : undefined
    setNaturlig(
      typeof bredde === 'number' && Number.isFinite(bredde) && bredde > 0 ? bredde : 0,
    )
  }, [svg])

  /** Zoom anvendes som en EKSPLICIT bredde på SVG'en, ikke som en transform.
   *
   *  `zoom === 1` er TILPAS: `width: 100%` fylder fladen, og `max-width`
   *  begrænser op-skaleringen til 2× diagrammets egen bredde. Uden loftet
   *  ville et lille diagram blive blæst op til mange gange sin egen tekst.
   *
   *  Mermaid sætter selv `style="max-width: <naturlig>px"` på sit output, og
   *  en inline-stil slår vores stylesheet — derfor SKAL vi overskrive den her.
   *  Det var fejlen 10/12: diagrammet stod fast på 323 px i en 1280 px kolonne.
   *
   *  `min()` bruges ikke: jsdom kaster den væk, og så kunne testen ikke måle
   *  noget. `width: 100%` + `max-width: <px>` giver præcis samme resultat. */
  useEffect(() => {
    const el = beholder.current?.querySelector('svg')
    if (!el) return
    if (zoom === 1) {
      el.style.width = '100%'
      el.style.maxWidth = naturlig > 0 ? `${Math.round(naturlig * 2)}px` : '100%'
    } else {
      el.style.maxWidth = 'none'
      el.style.width = naturlig > 0 ? `${Math.round(naturlig * zoom)}px` : `${zoom * 100}%`
    }
    el.style.height = 'auto'
  }, [svg, zoom, naturlig])

  // Ctrl/⌘ + hjul zoomer, som i enhver anden dokumentvisning. Reacts egen
  // onWheel er passiv, så preventDefault virker ikke — lytteren skal til
  // elementet selv.
  useEffect(() => {
    const el = beholder.current
    if (!el) return
    const paaHjul = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return
      e.preventDefault()
      setZoom((z) => klampZoom(z * (e.deltaY < 0 ? 1.12 : 1 / 1.12)))
    }
    el.addEventListener('wheel', paaHjul, { passive: false })
    return () => el.removeEventListener('wheel', paaHjul)
  }, [svg])

  if (streaming || (!svg && !fejlet)) {
    return (
      <div className="mermaid-block mermaid-pending">
        <span className="mermaid-pending-tekst">diagram tegnes…</span>
      </div>
    )
  }

  if (fejlet || !svg) return <CodeBlock code={code} lang="mermaid" />

  const niveau = zoom === 1 ? 'tilpas' : `${Math.round(zoom * 100)} %`

  return (
    <div className="mermaid-block">
      <div className="mermaid-zoom-bar">
        <button
          type="button"
          onClick={() => saetZoom(zoom / ZOOM_TRIN)}
          disabled={zoom <= ZOOM_MIN}
          aria-label="Zoom ud"
          title="Zoom ud"
        >
          −
        </button>
        <button
          type="button"
          className="mermaid-zoom-niveau"
          onClick={() => setZoom(1)}
          aria-label="Tilpas diagrammet til bredden"
          title="Tilpas til bredden"
        >
          {niveau}
        </button>
        <button
          type="button"
          onClick={() => saetZoom(zoom * ZOOM_TRIN)}
          disabled={zoom >= ZOOM_MAX}
          aria-label="Zoom ind"
          title="Zoom ind"
        >
          +
        </button>
      </div>
      <div
        className="mermaid-viewport"
        ref={beholder}
        // Mermaid's EGET SVG-output af diagram-kilden — bibliotekets tilsigtede
        // API, ikke model-leveret HTML. Samme begrundelse som CodeBlock's Shiki.
        dangerouslySetInnerHTML={{ __html: svg }}
      />
    </div>
  )
}

/** Test-søm. Egenskaben «reglen er scopet» kan ikke måles gennem en render:
 *  mermaid er 4 MB og lazy, og ingen test renderer et diagram OG en animation
 *  i samme dokument — det var præcis derfor 0.6.202 slap igennem. */
export const udenAnimationForTest = udenAnimation
