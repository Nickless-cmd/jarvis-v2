import { evidenceKey, roundNote } from '../../lib/evidenceIdentity'
import { useContext, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { PanelContext } from '../../contexts/PanelContext'
import type { InspectorTarget } from '../../lib/inspectorTargets'
import { ArrowLeft, ChevronDown, ChevronRight, Circle, CircleCheck, CircleDot, CirclePause, FileText, Paperclip } from 'lucide-react'
import type { ChatMessage } from '../../lib/apiTypes'
import type { ContentBlock } from '../../lib/sseProtocol'
import { planHistory, workPlans, type PlanCall, type WorkStep } from '../../lib/workPlan'
import { lineLabel, type PlanDraft } from '../../hooks/usePlanDraft'
import '../../styles/work-plan.css'

export interface PlanSource {
  session: string
  messages: ChatMessage[]
  live?: { id: string; blocks: ContentBlock[] }
  draft: PlanDraft
}

const state = {
  pending: ['Kommende', Circle], completed: ['Udført', CircleCheck],
  in_progress: ['I gang', CircleDot], paused: ['På pause', CirclePause],
} as const

function StepIcon({ step }: { step: WorkStep }) {
  const [label, Icon] = state[step.status]
  return <Icon size={14} role="img" aria-label={label} />
}

type Detail = { run: string; step: string; text: string; call?: PlanCall }

export function FileLines({ run, call, draft }: { run: string; call: PlanCall; draft: PlanDraft }) {
  const file = call.file!
  const [line, select] = useState(file.first)
  const ref = { path: file.path, line, run, call: call.id, round: call.round, message: call.message, revision: file.revision }
  const panel = useContext(PanelContext)
  const jump = useRef<HTMLButtonElement>(null)
  const opened = useRef<InspectorTarget | null>(null)
  useLayoutEffect(() => {
    if (!opened.current || panel?.target === opened.current) return
    opened.current = null
    if (!panel?.open) jump.current?.focus({ preventScroll: true })
  }, [panel?.target, panel?.open])
  const added = draft.items.some(r => lineLabel(r) === lineLabel(ref))
  return <>
    <p>{file.path} · L{file.first}–{file.first + file.lines.length - 1}</p>
    <small>Gemt læsning · {call.id}{roundNote(call.round)}{file.clipped ? ' · afkortet' : ''}</small>
    {panel && call.message && <button className="work-row" type="button" ref={jump} onClick={() => {
      const target: InspectorTarget = { type: 'recorded-file', location: ref, excerpt: file }
      opened.current = target
      panel.openTarget(target)
    }}><FileText size={14} />Vis gemt udsnit ved linje {line}</button>}
    <div className="work-lines" role="group" aria-label="Vælg en linje">
      {file.lines.map((value, i) => <button type="button" key={i} aria-pressed={file.first + i === line}
        onClick={() => select(file.first + i)}>
        <span>{file.first + i}</span><code>{value}</code>
      </button>)}
    </div>
    <button className="work-row" type="button" disabled={added} onClick={() => draft.add(ref)}>
      <Paperclip size={14} />{added ? 'Linje ' + line + ' er i kladden' : 'Føj linje ' + line + ' til kladden'}
    </button>
  </>
}

/** A local history inside Environment preserves the selected step while the
 * surrounding stream advances. The parent keys it by login, session and root. */
export function WorkPlan({ source, expanded, toggle }: {
  source: PlanSource; expanded: boolean; toggle: () => void
}) {
  const { session, messages, live, draft } = source
  const history = useMemo(() => planHistory(messages), [messages])
  const saved = useMemo(() => workPlans(session, history), [history, session])
  const liveId = live?.id
  const blocks = live?.blocks
  const plans = useMemo(() => {
    if (!liveId || !blocks) return saved
    const group = history.get(liveId)
    const current = workPlans(session, group ? new Map([[liveId, group]]) : new Map(), { id: liveId, blocks })
    return [...current, ...saved.filter(p => p.run !== liveId)]
  }, [liveId, blocks, history, saved, session])
  const [pinned, pin] = useState<string>()
  const [detail, show] = useState<Detail>()
  const plan = plans.find(p => p.run === (detail?.run ?? pinned ?? liveId ?? plans[0]?.run))
  const step = plan?.steps.find(s => s.id === detail?.step && s.text === detail.text)
  const available = !detail?.call || step?.calls.some(c => c.id === detail.call?.id && c.round === detail.call.round &&
    (!detail.call.message || c.message === detail.call.message) && c.file &&
    c.file.path === detail.call.file?.path && c.file.first === detail.call.file.first &&
    c.file.revision === detail.call.file.revision &&
    c.file.lines.length === detail.call.file.lines.length && c.file.lines.every((v, i) => detail.call?.file?.lines[i] === v))
  const title = useRef<HTMLParagraphElement>(null)
  const last = useRef<HTMLButtonElement | null>(null)
  const fileButton = useRef<HTMLButtonElement | null>(null)
  const previous = useRef<Detail | undefined>(undefined)
  useLayoutEffect(() => {
    if (previous.current?.call && !detail?.call && detail) fileButton.current?.focus()
    else if (detail) title.current?.focus()
    else if (previous.current) last.current?.focus()
    previous.current = detail
  }, [detail])
  if (!plans.length && !detail && !pinned) return null
  const done = plan?.steps.filter(s => s.status === 'completed').length
  const back = () => show(detail?.call && step ? { ...detail, call: undefined } : undefined)
  return <>
    <div className="miljoe-skel" />
    <section className="miljoe-sec work-plan" aria-label="Arbejdsplan" onKeyDown={e => {
      if (expanded && detail && e.key === 'Escape') { e.stopPropagation(); back() }
    }}>
      <button type="button" className="miljoe-sec-toggle" aria-expanded={expanded} onClick={toggle}>
        <span className="miljoe-navn">Arbejdsplan</span>
        {plan && <small>{plan.completeList ? done + ' af ' + plan.steps.length : 'Delvis visning'}</small>}
        {expanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
      </button>
      {expanded && <>
        {!detail && plans.length === 1 && plan && !liveId && <small>Gemt tur · {plan.run}</small>}
        {!detail && (plans.length > 1 || !plan || (liveId && liveId !== plan?.run)) &&
          <select aria-label="Vælg tur" value={plan?.run ?? ''} onChange={e => pin(e.target.value === liveId ? undefined : e.target.value || undefined)}>
            {!plan && <option value="">Vælg en tidligere plan</option>}
            {plan && liveId && !plans.some(p => p.run === liveId) && <option value="">Følg aktiv tur</option>}
            {plans.map(p => <option key={p.run} value={p.run}>{p.run === liveId ? 'Aktiv tur' : 'Gemt tur'} · {p.run}</option>)}
          </select>}
        {detail && <button className="work-row" type="button" onClick={back}>
          <ArrowLeft size={14} />{detail.call && step ? 'Tilbage til trinnet' : 'Tilbage til planen'}
        </button>}
        {!plan || !available || (detail && !step) ? <p tabIndex={-1} ref={title} role="status">
          {detail || pinned ? 'Det valgte trin eller filudsnit er ikke længere tilgængeligt.' : 'Den aktive tur har endnu ingen bekræftet plan.'}
        </p> : detail && step ? <>
          <p tabIndex={-1} ref={title}><strong>{step.text}</strong></p>
          <small>{state[step.status][0]} · Tur {plan.run}</small>
          {detail.call ? <FileLines run={plan.run} call={detail.call} draft={draft} /> : <>
            <p>{step.event.name} · {step.event.id}{step.event.message && ' · besked ' + step.event.message}</p>
            {step.calls.length > 0 && <small>Kald efter trinmarkeringen</small>}
            {step.calls.map(c => c.file
              ? <button className="work-row" type="button" key={evidenceKey(c.id, c.round)}
                  ref={node => { if (node && c.id === previous.current?.call?.id && c.round === previous.current.call.round) fileButton.current = node }}
                  data-call={c.id} onClick={() => show({ ...detail, call: c })} title={c.file.path}>
                  <FileText size={14} />{c.file.path} · L{c.file.first}–{c.file.first + c.file.lines.length - 1}{roundNote(c.round)}
                </button>
              : <p key={evidenceKey(c.id, c.round)}>{c.name} · {c.id}{roundNote(c.round)} · {c.status === 'error' ? 'Fejl' : c.status === 'running' ? 'Kører' : 'Registreret'}
                  {c.name === 'read_file' && ' · linjer utilgængelige'}</p>)}
          </>}
        </> : <>
          <div className="work-progress" aria-hidden>{plan.steps.map(s => <i key={s.id} data-state={s.status} />)}</div>
          {plan.steps.map(s => <button type="button" className="work-row" key={s.id} data-state={s.status}
            ref={node => { if (node && previous.current?.step === s.id) last.current = node }}
            title={s.text} onClick={() => { pin(plan.run); show({ run: plan.run, step: s.id, text: s.text }) }}>
            <StepIcon step={s} /><span>{s.text}</span>{s.status === 'in_progress' && <small>I gang</small>}
          </button>)}
        </>}
      </>}
    </section>
  </>
}
