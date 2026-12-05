import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'
import type { SideTask } from '../../lib/sideTasksApi'
import '../../styles/side-opgave-dialog.css'

/**
 * Én sideopgave, læst — ikke redigeret.
 *
 * ## Hvorfor (6/12-2026)
 *
 * Bjørn: «Jeg kan stadig ikk trykke på en side opgave i tasks sektionen? Intet
 * kommer frem?» — og han havde ret: `<li className="miljoe-task-row">` havde
 * ingen `onClick`. Rækken viste titel, status og alder, men et tryk på den
 * gjorde præcis ingenting. Kun «⋯»-menuen var klikbar, så den eneste vej til
 * opgavens indhold var at gætte at den lå bag et ikon.
 *
 * ## Hvorfor den er LÆSning og ikke redigering
 *
 * `SideOpgaveDialog` kan allerede redigere, men den åbner med felterne klar
 * til at blive ændret — og et tryk på en række betyder «vis mig den», ikke
 * «ret den». De to er forskellige hensigter, og en boks der ser ud som en
 * formular når man bare ville læse, inviterer til at ødelægge noget ved et
 * uheld. Herfra går der en eksplicit vej videre til redigering.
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

function naar(iso?: string): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString('da-DK', {
    day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}

export function SideOpgaveDetalje({
  opgave, onClose, onRediger,
}: {
  opgave: SideTask
  onClose: () => void
  /** Givet = vis en «Redigér»-knap. Udeladt = ren læsning. */
  onRediger?: (t: SideTask) => void
}) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    const dialog = ref.current
    if (dialog?.showModal) dialog.showModal()
    else dialog?.setAttribute('open', '')
    return () => { dialog?.close?.(); previous?.focus() }
  }, [])

  const status = STATUS_TEKST[opgave.status] ?? opgave.status

  return (
    <dialog
      ref={ref}
      className="sod"
      aria-label={`Sideopgave: ${opgave.title}`}
      data-testid="side-opgave-detalje"
      onCancel={(event) => { event.preventDefault(); onClose() }}
      onClick={(event) => { if (event.target === event.currentTarget) onClose() }}
    >
      <div className="sod-indi">
        <button type="button" className="sod-luk" aria-label="Luk" onClick={onClose}>
          <X size={18} />
        </button>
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

        <div className="sod-knapper">
          {onRediger && (
            <button
              type="button"
              className="sod-knap"
              onClick={() => { onClose(); onRediger(opgave) }}
            >
              Redigér
            </button>
          )}
          <button type="button" className="sod-knap sod-primaer" onClick={onClose}>
            Luk
          </button>
        </div>
      </div>
    </dialog>
  )
}
