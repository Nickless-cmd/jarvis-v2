import { useMemo } from 'react'
import { usePollWhenVisible } from '../../../hooks/usePollWhenVisible'
import type { ApiConfig } from '../../../lib/api'
import { getTurnTimeline, type Timeline, type TurnReport } from '../../../lib/turnTimeline'

const number = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)
const valid = (v: unknown): v is number => number(v) && v >= 0
const fmt = new Intl.NumberFormat('da-DK', { maximumFractionDigits: 1 })
const ms = (value: unknown) => !number(value) ? 'umålt' : valid(value) ? fmt.format(value) + ' ms' : 'ugyldig (negativ)'
const span = (end: unknown, start: unknown) => valid(end) && valid(start) ? end - start : null
const count = (n: unknown) => valid(n) && Number.isSafeInteger(n) ? fmt.format(n) : '—'

// A round key can contain a run identifier. Display only the round number.
function roundNumber(value: unknown) {
  if (typeof value !== 'string') return count(value)
  const digits = /(?:^|:)([0-9]{1,6})$/.exec(value)?.[1]
  return digits ? count(Number(digits)) : '—'
}

function localTime(stamp?: string) {
  if (!stamp || !Number.isFinite(Date.parse(stamp))) return ''
  return new Date(stamp).toLocaleString('da-DK', { dateStyle: 'short', timeStyle: 'medium' })
}

function Row({ label, value }: { label: string; value: unknown }) {
  return <div className="jm-feed-row" style={{ justifyContent: 'space-between' }}>
    <span className="jm-dim">{label}</span>
    <span className={valid(value) ? '' : 'mk-tone-ukendt'} style={{ fontVariantNumeric: 'tabular-nums' }}>{ms(value)}</span>
  </div>
}

function Report({ report }: { report: TurnReport }) {
  const { client, matched, flags, marks_ms: c } = report
  const attempts = Array.isArray(report.attempts) ? report.attempts.filter(Boolean) : []
  const matches = matched && [matched.attempt, matched.block, matched.seq].every(v => valid(v) && Number.isSafeInteger(v))
    ? attempts.filter(a => a.attempt === matched.attempt && a.block === matched.block && a.seq === matched.seq) : []
  const target = matches.length === 1 ? matches[0] : undefined
  const warnings = [
    flags?.hidden && 'Skjult fane', flags?.reconnect && 'Genforbundet', flags?.replay && 'Genafspillet',
    flags?.out_of_view && 'Uden for synsfeltet', flags?.late && 'Forsinket eller afbrudt',
    (!client || report.client_linked === false) && 'Ingen klientmåling', !target && 'Intet entydigt match med svartekst',
  ].filter(Boolean)
  const linked = target && flags && [flags.hidden, flags.reconnect, flags.replay, flags.out_of_view, flags.late]
    .every(value => value === false) && !warnings.length
  const wire = span(c?.c2, c?.c1)
  const rest = linked && valid(wire) && valid(target.s5) ? wire - target.s5 : null
  const ordered = c && valid(c.c1) && valid(c.c2) && valid(c.processed) && valid(c.commit) && valid(c.c3) &&
    c.c1 <= c.c2 && c.c2 <= c.processed && c.processed <= c.commit && c.commit <= c.c3
  const paint = linked && ordered ? c.c3 : null
  const build = typeof client?.build === 'string' && /^[a-f0-9]{7,40}\+?$/.test(client.build) ? client.build : 'ukendt build'
  const mode = client?.mode === 'code' ? 'Code' : client?.mode === 'chat' ? 'Chat' : 'Ukendt tilstand'
  const platform = client?.type === 'pwa' ? 'PWA' : client?.type === 'desk' ? 'Desk' : 'Ukendt klient'
  return <div className="jm-feed">
    {client && <div className="jm-section-sub">{mode} · {platform} · {build}</div>}
    <Row label="Send til synlig svartekst (estimat)" value={paint} />
    {warnings.length > 0 && <div className="mk-tone-warn">{warnings.join(' · ')}</div>}
    <Row label="Før POST, inkl. upload og kø" value={c?.c1} />
    <Row label="Servermodtagelse til start af kørsel" value={report.server?.s0a} />
    {Array.isArray(report.coverage?.missing) && report.coverage.missing.length > 0 &&
      <div className="jm-dim">Manglende målepunkter på serveren · {report.coverage.missing.length}</div>}
    {attempts.map((a, i) => <details key={i} open={a === target}>
      <summary>Runde {roundNumber(a.round)} · forsøg {count(a.attempt)}{a === target ? ' · matchet svar' : ''}</summary>
      <div className="jm-dim">Historik {count(a.history_count)} · værktøjer {count(a.tool_count)} · {count(a.body_bytes)} byte</div>
      <Row label="Servermodtagelse til første modelforsøg" value={a.s1} />
      <Row label="Opbygning til serialiseret request" value={span(a.s2, a.build_start)} />
      <Row label="Forbindelse" value={a.connect_ms} />
      <Row label="TLS" value={a.tls_ms} />
      <Row label="Første til sidste skrivning" value={span(a.s3, a.s3_first)} />
      <Row label="Serialisering slut til sidste skrivning" value={span(a.s3, a.s2)} />
      <Row label="Servermodtagelse til sidste skrivning" value={a.s3} />
      <Row label="Fra skrivning til svarheaders" value={span(a.s4h, a.s3)} />
      <Row label="Til første tanke" value={span(a.s4t, a.s3)} />
      <Row label="Til første værktøjsfragment" value={span(a.s4f, a.s3)} />
      <Row label="Til første svartekst inkl. netværk" value={span(a.s4x, a.s3)} />
      <Row label="Svartekst til serverens svarskrivning" value={span(a.s5, a.s4x)} />
      <Row label="Svarskrivning" value={span(a.s5_end, a.s5)} />
      <Row label="Efter run_code til næste runde" value={a.post_tool_ms} />
    </details>)}
    <Row label="Resttid begge veje inkl. proxy" value={rest} />
    <Row label="Modtagelse til behandling" value={span(c?.processed, c?.c2)} />
    <Row label="Behandling til DOM inkl. teksttempo" value={span(c?.commit, c?.processed)} />
    <Row label="DOM til anslået visning" value={span(paint, c?.commit)} />
    <Row label="Modtagelse til anslået visning" value={span(paint, c?.c2)} />
  </div>
}

