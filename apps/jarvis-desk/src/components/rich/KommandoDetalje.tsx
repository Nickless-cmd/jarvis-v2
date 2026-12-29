import { fallbackTokens } from '../../lib/kodeFallback'
import { memo, type CSSProperties } from 'react'
import type { ContentBlock, PtcChild } from '../../lib/sseProtocol'
import { behold, klausul, klipLangeLinjer, politikFor } from '../../lib/udeladelse'
import { ryd } from '../../lib/ansiTekst'
import './kommandoDetalje.css'

type Kald = Extract<ContentBlock, { type: 'tool_use' }>
const tekst = (v: unknown) => typeof v === 'string' ? v : ''
const objekt = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v)

// Brug kun kendte visningsfelter. Ingen rå envelopes, modelreferencer eller delvis JSON.
function udlaes(raw: string | undefined) {
  const clean = (raw ?? '').replace(/\s*\(⟳[\s\S]*\)\s*$/, '')
  let value: unknown = clean
  if (/^\s*[[{]/.test(clean)) {
    try { value = JSON.parse(clean) } catch { value = null }
  }
  let fejl = ''
  let exit: number | undefined
  let afkortet = false
  for (let i = 0; i < 4 && objekt(value); i++) {
    fejl ||= tekst(value.error)
    afkortet ||= value.truncated === true
    const code = value.exit_code ?? value.returncode ?? value.exit_status
    if (typeof code === 'number') exit = code
    if (!('result' in value)) break
    value = value.result
  }
  const lines = objekt(value) ? [tekst(value.stdout), tekst(value.stderr)] : [tekst(value)]
  if (objekt(value) && Array.isArray(value.inspected)) {
    for (const item of value.inspected) {
      if (['string', 'number', 'boolean'].includes(typeof item)) lines.push(String(item))
      else if (!lines.includes('Struktureret værdi udeladt')) lines.push('Struktureret værdi udeladt')
    }
  }
  if (fejl && !lines.includes(fejl)) lines.push(fejl)
  return { ud: lines.filter(Boolean).join('\n'), exit, fejl, afkortet }
}

export function visKommando(s: string) {
  return klipLangeLinjer(ryd(s)
    // eslint-disable-next-line no-control-regex
    .replace(/\x1b\[[0-9;]*m/g, '')
    .replace(/-----BEGIN [^\n]*PRIVATE KEY-----[\s\S]*/gi, '[skjult]')
    .replace(/:\/\/[^/\s@]+@/g, '://[skjult]@')
    .replace(/(?:--(?:password|token|secret|api-key)|-u)\s+\S.*/gi, '[skjult]')
    .replace(/\b(?:sk-[\w-]{12,}|gh[pousr]_\w{12,}|github_pat_\w{12,}|eyJ[\w-]+\.[\w-]+\.[\w-]+)/g, '[skjult]')
    .replace(/\b(bearer\s+|(?:[\w-]*(?:token|password|secret|api[_-]?key)|authorization|cookie|passwd|password|pwd)["']?\s*[:=]\s*).*/gi, '$1[skjult]'))
}

const FarvetKommando = memo(function FarvetKommando({ code }: { code: string }) {
  // Tokenise only the masked display value. Bound DOM work for long scripts.
  if (code.length > 12000) return <>{code}</>
  return <>{fallbackTokens(code).map((line, i) =>
    <span key={i}>{i > 0 && '\n'}{line.map((part, j) =>
      <span key={j} style={part.htmlStyle as CSSProperties}>{part.content}</span>)}</span>)}</>
})

export function kommandoUdfald(b: Kald, streaming: boolean) {
  const aktiv = streaming && !b.roundComplete && !b.anomali && b.result == null && (b.status ?? 'running') === 'running'
  const { ud, exit, fejl, afkortet } = udlaes(b.result)
  const failed = b.status === 'error' || !!fejl || (exit != null && exit !== 0)
  const status = failed ? 'Fejl' : aktiv ? 'Kører' : b.anomali === 'uden-resultat' || b.result == null ? 'Ukendt udfald' : ''
  return { aktiv, failed, status, exit, afkortet, ud }
}

// Ved live SSE ligger argumenterne ofte kun i input_json_delta, også
// efter resultatet. Brug kun komplette objekter og kendte felter på roden.
export function bashInput(b: Kald) {
  let input = b.input
  if (b.partialJson && !Object.keys(input).length) {
    try {
      const parsed: unknown = JSON.parse(b.partialJson)
      if (objekt(parsed)) input = parsed
    } catch { /* Afvent resten af argumenterne. */ }
  }
  return { command: tekst(input.command) || tekst(input.cmd), description: tekst(input.description) }
}

export function KommandoDetalje({ b, streaming }: { b: Kald; streaming: boolean }) {
  const script = b.name === 'run_code' || b.name === 'operator_run_code'
  // En allerede åbnet fold må vise første komplette tekstfelt undervejs.
  // Rundelinjen ovenfor kræver hele objektet og bevis for udførelse.
  const partial = !script && streaming && !b.result && !Object.keys(b.input).length
    ? /^\s*\{\s*"command"\s*:\s*("(?:[^"\\]|\\.)*")/.exec(b.partialJson ?? '')?.[1] : undefined
  let preview = ''
  if (partial) {
    try { preview = tekst(JSON.parse(partial)) } catch { preview = '' }
  }
  const command = script ? tekst(b.input.code) : bashInput(b).command || preview
  const { aktiv, failed, status, exit, afkortet, ud } = kommandoUdfald(b, streaming)
  const output = aktiv ? b.liveOutput ?? '' : ud
  return <TerminalVisning {...{command, output, aktiv, failed, status, exit}} name={b.name}
    liveCut={b.liveOutputTruncated} cut={b.resultAfkortet || afkortet} />
}

export function UnderkaldDetalje({ child, active }: { child: PtcChild; active: boolean }) {
  if (!child.commandPreview) return null
  return <TerminalVisning command={child.commandPreview} output={child.outputPreview ?? ''} aktiv={active}
    failed={child.status === 'error' || (child.exitCode != null && child.exitCode !== 0)}
    emptyLabel={child.outputPreview === undefined ? 'Resultatet er ikke tilgængeligt' : 'Tomt resultat'}
    name={child.tool} cut={child.previewTruncated} exit={child.exitCode} />
}

function TerminalVisning({ name, command, output, aktiv, failed, status, exit, liveCut, cut, emptyLabel }: {
  name: string; command: string; output: string; aktiv: boolean; failed: boolean; status?: string
  exit?: number; liveCut?: boolean; cut?: boolean; emptyLabel?: string
}) {
  const p = politikFor(name)
  const u = behold(visKommando(output), p)
  return <div className="rv-term rv-kommando" data-exit={exit} data-fejl={failed || undefined}>
    <div className="rv-kh chat-shiki">{command ? <FarvetKommando code={visKommando(command)} /> : (aktiv ? 'Klargør kommando…' : 'Ingen synlig kommando')}</div>
    <div className="rv-kommando-ud">
      <pre>{u.hoved || (aktiv ? 'Kører stadig · intet output endnu' : emptyLabel ?? 'Intet synligt resultat')}</pre>
      {u.klippet && <div>{klausul(u, p)}</div>}
      {u.hale && <pre>{u.hale}</pre>}
      {liveCut && <div>live output afkortet</div>}
      {cut && <div>Resultat afkortet</div>}
    </div>
    {status && <span>{status}</span>}
    <span className="rv-kald-foot">{name === 'bash' ? 'Bash' : name}
      {exit != null && <> · <span className="rv-exit">exit code {exit}</span></>}
    </span>
  </div>
}
