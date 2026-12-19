/**
 * Fladens værktøjslinje: eksport, historik, rollback og skabelon.
 *
 * ## Hvorfor den er en selvstændig komponent
 *
 * `NativeRichBlock` har allerede revisions-hent og -gem inde i `FladeNode`, men
 * den kender kun SIN EGEN flade-instans. Værktøjslinjen skal kunne vise hele
 * historikken og rulle tilbage til en vilkårlig revision — og den må ikke
 * indføre en anden hook-rækkefølge i fladetræet. Den læser derfor selv de to
 * kontekster og monteres som søskende til fladen, ikke inde i den.
 *
 * ## Hvorfor historikken hentes DOVENT
 *
 * Et panel der henter ved mount skaber og fastholder det det påstår at
 * observere: hver flade i hver besked ville lave et netværkskald blot ved at
 * blive vist, og to flader i samme besked ville lægge ekstra kald ind i
 * fladens identitet (målt 9/12-2026: `fladeInstans.stabilitet` faldt fra 2 til
 * 3 unikke kald). Historikken hentes derfor først når brugeren åbner den, og
 * derefter igen efter hvert skriv.
 *
 * ## Ingen sekundær revisionstilstand
 *
 * Serveren er autoritativ. Historikken hentes ved åbning og efter hvert
 * skriv; der findes ingen lokal kopi der kan komme ud af trit. En rollback er
 * ikke en lokal tilbagerulning — den er en NY revision hvis indhold er den
 * valgte revisions, med `expected_base_revision` sat til det vi så ved
 * hentningen. Er der kommet en nyere imens, afviser serveren med 409 og vi
 * viser det, frem for at overskrive i tavshed.
 *
 * ## Rollback rammer også den VISTE flade
 *
 * Et gem alene ændrer kun historikken. Den kørende `FladeNode` holder sin
 * egen state og en 600 ms-debounce; uden at rydde den og lægge revisionens
 * indhold ind ville fladen blive stående på de gamle tal, og den ventende
 * debounce ville bagefter gemme dem oven på rollback-revisionen. Handtaget i
 * `FladeRollbackContext` gør begge dele i én handling.
 *
 * ## Hvorfor intet vises uden identitet
 *
 * Uden `sessionId`/`beskedId` findes ingen entydig flade-identitet, og så
 * gemmer og henter vi intet. Samme fail-closed regel som resten af G5: hellere
 * ingen værktøjslinje end en der skriver historik det forkerte sted.
 */
import { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { ThumbsDown, ThumbsUp } from 'lucide-react'
import {
  FladeApiContext,
  FladePraesentationContext,
  FladeRollbackContext,
  FladeStemmerContext,
  type NativeSpec,
} from './NativeRichBlock'
import type { MessageVote } from '../../lib/feedbackApi'
import { eksportérSomHtml, eksportérSomJson, eksportérSomMarkdown } from '../../lib/fladeEksport'
import { opretSkabelon } from '../../lib/fladeSkabeloner'
import {
  gemFladeRevision,
  listFladeRevisioner,
  type FladeRevisionPost,
} from '../../lib/fladeRevision'
import { frysSpec } from '../../lib/fladeRevisioner'
import { FladeRedigering } from './FladeRedigering'

type State = Record<string, number | string | boolean>

/** Kun de fladetyper der har lokal state kan have en historik at vise. */
function bindsFor(spec: NativeSpec): string | null {
  if (spec.type !== 'control' && spec.type !== 'form' && spec.type !== 'scene') return null
  const navne = spec.fields
    .filter((f) => 'bind' in f && f.bind)
    .map((f) => String((f as { bind: string }).bind))
  return navne.length ? navne.sort().join(',') : null
}

function hentFil(navn: string, indhold: string, mimetype: string): void {
  const blob = new Blob([indhold], { type: mimetype })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = navn
  document.body.appendChild(a)
  a.click()
  a.remove()
  // Uden revoke lækker hvert eksport et objekt-URL for sidens levetid.
  URL.revokeObjectURL(url)
}

export function FladeVaerktoejer({
  spec,
  onRediger,
}: {
  spec: NativeSpec
  /** Sætter den form brugeren redigerer ind i den VISTE flade. */
  onRediger?: (ny: NativeSpec) => void
}) {
  const config = useContext(FladeApiContext)
  const praesentation = useContext(FladePraesentationContext)
  const rollback = useContext(FladeRollbackContext)
  const fladeStemmer = useContext(FladeStemmerContext)
  const binds = bindsFor(spec)
  const identitet = praesentation
    ? { sessionId: praesentation.sessionId, beskedId: praesentation.beskedId, instans: praesentation.instans }
    : undefined
  // Stemmen er ikke en revision: den må hvile på blokkens position i en frossen
  // besked (række 83), mens revisioner kræver et ægte blokId.
  const stemmeInstans = praesentation?.stemmeInstans ?? praesentation?.instans ?? ''
  const kanStemme = Boolean(
    fladeStemmer && identitet?.sessionId && identitet?.beskedId && stemmeInstans,
  )
  const aktuelStemme: MessageVote | null = kanStemme && identitet
    ? (fladeStemmer?.votes[identitet.beskedId]?.[stemmeInstans] ?? null)
    : null

  const [historik, setHistorik] = useState<FladeRevisionPost[]>([])
  const [aaben, setAaben] = useState(false)
  const [konflikt, setKonflikt] = useState<string | null>(null)
  const [arbejder, setArbejder] = useState(false)
  const [redigerer, setRedigerer] = useState(false)
  const [menuAaben, setMenuAaben] = useState(false)
  const menuRef = useRef<HTMLDivElement | null>(null)

  // Overflow-menuen lukker på Escape og på klik udenfor. Uden dette ville
  // menuen blive stående oven på samtalen efter et fejlet klik.
  useEffect(() => {
    if (!menuAaben) return
    const paaTast = (e: KeyboardEvent) => { if (e.key === 'Escape') setMenuAaben(false) }
    const paaKlik = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuAaben(false)
    }
    document.addEventListener('keydown', paaTast)
    document.addEventListener('mousedown', paaKlik)
    return () => {
      document.removeEventListener('keydown', paaTast)
      document.removeEventListener('mousedown', paaKlik)
    }
  }, [menuAaben])

  const hentHistorik = useCallback(async () => {
    if (!config || !identitet) return
    const liste = await listFladeRevisioner(config, spec.type, binds ?? '', { identitet })
    setHistorik(liste)
  }, [config, binds, spec.type, identitet?.sessionId, identitet?.beskedId, identitet?.instans]) // eslint-disable-line react-hooks/exhaustive-deps

  // Dovent: intet netværk før brugeren faktisk åbner historikken.
  useEffect(() => {
    if (!aaben) return
    void hentHistorik()
  }, [aaben, hentHistorik])

  // En flade uden lokal state har intet at rulle tilbage og intet at eksportere
  // som JSON-skema med mening — men eksport af den viste flade gælder ALLE typer.
  const eksportHtml = () => {
    hentFil('flade.html', eksportérSomHtml(frysSpec(spec)), 'text/html;charset=utf-8')
  }
  const eksportJson = () => {
    hentFil('flade.json', eksportérSomJson(frysSpec(spec)), 'application/json;charset=utf-8')
  }
  const eksportMarkdown = () => {
    hentFil('flade.md', eksportérSomMarkdown(frysSpec(spec)), 'text/markdown;charset=utf-8')
  }

  /** Skabelon = den viste flade som grundflade plus dens bind som whitelist. */
  const eksportSkabelon = () => {
    // `fields` findes kun paa de tre state-fladetyper; union-typen kraever guarden.
    const felter =
      spec.type === 'control' || spec.type === 'form' || spec.type === 'scene'
        ? spec.fields
            .map((f, i) =>
              'bind' in f && f.bind
                ? { navn: String((f as { bind: string }).bind), sti: ['fields', i, 'value'] as (string | number)[] }
                : null,
            )
            .filter((x): x is { navn: string; sti: (string | number)[] } => x !== null)
        : []
    const resultat = opretSkabelon(spec.title || 'flade', frysSpec(spec), felter)
    if (!resultat.ok) {
      setKonflikt(`Skabelon afvist: ${resultat.fejl.kode}`)
      return
    }
    hentFil('flade-skabelon.json', JSON.stringify(resultat.skabelon, null, 2), 'application/json;charset=utf-8')
  }

  /**
   * Rollback er FREMAD: den valgte revisions indhold gemmes som en ny revision.
   *
   * Rækkefølgen er det der gør den korrekt: vi gemmer FØRST, og først når
   * serveren har accepteret, lægger vi revisionen ind i den viste flade. Gør
   * vi det omvendt, står fladen på et indhold serveren ikke har — og ved en
   * 409 ville brugeren se en tilbagerulning der ikke fandtes.
   */
  const rulTilbage = async (post: FladeRevisionPost) => {
    if (!config || !binds || !identitet) return
    setArbejder(true)
    setKonflikt(null)
    const nyeste = historik[0]?.revision ?? null
    const gemt = await gemFladeRevision(config, spec.type, post.state, {
      identitet,
      expectedBaseRevision: nyeste,
      onKonflikt: () => setKonflikt('En nyere revision blev skrevet imens — prøv igen.'),
    })
    setArbejder(false)
    if (!gemt) return
    // Handtaget rydder en ventende debounce og lægger revisionens state ind i
    // den flade brugeren ser. Uden det ville fladen blive stående på de gamle
    // tal, og debouncen ville gemme dem oven på den nye revision.
    rollback?.current?.(post.state as State, gemt.revision)
    // En revision kan bære en redigeret FORM. Uden at lægge den ind ville
    // fladen vise den nye state oven på den gamle form.
    if (post.spec && onRediger) onRediger(post.spec as unknown as NativeSpec)
    await hentHistorik()
  }

  /** Gem den form brugeren står med. State bevares fra nyeste revision. */
  const gemForm = async () => {
    if (!config || !identitet) return
    setArbejder(true)
    setKonflikt(null)
    const nyeste = historik[0]?.revision ?? null
    const gemt = await gemFladeRevision(config, spec.type, (historik[0]?.state ?? {}) as State, {
      identitet,
      expectedBaseRevision: nyeste,
      spec: spec as unknown as Record<string, unknown>,
      onKonflikt: () => setKonflikt('En nyere revision blev skrevet imens — prøv igen.'),
    })
    setArbejder(false)
    if (gemt) await hentHistorik()
  }

  const stemFlade = async (ny: MessageVote) => {
    if (!fladeStemmer || !identitet?.beskedId || !stemmeInstans) return
    setKonflikt(null)
    const rev = historik[0]?.revision ?? 0
    const ok = await fladeStemmer.stem(identitet.beskedId, stemmeInstans, ny, rev, spec.type)
    if (!ok) setKonflikt('Kunne ikke gemme flade-stemme.')
  }

  const knap = 'flade-vaerktoej-knap'
  return (
    <div className="flade-vaerktoejer" role="group" aria-label="Fladens værktøjer">
      <div className="flade-vaerktoej-rack">
        {/* Primær handling står synlig: det er den brugeren oftest vil.
            Alt sekundært (eksport, historik) samles i overflow-menuen, så
            racken ikke bliver seks hvide standardknapper på rad. */}
        {onRediger && (
          <button
            type="button"
            className={`${knap} ${knap}--primaer`}
            aria-expanded={redigerer}
            onClick={() => setRedigerer((v) => !v)}
          >Redigér</button>
        )}
        {kanStemme && (
          <>
            <button
              type="button"
              className={`${knap} ${knap}--ikon${aktuelStemme === 'up' ? ` ${knap}--primaer` : ''}`}
              title={aktuelStemme === 'up' ? 'Fortryd nyttig flade' : 'Nyttig flade'}
              aria-label={aktuelStemme === 'up' ? 'Fortryd nyttig flade' : 'Nyttig flade'}
              aria-pressed={aktuelStemme === 'up'}
              data-surface-feedback-vote="up"
              onClick={() => void stemFlade('up')}
            ><ThumbsUp size={13} aria-hidden="true" /></button>
            <button
              type="button"
              className={`${knap} ${knap}--ikon${aktuelStemme === 'down' ? ` ${knap}--primaer` : ''}`}
              title={aktuelStemme === 'down' ? 'Fortryd mindre nyttig flade' : 'Mindre nyttig flade'}
              aria-label={aktuelStemme === 'down' ? 'Fortryd mindre nyttig flade' : 'Mindre nyttig flade'}
              aria-pressed={aktuelStemme === 'down'}
              data-surface-feedback-vote="down"
              onClick={() => void stemFlade('down')}
            ><ThumbsDown size={13} aria-hidden="true" /></button>
          </>
        )}
        <div className="flade-vaerktoej-menu-holder">
          <button
            type="button"
            className={`${knap} ${knap}--ikon`}
            aria-haspopup="menu"
            aria-expanded={menuAaben}
            aria-label="Flere handlinger"
            title="Flere handlinger"
            onClick={() => setMenuAaben((v) => !v)}
          >⋯</button>
          {menuAaben && (
            <div className="flade-vaerktoej-menu" role="menu" ref={menuRef}>
              <button type="button" role="menuitem" className="flade-vaerktoej-menu-post"
                onClick={() => { setMenuAaben(false); eksportHtml() }}>Eksportér HTML</button>
              <button type="button" role="menuitem" className="flade-vaerktoej-menu-post"
                onClick={() => { setMenuAaben(false); eksportJson() }}>Eksportér JSON</button>
              <button type="button" role="menuitem" className="flade-vaerktoej-menu-post"
                onClick={() => { setMenuAaben(false); eksportMarkdown() }}>Eksportér Markdown</button>
              <button type="button" role="menuitem" className="flade-vaerktoej-menu-post"
                onClick={() => { setMenuAaben(false); eksportSkabelon() }}>Gem som skabelon</button>
              {binds && (
                <button type="button" role="menuitem" className="flade-vaerktoej-menu-post"
                  aria-expanded={aaben}
                  onClick={() => { setMenuAaben(false); setAaben((v) => !v) }}>Vis historik</button>
              )}
            </div>
          )}
        </div>
      </div>
      {aaben && binds && (
        historik.length > 0 ? (
          <ol className="flade-vaerktoej-historik">
            {historik.slice(0, 10).map((post) => (
              <li key={post.revision}>
                <span>r{post.revision}</span>
                <time dateTime={post.created_at}>{new Date(post.created_at).toLocaleTimeString('da-DK')}</time>
                <button
                  type="button"
                  className={knap}
                  disabled={arbejder}
                  onClick={() => void rulTilbage(post)}
                  aria-label={`Rul tilbage til revision ${post.revision}`}
                >↺</button>
              </li>
            ))}
          </ol>
        ) : (
          <p className="flade-vaerktoej-tom" role="status">Ingen revisioner endnu.</p>
        )
      )}
      {redigerer && onRediger && (
        <div className="flade-redigering-panel">
          <FladeRedigering spec={spec} onRediger={onRediger} />
          <button
            type="button"
            className={knap}
            disabled={arbejder}
            onClick={() => void gemForm()}
          >Gem revision</button>
        </div>
      )}
      {konflikt && <p className="flade-vaerktoej-konflikt" role="status">{konflikt}</p>}
    </div>
  )
}
