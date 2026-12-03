import { useCallback, useEffect, useState } from 'react'
import type { ApiConfig } from '../../lib/api'
import {
  getNexusObservability, NEXUS_OBSERVABILITY_PATH, STAGE_ORDER,
  type NexusSnapshot, type Stage, type Tri,
} from '../../lib/nexusObservabilityApi'

/**
 * External AI Workforce: ren visning af den eksisterende, read-only Nexus-
 * projektion. Ingen indsamling, ingen skrivning. «Hent» er en manuel læsning.
 * `unknown` betyder at projektionen ikke har feltet — aldrig «nej»/0.
 */
const STAGE_TEKST: Record<Stage, string> = {
  produced: 'Produceret', queued: 'I kø', delivered: 'Leveret', accepted: 'Modtaget (2xx)',
  woken: 'Vækket', processed: 'Behandlet', answered: 'Besvaret',
}
const FRISK_MS = 15 * 60 * 1000

function triTekst(v: Tri | undefined): string { return v === true ? 'ja' : v === false ? 'nej' : 'unknown' }

function friskhed(iso: string | null | undefined): string {
  if (!iso) return 'unknown'
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return 'unknown'
  return Date.now() - t <= FRISK_MS ? `set for nylig (${iso})` : `forældet (${iso})`
}

function StadieRække({ reached, basis }: { reached: Record<Stage, Tri>; basis: Record<Stage, string> }) {
  return (
    <ol aria-label="Leveringsstadier" style={{ display: 'flex', gap: 4, listStyle: 'none', padding: 0, margin: '4px 0', flexWrap: 'wrap' }}>
      {STAGE_ORDER.map((s, i) => {
        const v = reached?.[s]
        const b = basis?.[s] ?? 'unknown'
        // Leveret/modtaget (transport) og vækket/behandlet/besvaret (arbejde) er
        // visuelt adskilt: en grøn «modtaget» siger intet om at nogen arbejder.
        const arbejde = i >= 4
        return (
          <li key={s} data-stage={s} data-reached={String(v ?? 'unknown')} data-basis={b}
            style={{
              border: `1px ${b === 'measured' ? 'solid' : 'dashed'} currentColor`, borderRadius: 4, padding: '2px 6px',
              opacity: v === true ? 1 : 0.55, marginLeft: i === 4 ? 12 : 0, fontSize: 12,
            }}
            title={`${arbejde ? 'Arbejde' : 'Transport'} · grundlag: ${b}`}>
            {STAGE_TEKST[s]}: {triTekst(v)} <small>({b})</small>
          </li>
        )
      })}
    </ol>
  )
}

