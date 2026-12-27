import { useEffect, useRef, useState, type ReactNode } from 'react'
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react'

export function WebSidebarFrame({
  web,
  sidebar,
  children,
  foldet = false,
  onFold,
}: {
  web: boolean
  sidebar: ReactNode
  children: ReactNode
  /** Panelet foldet sammen. Naar `onFold` er sat, er dette den ENE kilde for
   *  begge flader — ogsaa PWA'ens. Uden den er rammen sin egen herre. */
  foldet?: boolean
  /** Saettes af kalderen (App), saa PWA'ens toggle og `Sidebar`s fold-knap
   *  rammer samme tilstand. Uden den falder rammen tilbage til egen state. */
  onFold?: () => void
}) {
  // Bjørn 18/10-2026: «side panel skal i ui være foldet ud, men i pwa være
  // foldet ind».
  //
  // Det er BUILDET der afgør det, ikke skærmbredden. Desk-fladen (ikke-web)
  // returnerer nedenfor med panelet fast på plads — der findes ingen toggle.
  // PWA'en starter derimod ALTID foldet ind, også når browseren er 1920px bred.
  //
  // Første forsøg bandt det til `max-width: 600px` med den begrundelse at
  // fladerne deler render og derfor kun kunne skelnes på plads. Målt i browseren
  // 18/10-2026 stod panelet så ÅBENT på en bred skærm — stik imod instruksen.
  // Pladsen bestemmer stadig OM panelet ligger oven på indholdet eller står som
  // kolonne (det gør CSS'ens media query i styles/web-sidebar.css), men ikke om
  // det starter åbent.
  // 4/12-2026 (Bjoern): «2 iconer til fold. det oeverste virker og det nederste
  // goer ikke». Aarsagen var at web-grenen holdt sin EGEN `open`, mens
  // `Sidebar`s fold-knap kaldte `onFold` — som skrev til en tilstand denne gren
  // aldrig laeste. Knappen stod derfor i panelet uden at kunne noget. Nu er der
  // een kilde: kalderen ejer `foldet`, og uden en kalder er rammen sin egen
  // herre med PWA'ens start-tilstand (foldet ind).
  const [egenFoldet, setEgenFoldet] = useState(true)
  const erFoldet = onFold ? foldet : egenFoldet
  const open = !erFoldet
  // Bevar bl.a. rulleposition efter første åbning i den styrede ramme.
  const [visited, setVisited] = useState(false)
  useEffect(() => { if (web && onFold && open) setVisited(true) }, [web, onFold, open])
  const fold = () => {
    if (onFold) onFold()
    else setEgenFoldet((f) => !f)
  }
  const slotRef = useRef<HTMLDivElement>(null)

  // PWA: når panelet er åbent, lukker et tryk UDENFOR det — på alle bredder
  // (Bjørn 18/10-2026: «når man trykker uden for panelet når det åbent skal den
  // lukke i pwa»). Under 600px ligger det oven på indholdet; over det står det
  // som kolonne. Lukke-adfærden er den samme, for det er brugerens tryk der
  // skal lukke det, ikke et layout-tilfælde.
  //
  // 12/11-2026 (Bjørn): «i web buildt skal venstre panel ikk forsvinde naar man
  // trykker uden for som det goer i pwa mobil view». Derfor er det nu
  // SKAERMBREDDEN der afgoer, ikke bare `web`: under 600px ligger panelet oven
  // paa indholdet (CSS-media-queryen), saa et tryk udenfor ER et tryk paa
  // samtalen og skal lukke. Over 600px staar det som kolonne ved siden af —
  // der er et tryk i chatten ikke en anmodning om at lukke panelet.
  useEffect(() => {
    if (!web || !open) return
    if (typeof window === 'undefined' || !window.matchMedia) return
    const mobil = window.matchMedia('(max-width: 600px)')
    const udenfor = (event: PointerEvent) => {
      if (!mobil.matches) return
      const slot = slotRef.current
      if (!slot || slot.contains(event.target as Node)) return
      if (onFold) onFold()
      else setEgenFoldet(true)
    }
    document.addEventListener('pointerdown', udenfor)
    return () => document.removeEventListener('pointerdown', udenfor)
  }, [web, open, onFold])

  // Desk (Bjørn 4/12-2026): panelet kan foldes sammen til en 44 px-skinne,
  // samme bredde som PWA'ens `web-sidebar-closed`. Klassen ligger paa samme
  // gitter som PWA'en bruger, saa de to flader folder ens.
  if (!web) {
    return (
      <div className={`window${foldet ? ' desk-sidebar-foldet' : ''}`}>
        {sidebar}
        {children}
      </div>
    )
  }

  // Den ydre knap er kun til stede naar panelet er lukket, eller naar panelet
  // ikke selv har en fold-knap. Panelets top-padding hoerer til den knap — er
  // den ikke der, er luften oven over panelet bare tomt rum (Bjoern 4/12-2026:
  // «toppen af venstre panel skal helt op»). Klassen baerer den betingelse, saa
  // CSS'en ikke skal gaette den.
  const visYdreKnap = !open || !onFold

  return (
    <div className={`window web-sidebar-${open ? 'open' : 'closed'}`}>
      <div
        className={`web-sidebar-slot${visYdreKnap ? ' har-ydre-knap' : ''}`}
        ref={slotRef}
      >
        {/* 4/12-2026 (Bjoern): «der er stadig 2 fold ikoner ... der skal kun
            vaere et». Naar panelet er AABENT og `Sidebar` selv har en fold-knap
            (`onFold` sat), er den inde i panelet den ene — den ydre ville vaere
            nr. to paa samme skaerm. Er panelet LUKKET, vises `Sidebar` ikke i
            DOM'en, saa den ydre knap SKAL blive: den er den eneste vej tilbage. */}
        {visYdreKnap && (
          <button
            type="button"
            className="web-sidebar-toggle"
            aria-label={open ? 'Luk sidepanel' : 'Åbn sidepanel'}
            aria-expanded={open}
            title={open ? 'Luk sidepanel' : 'Åbn sidepanel'}
            onClick={fold}
          >
            {open ? <PanelLeftClose size={18} /> : <PanelLeftOpen size={18} />}
          </button>
        )}
        {(open || visited) && (
          <div className="web-sidebar-content" style={open ? undefined : { display: 'none' }}>{sidebar}</div>
        )}
      </div>
      {children}
    </div>
  )
}
