import { ProactiveOpening } from './ProactiveOpening'
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { ApiConfig } from '../../lib/api'
import { getConnectors, startConnect, type Connector } from '../../lib/connectorsApi'
import { connectorIcon } from '../../lib/connectorIcon'
import { greetingFor } from '../../lib/greeting'
import { takePendingHint } from '../../lib/postConnect'
import { prepareExternalWindow } from '../../lib/host'

/** Returnerer null naar der slet ingen bro er (web-fanen) — ellers selve
 *  loeftet, saa kalderen kan se om browseren faktisk aabnede. */
/** Tom-session-skærm: tids-bevidst greeting + op til 3 connector-forslag (kun
 *  ikke-forbundne). Composeren gives som children, så den sidder under hilsenen
 *  (spec §3.4).
 *
 *  Companion — paritet hvor det er relevant, ikke 1:1 (Jarvis' bekymring 27/12-2026, Bjørns ja samme dag; demo jarvis-companion-v1.html):
 *  venstrestillet hilsen med luft og mint #84ecd0 i greeting.css, spejlet
 *  fra mobilens GreetingHero. Kun ægte data — tid (greeting.ts) og
 *  presence fra serveren (ProactiveOpening); intet opdigtet vejr/aftaler.
 *  PWA deler dette view, så alignment dækker begge flader. */
/** Chat: hukommelse og samtale — det fladen ER til. */
const CHAT_FORSLAG = [
  'Hvad talte vi om sidst?',
  'Hvad ved du om mig?',
  'Hvad har du lavet i dag?',
]

/** Code: de vaerktoejer der faktisk findes i code-scope. */
const KODE_FORSLAG = [
  'Brug explore til at finde hvor X håndteres',
  'Hvad står der i git-status lige nu?',
  'Hvad kan jeg fortryde? (checkpoint)',
]

export function GreetingHero({
  config, userName, onSuggest, mode = 'chat', children,
}: {
  config?: ApiConfig
  userName: string
  onSuggest?: (text: string) => void
  /** Hvilken flade man staar paa — afgoer hvilke forslag der giver mening. */
  mode?: 'chat' | 'code'
  children: ReactNode
}) {
  // Hilsen-random afklaret (Jarvis 27/12-2026): ikke ny ved hvert mount.
  // Deterministisk seed pr. dag + tidsbucket — samme hilsen ved genåbning
  // samme aften, variation fra dag til dag. Charmant uden at forvirre.
  const g = useMemo(() => {
    const now = new Date()
    const seed = Math.floor(now.getTime() / 86400000) * 8 + Math.floor(now.getHours() / 4)
    return greetingFor(now, seed)
  }, [])
  const [suggestions, setSuggestions] = useState<Connector[]>([])
  // Post-connect-hook (engangs): lige forbundet → tilbyd connector-specifikt forslag.
  const [hint, setHint] = useState<string | null>(null)
  const [forbindFejl, setForbindFejl] = useState('')
  useEffect(() => { setHint(takePendingHint()) }, [])

  // Samme fælde som composeren: `config` er et nyt objekt på hver render, så
  // effekten fyrede et connector-kald per render — og under en tur re-rendres
  // fladen per stream-event. Målt 11/11-2026: 1.088 kald på ét minut.
  // Guarden er de primitive værdier, ikke objektets identitet.
  const connForsoegtRef = useRef<string | null>(null)
  const _connBase = config?.apiBaseUrl
  const _connToken = config?.authToken
  useEffect(() => {
    if (!_connBase) return
    const noegle = `${_connBase}|${_connToken ?? ''}`
    if (connForsoegtRef.current === noegle) return
    connForsoegtRef.current = noegle
    const cfg = { apiBaseUrl: _connBase, authToken: _connToken ?? null } as ApiConfig
    let cancelled = false
    void getConnectors(cfg)
      .then((list) => {
        if (cancelled) return
        // Kun IKKE-forbundne OAuth-apps — Gmail først. En app der er sat op én
        // gang forsvinder fra rækken: opsætningen er en engangs-handling, ikke
        // en fast del af skærmen (Bjørn 13/10-2026). Maks 3, så rækken bliver
        // et diskret hjørne og ikke en blok.
        const oauth = list.filter(
          (c) => c.kind === 'oauth' && c.status !== 'coming_soon' && !c.connected,
        )
        oauth.sort((a, b) => {
          if (a.id === 'gmail') return -1
          if (b.id === 'gmail') return 1
          return 0
        })
        setSuggestions(oauth.slice(0, 3))
      })
      .catch(() => { /* tom — ingen forslag er fint */ })
    return () => { cancelled = true }
  }, [_connBase, _connToken])

  // Codex' punkt 2 (21/9-2026): «Forbind» kunne fejle HELT tavst. Tre steder
  // kunne det gaa galt — ingen url, ingen bro, en browser der ikke aabnede —
  // og alle tre saa ens ud: intet skete. Det er den vaerste slags knap.
  const onConnect = async (c: Connector) => {
    if (!config || c.connected) return
    setForbindFejl('')
    const completeWindow = prepareExternalWindow()
    const url = await startConnect(config, c.id).catch(() => null)
    if (!url) {
      completeWindow(null)
      setForbindFejl(`${c.name} kunne ikke forberedes. Proev igen, eller gaa ind under Flere apps.`)
      return
    }
    if (!completeWindow(url)) {
      setForbindFejl(`Browseren åbnede ikke med ${c.name}. Tillad popups og prøv igen.`)
      return
    }
  }

  return (
    <div className="greeting-hero">
      {/* Ingen glyph og ingen ring: hilsenen ER tidspunktet, i ord.
          (Bjørn 13/10-2026: «det icon med sol og måne passer ikk rigtigt ind».) */}
      <div className="greeting-top">
        <div className="greeting-hello">{g.hello}, {userName}</div>
        <div className="greeting-line">{g.line}</div>
      </div>

      <ProactiveOpening config={config} />

      {hint && (
        <div className="greeting-hint">
          <span className="greeting-hint-text">{hint}</span>
          <button type="button" className="greeting-hint-yes" onClick={() => { onSuggest?.(hint); setHint(null) }}>Ja tak</button>
          <button type="button" className="greeting-hint-no" aria-label="Afvis" onClick={() => setHint(null)}>×</button>
        </div>
      )}

      {/* Mode-afhaengige startforslag (6/9-2026, Codex' punkt 9).
          Forslagene er ting Jarvis FAKTISK kan paa den flade — ikke
          inspiration. Et forslag der fejler naar man trykker paa det er
          vaerre end ingen forslag. */}
      {onSuggest && (
        <div className="greeting-starters">
          {(mode === 'code' ? KODE_FORSLAG : CHAT_FORSLAG).map((f) => (
            <button key={f} type="button" className="greeting-starter"
                    onClick={() => onSuggest(f)}>
              {f}
            </button>
          ))}
        </div>
      )}

      {children}

      <div className="greeting-connectors">
        {suggestions.length > 0 && (
          <div className="greeting-connectors-row">
            {suggestions.map((c) => {
              const Icon = connectorIcon(c.icon)
              return (
                <button
                  key={c.id}
                  type="button"
                  className="greeting-connector"
                  title={`Forbind ${c.name}`}
                  onClick={() => onConnect(c)}
                >
                  <span className="greeting-connector-icon"><Icon size={14} /></span>
                  <span className="greeting-connector-name">{c.name}</span>
                </button>
              )
            })}
          </div>
        )}
        {forbindFejl && (
          <p className="greeting-forbind-fejl" role="alert">{forbindFejl}</p>
        )}
      </div>
    </div>
  )
}
