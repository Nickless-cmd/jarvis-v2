import { scriptStart } from './bashScript'
import { useId, useRef, useState, type ReactNode } from 'react'
import { Check, ChevronRight, Code2, Terminal } from 'lucide-react'
import type { ContentBlock, PtcChild } from '../../lib/sseProtocol'
import { ptcTrinTekst } from '../../lib/rundeTrin'
import { egenBeskrivelse } from '../../lib/toolRound'
import { useFoldPosition } from './useFoldPosition'
import { bashInput, KommandoDetalje, UnderkaldDetalje, visKommando, kommandoUdfald } from './KommandoDetalje'
import './kaldFold.css'

type Kald = Extract<ContentBlock, { type: 'tool_use' }>

function KaldFold({ program, direct, title, status, ms, error, running, children }: {
  program?: string; direct?: boolean; title: string; status: string; ms?: number; error: boolean; running: boolean; children: ReactNode
}) {
  const [open, toggle] = useState(false)
  const ref = useRef<HTMLButtonElement>(null)
  const anchor = useFoldPosition(ref, open)
  const id = useId()
  const Icon = program ? Code2 : Terminal
  return <div className="rv-r rv-kald" data-kind={program ? 'program' : 'terminal'}
    data-fejl={error ? '' : undefined} data-koerer={running ? '' : undefined}>
    <button ref={ref} type="button" className={program ? 'rv-program' : 'rv-kald-trin'}
      aria-expanded={open} aria-controls={id} onClick={() => { anchor(); toggle(v => !v) }}>
      <Icon aria-hidden="true" size={15}/>
      {direct && title !== 'Bash' && <span className="rv-kald-tool">Bash</span>}
      <span className="rv-sumT">{program ? 'Vis program' : title}</span>
      {program && title && <span className="rv-kald-sr">{title}</span>}
      <span className="rv-kald-meta">
        {program && <span>{program}</span>}
        {status === 'Færdig' ? <><span className="rv-kald-sr">Færdig{ms != null ? ' · ' : ''}</span>
          {ms != null && <span>{ms} ms</span>}<Check size={14} aria-hidden="true" /></>
          : <span>{status}{ms != null && ' · ' + ms + ' ms'}</span>}
      </span>
      <ChevronRight className="rv-kald-pil" size={13} aria-hidden="true"/>
    </button>
    <div id={id} className="rv-kald-indhold" hidden={!open}>{open && children}</div>
  </div>
}

// Use only the observed call. Neither a script body nor a compound command proves extra steps.
function childTitle(child: PtcChild) {
  const command = visKommando(child.commandPreview ?? '').trim()
  if (child.tool !== 'bash') return visKommando(ptcTrinTekst(child))
  if (!command) return ptcTrinTekst(child)
  if (scriptStart(child.commandPreview ?? '')) return 'Kør script'
  return bashHandling(command) || command.replace(/\s+/g, ' ')
}

export function bashHandling(command: string) {
  if (/^git\s+status\b/.test(command)) return 'Tjek ændringer i Git'
  if (/^git\s+log\b/.test(command)) return 'Læs Git-historik'
  if (/^(pgrep|ps|pidof)\b/.test(command)) return 'Tjek processen'
  if (/^(tail|head)\b/.test(command)) return 'Læs filudsnit'
  if (/^(ls|find)\b/.test(command)) return 'Undersøg mappen'
  return ''
}

export function TerminalKald({ b, streaming }: { b: Kald; streaming: boolean }) {
  const program = b.name === 'run_code' || b.name === 'operator_run_code'
  const { aktiv, failed, status } = kommandoUdfald(b, streaming)
  const input = program ? undefined : bashInput(b)
  const description = egenBeskrivelse(b.name, input ?? b.input, program ? b.partialJson : undefined)
  const firstWord = input && streaming && !input.command && !Object.keys(b.input).length
    ? /^\s*\{\s*"command"\s*:\s*"([\w./-]+)\s/.exec(b.partialJson ?? '')?.[1] : ''
  const script = input && scriptStart(input.command)
  const label = description || (script ? 'Kør script' : input && visKommando(input.command).replace(/\s+/g, ' ')) || firstWord
  return <>
    <KaldFold direct={!program} program={program ? b.name : undefined} title={visKommando(label || (program ? '' : 'Bash'))}
      running={aktiv} error={failed} status={status || 'Færdig'}>
      <KommandoDetalje b={b} streaming={streaming} />
      {program && !aktiv && !b.ptcChildren?.length &&
        <p className="rv-kald-mangler">Kun programmet er registreret. Der er ingen separate oplysninger om underkald.</p>}
    </KaldFold>
    {!!b.ptcChildren?.length && <div role="group" aria-label="Underkald">
      {b.ptcChildren.map(child => {
        const active = aktiv && child.status === 'running'
        const failed = child.status === 'error' || (child.exitCode != null && child.exitCode !== 0)
        const state = active ? 'Kører' : child.failureReason === 'denied' ? 'Afvist'
          : child.failureReason === 'cancelled' ? 'Afbrudt' : failed ? 'Fejl'
          : child.status === 'done' ? 'Færdig' : 'Ukendt udfald'
        return <KaldFold key={child.id} title={childTitle(child)} status={state} ms={child.durationMs}
          running={active} error={failed && !child.failureReason}>
          {child.commandPreview ? <UnderkaldDetalje child={child} active={active} />
            : <p className="rv-kald-mangler">Ingen kommandodetaljer tilgængelige</p>}
        </KaldFold>
      })}
    </div>}
  </>
}
