import { useCallback, useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import type { ApiConfig } from '../../lib/api'
import {
  getKommentarer, opdaterSideTask, sendKommentar, setSideTaskStatus,
  type AutonomiMode, type SideTask, type SideTaskKommentar,
} from '../../lib/sideTasksApi'
import '../../styles/side-opgave-dialog.css'

/**
 * Én sideopgave — læst, redigeret, kommenteret, styret.
 *
 * ## Historik
 *
 * 6/12-2026, første udgave: Bjørn: «Jeg kan stadig ikk trykke på en side
 * opgave i tasks sektionen?» — `<li className="miljoe-task-row">` havde ingen
 * `onClick`, så et tryk gjorde ingenting. Boksen blev bygget som ren LÆSNING.
 *
 * Samme dag, anden runde: «side opgave modal som du bygget mangler mulighed
 * for at læse og redigere eller commentere på opgaven. Eller sætte state på
 * opgaven eller sende en agenten via tasks på en specifik opgave direkt fra
 * modal og selvfølgelig slet knappen i modal mangler». Alle fem findes nu —
 * og det er den RIGTIGE grund til at boksen findes: en opgave man kun kan
 * kigge på, er en liste man stadig skal ud af for at bruge.
 *
 * ## Hvorfor redigering er en TILSTAND og ikke en anden boks
 *
 * `SideOpgaveDialog` kan redigere, men den åbner med felterne klar til
 * ændring. Et tryk på en række betyder «vis mig den». Derfor: læsning som
 * standard, og en «Redigér»-knap der skifter SAMME boks til formular. To
 * bokse ville betyde at man mister hvad man var i gang med.
 *
 * ## Hvorfor «Afvis» kræver en grund
 *
 * `dismissed` er TERMINAL — `resolve` nægter at genåbne. Krydset i chatkortet
 * kaldte engang `dismissed`, og fire klik i et hjørne afskrev fire opgaver
 * permanent (målt 8/10). Serveren afviser i dag en lukning uden sin grund:
 * `completed` kræver hvad der blev gjort, `dismissed` hvorfor den ikke skal
 * løses. Knappen her hedder «Afvis», ikke «Slet», fordi det er hvad den gør.
 *
 * Formen er den samme som `.sod` — se `side-opgave-dialog.css` for hvorfor
 * `position: fixed; inset: 0; margin: auto` er nødvendigt.
 */

const STATUS_TEKST: Record<string, string> = {
  pending: 'Venter',
  queued: 'I kø',
  activated: 'Starter',
  running: 'Kører',
  paused: 'Pauset',
  blocked: 'Blokeret',
  failed: 'Fejlet',
  completed: 'Færdig',
  dismissed: 'Fjernet',
}

/** Statusser der kan sættes manuelt herfra. `completed`/`dismissed` har egne
 *  knapper fordi de kræver bevis/grund — de må ikke kunne rammes ved et uheld. */
const STYRING: Array<{ status: 'paused' | 'queued'; tekst: string }> = [
  { status: 'paused', tekst: 'Sæt på pause' },
  { status: 'queued', tekst: 'Sæt i kø' },
]

function naar(iso?: string): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString('da-DK', {
    day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}

export function SideOpgaveDetalje({
  opgave: startOpgave, config, onClose, onTildel, onAendret, kunLukning,
}: {
  opgave: SideTask
  config?: ApiConfig
  onClose: () => void
  /** Givet = vis «Tildel en agent». Åbner tildelings-boksen for denne opgave. */
  onTildel?: (t: SideTask) => void
  /** Kaldt efter en ændring, så panelet kan hente listen igen. */
  onAendret?: (lukket?: SideTask) => void
  /** Direkte fra opgavelisten. Samme krav og bekræftelse som i detaljevisningen. */
  kunLukning?: 'completed' | 'dismissed'
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [opgave, setOpgave] = useState<SideTask>(startOpgave)
  const [redigerer, setRedigerer] = useState(false)
  const [travl, setTravl] = useState('')
  const [fejl, setFejl] = useState('')
  const [besked, setBesked] = useState('')

  // Redigerings-felterne. Sat fra opgaven når redigering åbnes, så en annulleret
  // ændring ikke hænger i felterne næste gang boksen åbnes.
  const [titel, setTitel] = useState(startOpgave.title)
  const [prompt, setPrompt] = useState(startOpgave.prompt)
  const [tldr, setTldr] = useState(startOpgave.tldr)
  const [autonomi, setAutonomi] = useState<AutonomiMode>(
    (startOpgave.autonomy_mode as AutonomiMode) ?? 'none',
  )
  const [minutter, setMinutter] = useState(String(startOpgave.max_minutes ?? 20))
  const [kald, setKald] = useState(String(startOpgave.max_tool_calls ?? 12))

  // Kommentartråden — hentes når boksen åbner, og efter hver skrivning.
  const [kommentarer, setKommentarer] = useState<SideTaskKommentar[]>([])
  const [kommentarFejl, setKommentarFejl] = useState('')
  const [nyKommentar, setNyKommentar] = useState('')
  const [henterKommentarer, setHenterKommentarer] = useState(false)

  // Luknings-felterne. Begge kræves af serveren, og de står her fordi en
  // lukning uden sin grund er præcis den tavse sletning der blev fjernet 8/10.
  const [lukkeTilstand, setLukkeTilstand] = useState<'completed' | 'dismissed' | null>(kunLukning ?? null)
  const [lukkeTekst, setLukkeTekst] = useState('')

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    const dialog = ref.current
    if (dialog?.showModal) dialog.showModal()
    else dialog?.setAttribute('open', '')
    if (kunLukning) dialog?.querySelector('textarea')?.focus()
    return () => { dialog?.close?.(); previous?.focus() }
  }, [kunLukning])

  const hentKommentarer = useCallback(async () => {
    if (!config) return
    setHenterKommentarer(true)
    setKommentarFejl('')
    try {
      setKommentarer(await getKommentarer(config, opgave.side_task_id))
    } catch (reason) {
      setKommentarFejl(reason instanceof Error ? reason.message : 'Kunne ikke hente kommentarer')
    } finally {
      setHenterKommentarer(false)
    }
  }, [config, opgave.side_task_id])

  useEffect(() => { if (!kunLukning) void hentKommentarer() }, [hentKommentarer, kunLukning])

  const aabnRedigering = () => {
    setTitel(opgave.title)
    setPrompt(opgave.prompt)
    setTldr(opgave.tldr)
    setAutonomi((opgave.autonomy_mode as AutonomiMode) ?? 'none')
    setMinutter(String(opgave.max_minutes ?? 20))
    setKald(String(opgave.max_tool_calls ?? 12))
    setFejl('')
    setBesked('')
    setRedigerer(true)
  }

  const gemRedigering = async () => {
    if (!config) return
    setTravl('gem')
    setFejl('')
    try {
      await opdaterSideTask(config, opgave.side_task_id, {
        title: titel.trim(),
        prompt: prompt.trim(),
        tldr: tldr.trim(),
        autonomy_mode: autonomi,
        max_minutes: Number(minutter),
        max_tool_calls: Number(kald),
      })
      // Serveren er eneste sandhed — vi viser det den nu siger, ikke det vi sendte.
      setOpgave((o) => ({
        ...o,
        title: titel.trim(), prompt: prompt.trim(), tldr: tldr.trim(),
        autonomy_mode: autonomi, max_minutes: Number(minutter), max_tool_calls: Number(kald),
      }))
      setRedigerer(false)
      setBesked('Opgaven er opdateret')
      onAendret?.()
    } catch (reason) {
      setFejl(reason instanceof Error ? reason.message : 'Kunne ikke gemme')
    } finally {
      setTravl('')
    }
  }

  const skrivKommentar = async () => {
    if (!config || !nyKommentar.trim()) return
    setTravl('kommentar')
    setKommentarFejl('')
    try {
      const ny = await sendKommentar(config, opgave.side_task_id, nyKommentar.trim())
      setKommentarer((k) => [...k, ny])
      setNyKommentar('')
    } catch (reason) {
      setKommentarFejl(reason instanceof Error ? reason.message : 'Kunne ikke sende kommentaren')
    } finally {
      setTravl('')
    }
  }

  const saetStatus = async (status: 'paused' | 'queued') => {
    if (!config) return
    setTravl(status)
    setFejl('')
    setBesked('')
    try {
      await setSideTaskStatus(config, opgave.side_task_id, status)
      setOpgave((o) => ({ ...o, status }))
      setBesked(status === 'paused' ? 'Opgaven er sat på pause' : 'Opgaven står i kø igen')
      onAendret?.()
    } catch (reason) {
      setFejl(reason instanceof Error ? reason.message : 'Kunne ikke ændre status')
    } finally {
      setTravl('')
    }
  }

  const lukket = opgave.status === 'completed' || opgave.status === 'dismissed'
  const kanLukke = !lukket && !travl && !!config &&
    Array.from(lukkeTekst.trim()).length >= (lukkeTilstand === 'completed' ? 10 : 1)
  const luk = async () => {
    if (!config || !lukkeTilstand || !kanLukke) return
    setTravl('luk')
    setFejl('')
    try {
      await setSideTaskStatus(
        config, opgave.side_task_id, lukkeTilstand,
        lukkeTilstand === 'completed' ? { bevis: lukkeTekst.trim() } : { reason: lukkeTekst.trim() },
      )
      const resultat = {
        ...opgave, status: lukkeTilstand, state_reason: undefined, lukket_af: 'desk',
        bevis: lukkeTilstand === 'completed' ? lukkeTekst.trim().slice(0, 1000) : undefined,
        dismiss_reason: lukkeTilstand === 'dismissed' ? lukkeTekst.trim().slice(0, 500) : undefined,
      }
      setOpgave(resultat)
      setLukkeTilstand(null)
      setLukkeTekst('')
      setBesked(lukkeTilstand === 'completed' ? 'Opgaven er lukket som færdig' : 'Opgaven er afvist')
      onAendret?.(resultat)
      if (kunLukning) onClose()
    } catch (reason) {
      setFejl(reason instanceof Error ? reason.message : 'Kunne ikke lukke opgaven')
    } finally {
      setTravl('')
    }
  }

  const status = STATUS_TEKST[opgave.status] ?? opgave.status
  const formular = lukkeTilstand && !lukket && (
    <div className="sod-felt sod-lukke">
      <span>{lukkeTilstand === 'completed' ? 'Bevis' : 'Grund'}</span>
      <p className="sod-laes">
        {lukkeTilstand === 'completed'
          ? 'Hvad blev gjort, og hvor kan det efterprøves? Skriv mindst 10 tegn. Lukningen kan ikke fortrydes.'
          : 'Hvorfor skal opgaven ikke løses? Afvisningen kan ikke fortrydes.'}
      </p>
      <textarea
        className="sod-tekst" rows={3}
        aria-label={lukkeTilstand === 'completed' ? 'Bevis' : 'Grund'}
        maxLength={lukkeTilstand === 'completed' ? 1000 : 500}
        disabled={travl === 'luk'}
        value={lukkeTekst}
        onChange={(e) => setLukkeTekst(e.target.value)}
        autoFocus
      />
      <div className="sod-knapper">
        <button
          type="button" className="sod-knap"
          onClick={kunLukning ? onClose : () => { setLukkeTilstand(null); setLukkeTekst('') }}
          disabled={travl === 'luk'}
        >
          Annullér
        </button>
        <button
          type="button" className="sod-knap sod-primaer"
          onClick={() => void luk()}
          disabled={!kanLukke}
        >
          {travl === 'luk' ? 'Lukker…' : lukkeTilstand === 'completed' ? 'Bekræft lukning' : 'Afvis'}
        </button>
      </div>
    </div>
  )

  return (
    <dialog
      ref={ref}
      className="sod"
      aria-label={`Sideopgave: ${opgave.title}`}
      data-testid="side-opgave-detalje"
      onCancel={(event) => { event.preventDefault(); if (travl !== 'luk') onClose() }}
      onClick={(event) => { if (travl !== 'luk' && event.target === event.currentTarget) onClose() }}
    >
      <div className="sod-indi">
        <button type="button" className="sod-luk" disabled={travl === 'luk'} aria-label="Luk" onClick={onClose}>
          <X size={18} />
        </button>

        {kunLukning ? (
          <>
            <h2 className="sod-overskrift sod-luk-titel">{opgave.title}</h2>
            {fejl && <p className="sod-fejl" role="alert">{fejl}</p>}
            {formular}
          </>
        ) : redigerer ? (
          <>
            <h2 className="sod-overskrift">Redigér opgave</h2>
            <label className="sod-label">
              Titel
              <input
                className="sod-input"
                value={titel}
                onChange={(e) => setTitel(e.target.value)}
                autoFocus
              />
            </label>
            <label className="sod-label">
              Beskrivelse
              <textarea
                className="sod-tekst"
                rows={5}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
              />
            </label>
            <label className="sod-label">
              Kort resumé
              <input
                className="sod-input"
                value={tldr}
                onChange={(e) => setTldr(e.target.value)}
                placeholder="Én linje — vises i rækken"
              />
            </label>
            <div className="sod-regler">
              <label className="sod-label">
                Autonomi
                <select
                  className="sod-input"
                  value={autonomi}
                  onChange={(e) => setAutonomi(e.target.value as AutonomiMode)}
                >
                  <option value="none">Ingen — ren påmindelse</option>
                  <option value="inspect">Må læse og undersøge</option>
                  <option value="local_write">Må skrive filer</option>
                </select>
              </label>
              <label className="sod-label">
                Minutter
                <input
                  className="sod-input" type="number" min={5} max={60}
                  value={minutter} onChange={(e) => setMinutter(e.target.value)}
                />
              </label>
              <label className="sod-label">
                Værktøjskald
                <input
                  className="sod-input" type="number" min={3} max={40}
                  value={kald} onChange={(e) => setKald(e.target.value)}
                />
              </label>
            </div>
            {fejl && <p className="sod-fejl" role="alert">{fejl}</p>}
            <div className="sod-knapper">
              <button
                type="button" className="sod-knap"
                onClick={() => { setRedigerer(false); setFejl('') }}
                disabled={travl === 'gem'}
              >
                Annullér
              </button>
              <button
                type="button" className="sod-knap sod-primaer"
                onClick={() => void gemRedigering()}
                disabled={travl === 'gem' || !titel.trim() || !prompt.trim()}
              >
                {travl === 'gem' ? 'Gemmer…' : 'Gem'}
              </button>
            </div>
          </>
        ) : (
          <>
            <h2 className="sod-overskrift">{opgave.title}</h2>
            <p className="sod-hint">
              {status} · oprettet {naar(opgave.created_at)}
              {opgave.arbejds_session ? ` · arbejdes i ${opgave.arbejds_session}` : ''}
            </p>

            <div className="sod-felt">
              <span>Opgave</span>
              <p className="sod-laes">{opgave.prompt || '—'}</p>
            </div>

            {opgave.tldr && (
              <div className="sod-felt">
                <span>Kort</span>
                <p className="sod-laes">{opgave.tldr}</p>
              </div>
            )}

            <div className="sod-felt">
              <span>Rammer</span>
              <p className="sod-laes">
                {opgave.autonomy_mode === 'local_write'
                  ? 'Må skrive filer i dit navn'
                  : opgave.autonomy_mode === 'inspect'
                    ? 'Må læse og undersøge'
                    : 'Ingen selvstændig handling'}
                {' · '}{opgave.max_minutes ?? 20} min
                {' · '}{opgave.max_tool_calls ?? 12} værktøjskald
              </p>
            </div>

            {opgave.arbejds_run_id && (
              <div className="sod-felt">
                <span>Kørsel</span>
                <p className="sod-laes">{opgave.arbejds_run_id}</p>
              </div>
            )}

            {opgave.state_reason && (
              <div className="sod-felt">
                <span>Tilstand</span>
                <p className="sod-laes">{opgave.state_reason}</p>
              </div>
            )}

            {opgave.bevis && (
              <div className="sod-felt">
                <span>Bevis</span>
                <p className="sod-laes">{opgave.bevis}</p>
              </div>
            )}

            {opgave.dismiss_reason && (
              <div className="sod-felt">
                <span>Afvist fordi</span>
                <p className="sod-laes">{opgave.dismiss_reason}</p>
              </div>
            )}

            {/* ── Kommentartråden ── */}
            <div className="sod-felt">
              <span>Kommentarer</span>
              {kommentarFejl && <p className="sod-fejl" role="alert">{kommentarFejl}</p>}
              {henterKommentarer && !kommentarer.length ? (
                <p className="sod-laes">Henter…</p>
              ) : kommentarer.length === 0 ? (
                <p className="sod-laes">Ingen kommentarer endnu.</p>
              ) : (
                <ul className="sod-kommentarer">
                  {kommentarer.map((k) => (
                    <li key={k.comment_id} className="sod-kommentar">
                      <div className="sod-kommentar-hoved">
                        <strong>{k.principal_id}</strong>
                        <span>{naar(k.created_at)}</span>
                      </div>
                      <p>{k.body}</p>
                    </li>
                  ))}
                </ul>
              )}
              {config && !lukket && (
                <div className="sod-kommentar-skriv">
                  <textarea
                    className="sod-tekst" rows={2}
                    aria-label="Ny kommentar"
                    placeholder="Skriv en kommentar…"
                    value={nyKommentar}
                    onChange={(e) => setNyKommentar(e.target.value)}
                  />
                  <button
                    type="button" className="sod-knap"
                    disabled={travl === 'kommentar' || !nyKommentar.trim()}
                    onClick={() => void skrivKommentar()}
                  >
                    {travl === 'kommentar' ? 'Sender…' : 'Send'}
                  </button>
                </div>
              )}
            </div>

            {fejl && <p className="sod-fejl" role="alert">{fejl}</p>}
            {besked && <p className="sod-besked">{besked}</p>}

            {/* ── Styring ── */}
            {config && !lukket && (
              <div className="sod-styring">
                {STYRING.filter((s) => s.status !== opgave.status).map((s) => (
                  <button
                    key={s.status}
                    type="button" className="sod-knap"
                    disabled={Boolean(travl)}
                    onClick={() => void saetStatus(s.status)}
                  >
                    {s.tekst}
                  </button>
                ))}
                {onTildel && (
                  <button
                    type="button" className="sod-knap"
                    onClick={() => { onClose(); onTildel(opgave) }}
                  >
                    Tildel en agent…
                  </button>
                )}
                <button
                  type="button" className="sod-knap"
                  onClick={() => { setLukkeTilstand('completed'); setLukkeTekst(''); setFejl('') }}
                >
                  Luk som færdig…
                </button>
                <button
                  type="button" className="sod-knap sod-fare"
                  onClick={() => { setLukkeTilstand('dismissed'); setLukkeTekst(''); setFejl('') }}
                >
                  Afvis opgaven
                </button>
              </div>
            )}

            {formular}

            <div className="sod-knapper">
              <button type="button" className="sod-knap" onClick={aabnRedigering} disabled={lukket}>
                Redigér
              </button>
              <button type="button" className="sod-knap sod-primaer" onClick={onClose}>
                Luk
              </button>
            </div>
          </>
        )}
      </div>
    </dialog>
  )
}