export function TurnTimeline({ data }: { data?: Timeline }) {
  if (data?.version !== 1) return null
  const reports = Array.isArray(data.reports) ? data.reports.filter(Boolean) : []
  const latest = Math.max(0, reports.findIndex(r => r.client_linked === true))
  return <section aria-label="Svartid fra Send">
    <strong>Fra Send til første svartekst</strong>
    <div className="jm-section-sub">{reports.length} {reports.length === 1 ? 'tur' : 'ture'} · {count(data.lost)} tabte målinger</div>
    {!data.enabled && <div className="jm-dim">Måling er slået fra.</div>}
    {data.enabled && reports.length === 0 && <div className="jm-dim">Vælg “Mål næste svar” under + i en åben samtale i Chat eller Code.</div>}
    {reports.map((report, i) => <details key={report.trace_id ?? i} open={i === latest}>
      <summary>{i === latest && report.client_linked ? 'Seneste valgte tur' : i === 0 ? 'Seneste tur' : 'Tidligere tur ' + i}
        {report.started_at && ' · ' + localTime(report.started_at)}</summary>
      <Report report={report} />
    </details>)}
  </section>
}

export function TimelinePanel({ config }: { config?: ApiConfig }) {
  // Hide old data on the first render after switching accounts, before effect cleanup.
  const scope = useMemo(() => crypto.getRandomValues(new Uint32Array(4)).join('-'),
    [config?.apiBaseUrl, config?.authToken])
  const { data, error } = usePollWhenVisible(
    async () => ({ scope, view: await getTurnTimeline(config!) }), 15_000, !!config?.authToken, scope)
  if (error || !config?.authToken) return <p role="status">Kan ikke hente svartider.</p>
  if (!data || data.scope !== scope) return <p role="status">Henter svartider…</p>
  if (data.view?.version !== 1) return <p role="status">Serveren tilbyder ikke denne måling.</p>
  return <TurnTimeline data={data.view} />
}