export function ExternalWorkforcePanel({ config }: { config?: ApiConfig }) {
  const [snap, setSnap] = useState<NexusSnapshot | null>(null)
  const [fejl, setFejl] = useState('')
  const [valgt, setValgt] = useState('')
  const [trace, setTrace] = useState<NexusSnapshot['trace'] | null>(null)

  const hent = useCallback(async () => {
    if (!config) return
    setFejl('')
    try { setSnap(await getNexusObservability(config, { limit: 50 })) }
    catch (e) { setSnap(null); setFejl(e instanceof Error ? e.message : String(e)) }
  }, [config])
  useEffect(() => { void hent() }, [hent])

  const vaelg = async (cid: string) => {
    if (!config || !cid) return
    setValgt(cid); setTrace(null)
    try { setTrace((await getNexusObservability(config, { correlationId: cid, limit: 1 })).trace ?? null) }
    catch (e) { setFejl(e instanceof Error ? e.message : String(e)) }
  }

  if (!config) return <p>Ingen forbindelse.</p>
  if (!snap) {
    return (
      <div role="status">
        <p>{fejl ? `Projektionen kunne ikke læses: ${fejl}` : 'Henter…'}</p>
        {fejl && <p><small>Fladen forventer en læserute på <code>{NEXUS_OBSERVABILITY_PATH}</code> som kalder <code>nexus_observability.snapshot</code>. Den er i dag kun eksponeret som MCP-værktøj.</small></p>}
        <button type="button" onClick={() => void hent()}>Prøv igen</button>
      </div>
    )
  }

  const deltagere = Object.values(snap.participants ?? {})
  const recent = Array.isArray(snap.correlations?.recent) ? snap.correlations.recent : []
  const gate = snap.response_gate
  const items = gate?.items ?? []
  const nedeKilder = Object.entries(snap.sources ?? {}).filter(([, s]) => s.status === 'missing' || s.status === 'unreadable')

  return (
    <div data-testid="external-workforce">
      <p><small>Genereret {snap.generated_at} · read-only · <button type="button" onClick={() => void hent()}>Hent igen</button></small></p>
      {nedeKilder.length > 0 && <p role="alert">Kilder utilgængelige (⇒ unknown, ikke 0): {nedeKilder.map(([n]) => n).join(', ')}</p>}
      <p><small>«Modtaget (2xx)» betyder kun at webhooken blev accepteret. Vækket/behandlet/besvaret er separate stadier og sættes aldrig af HTTP 200.</small></p>

      <h4>Principaler</h4>
      {deltagere.length === 0 && <p>Ingen principaler i projektionen.</p>}
      {deltagere.map(p => (
        <section key={p.principal_id} data-principal={p.principal_id} style={{ border: '1px solid currentColor', borderRadius: 6, padding: 8, margin: '6px 0' }}>
          <strong>{p.display_name}</strong> <small>({p.principal_id})</small>
          <dl style={{ margin: '4px 0' }}>
            <dt>Principal-art / rolle</dt><dd>{p.kind} / {p.role}</dd>
            <dt>Execution-surface</dt><dd>unknown <small>(projektionen har intet surface-felt)</small></dd>
            <dt>Mandat</dt><dd>{p.mandate_state}</dd>
            <dt>Kanal</dt><dd>{p.connection_status?.webhook_channel ?? 'unknown'}</dd>
            <dt>last_seen</dt><dd>{friskhed(p.connection_status?.last_seen_at)}</dd>
            <dt>Live-tilstedeværelse</dt><dd>{p.connection_status?.transport_liveness ?? 'unknown'} <small>(historisk, ikke probe)</small></dd>
          </dl>
          <div data-testid={`review-koe-${p.principal_id}`}>
            <em>Review-kø:</em> tom — projektionen indeholder ingen review-kø (afventer <code>create_review</code>). Ikke en fejl.
          </div>
        </section>
      ))}

      <h4>Leveringsstadier pr. korrelation</h4>
      {recent.length === 0 && <p>Ingen korrelationer {snap.correlations?.recent === 'unknown' ? '(unknown — kilder mangler)' : 'registreret'}.</p>}
      {recent.map(r => (
        <div key={r.correlation_id}>
          <button type="button" onClick={() => void vaelg(r.correlation_id)} aria-pressed={valgt === r.correlation_id}>{r.correlation_id}</button>
          <StadieRække reached={r.stage_reached} basis={r.stage_basis} />
        </div>
      ))}

      <h4>Lineage</h4>
      <p><small>principal → task → revision → review → resultat. Revision og review findes ikke i projektionen (unknown).</small></p>
      {gate?.status !== 'ok' && <p>Response-gate: {gate?.status ?? 'unknown'}{gate?.error ? ` (${gate.error})` : ''}</p>}
      {gate?.status === 'ok' && items.length === 0 && <p>Ingen eksterne task-forespørgsler registreret.</p>}
      {items.map(it => (
        <ul key={it.message_id} aria-label={`Lineage ${it.message_id}`} style={{ listStyle: 'none', display: 'flex', gap: 6, padding: 0, flexWrap: 'wrap' }}>
          <li>{it.principal}</li>
          <li>→ <button type="button" onClick={() => void vaelg(it.correlation_id)}>task {it.task_id || 'unknown'}</button></li>
          <li>→ revision: unknown</li>
          <li>→ review: unknown</li>
          <li>→ resultat: {it.lineage?.reply_ids?.length ? it.lineage.reply_ids.join(', ') : `ingen svar endnu (${it.reply_status})`}</li>
        </ul>
      ))}

      {valgt && (
        <section aria-label="Valgt korrelation">
          <h4>Trace {valgt}</h4>
          {!trace ? <p>Henter…</p> : (
            <ul>
              {STAGE_ORDER.map(s => (
                <li key={s}><strong>{STAGE_TEKST[s]}</strong>: {triTekst(trace.stages?.[s]?.reached)} ({trace.stages?.[s]?.basis}) — {trace.stages?.[s]?.meaning}</li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  )
}
