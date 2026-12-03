import { useCallback, useEffect, useState } from 'react'
import {
  hentKommentarer,
  skrivKommentar,
  type SideTaskKommentar,
} from '../../lib/sideTaskKommentarerApi'
import type { ApiConfig } from '../../lib/api'

/**
 * Kommentartråden på én sideopgave — den fælles faglige diskussion.
 *
 * ## Hvorfor den er sammenklappet (3/12-2026)
 *
 * Panelet viser alle opgaver. Hentede hver post sin tråd ved mount, ville ti
 * opgaver betyde ti kald for data Bjørn måske ikke åbner — og et panel der
 * henter for at vise et antal skaber netop den trafik det påstår at
 * observere. Derfor: tråden hentes først når den åbnes, og den poller ikke.
 *
 * ## Hvorfor den er samme tråd som Nexus skriver i
 *
 * Kommentarerne ligger i `nexus_task_comments`, som både de eksterne handlere
 * og disse ruter skriver til. Et svar her lander altså dér modparten læser —
 * det er forskellen på en samtale og en afleveringskanal.
 */
const KIND_TEKST: Record<string, string> = {
  comment: 'kommentar',
  question: 'spørgsmål',
  observation: 'observation',
  recommendation: 'anbefaling',
  evidence: 'evidens',
}

function naar(iso?: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return d.toLocaleString('da-DK', {
    day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
  })
}

/** Verificeret afsender gjort læsbar — aldrig gættet ud fra indholdet. */
function afsender(pid: string): string {
  if (!pid) return 'ukendt'
  if (pid === 'jarvis') return 'Jarvis'
  if (pid.startsWith('external:')) return pid.slice('external:'.length)
  return 'Bjørn'
}

export function SideOpgaveKommentarer({
  config,
  sideTaskId,
}: {
  config?: ApiConfig
  sideTaskId: string
}) {
  const [aaben, setAaben] = useState(false)
  const [traad, setTraad] = useState<SideTaskKommentar[]>([])
  const [fejl, setFejl] = useState('')
  const [travl, setTravl] = useState(false)
  const [tekst, setTekst] = useState('')
  const [svarTil, setSvarTil] = useState('')

  const hent = useCallback(async () => {
    if (!config) return
    try {
      setTraad(await hentKommentarer(config, sideTaskId))
      setFejl('')
    } catch (e) {
      setFejl(e instanceof Error ? e.message : 'Kunne ikke hente kommentarerne')
    }
  }, [config, sideTaskId])

  useEffect(() => {
    if (aaben) void hent()
  }, [aaben, hent])

  const send = async () => {
    const body = tekst.trim()
    if (!body || !config) return
    setTravl(true)
    try {
      await skrivKommentar(config, sideTaskId, body, { reply_to: svarTil || undefined })
      setTekst('')
      setSvarTil('')
      await hent()
    } catch (e) {
      setFejl(e instanceof Error ? e.message : 'Kunne ikke gemme kommentaren')
    } finally {
      setTravl(false)
    }
  }

  return (
    <div className="sop-traad" data-testid={`sop-traad-${sideTaskId}`}>
      <button type="button" className="sop-traad-knap"
              aria-expanded={aaben}
              onClick={() => setAaben((v) => !v)}>
        {aaben ? 'Skjul kommentarer' : 'Kommentarer'}
        {aaben && traad.length ? ` (${traad.length})` : ''}
      </button>

      {aaben ? (
        <div className="sop-traad-indhold">
          {fejl ? <p className="sop-fejl" role="alert">{fejl}</p> : null}
          {traad.length === 0 && !fejl ? (
            <p className="settings-hint">Ingen kommentarer endnu.</p>
          ) : null}

          <ul className="sop-traad-liste">
            {traad.map((k) => {
              const foraelder = k.reply_to
                ? traad.find((x) => x.comment_id === k.reply_to)
                : undefined
              return (
                <li key={k.comment_id} className="sop-traad-post">
                  <p className="sop-traad-hoved">
                    <strong>{afsender(k.principal_id)}</strong>
                    <span className="sop-traad-kind">{KIND_TEKST[k.kind] ?? k.kind}</span>
                    <span className="sop-traad-tid">{naar(k.created_at)}</span>
                  </p>
                  {foraelder ? (
                    <p className="sop-traad-svar-til">
                      svar på {afsender(foraelder.principal_id)}s indlæg
                    </p>
                  ) : null}
                  <p className="sop-traad-krop">{k.body}</p>
                  {k.evidence_refs?.length ? (
                    <p className="sop-traad-evidens">
                      Evidens: {k.evidence_refs.join(' · ')}
                    </p>
                  ) : null}
                  <button type="button" className="sop-traad-svar"
                          onClick={() => setSvarTil(k.comment_id)}>
                    Svar
                  </button>
                </li>
              )
            })}
          </ul>

          {svarTil ? (
            <p className="sop-traad-svar-til">
              Svarer på et indlæg ·{' '}
              <button type="button" onClick={() => setSvarTil('')}>fortryd</button>
            </p>
          ) : null}

          <textarea className="sop-traad-felt" rows={2} value={tekst}
                    placeholder="Skriv en kommentar — den gemmes i opgavens tråd og ændrer ikke opgaven"
                    onChange={(e) => setTekst(e.target.value)} />
          <div className="sop-knapper">
            <button type="button" disabled={travl || !tekst.trim()} onClick={() => void send()}>
              {travl ? 'Gemmer…' : 'Send'}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}
