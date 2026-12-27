import { useEffect, useId, useState } from 'react'
import { emitPauseSvar, type PauseAsk } from '../../lib/pauseAsk'
import '../../styles/pause-ask.css'

/** Only option labels become interactive. Tool text remains inert.
 *
 *  `onLuk` er krydset: brugeren vil ikke svare på spørgsmålet. Uden en vej ud
 *  ville et levende run vente for evigt på et svar, og composeren ville låse —
 *  dens kø tømmes først når run'et slutter (15/11-2026, Bjørn). */
export function PauseAndAskCard({ ask, onLuk, onAnswer, pending = false, offline = false, error }: {
  ask: PauseAsk; onLuk?: () => void; onAnswer?: (answer: string) => void; pending?: boolean; offline?: boolean; error?: string
}) {
  const [selected, setSelected] = useState<string[]>([])
  const [ownAnswer, setOwnAnswer] = useState('')
  const [submittedAnswer, setSubmittedAnswer] = useState('')
  const submitted = pending || submittedAnswer.length > 0
  const ownId = useId()
  const identity = JSON.stringify([ask.question, ask.options, ask.allowMultiple])

  useEffect(() => {
    setSelected([])
    setOwnAnswer('')
    setSubmittedAnswer('')
  }, [identity])

  const choose = (option: string) => {
    if (submitted) return
    setSelected((current) => ask.allowMultiple
      ? current.includes(option) ? current.filter((item) => item !== option) : [...current, option]
      : [option])
  }

  const send = () => {
    if (submitted) return
    const own = ownAnswer.trim()
    const answer = own || (ask.allowMultiple
      ? selected.length ? `Jeg vælger:\n${ask.options.filter((o) => selected.includes(o)).map((o) => `- ${o}`).join('\n')}` : ''
      : selected[0] || '')
    if (!answer) return
    if (onAnswer) return onAnswer(answer)
    setSubmittedAnswer(answer)
    emitPauseSvar(answer)
  }

  return (
    <section className={`pauseask haste-${ask.urgency}`} aria-label="Spørgsmål fra Jarvis">
      <div className="pauseask-head">
        <span className="pauseask-pulse" aria-hidden="true" />
        <span>Jarvis venter på dig</span>
        {onLuk && (
          <button type="button" className="pauseask-luk" aria-label="luk" title="Luk uden at svare" disabled={pending || offline} onClick={onLuk}>×</button>
        )}
      </div>
      <p className="pauseask-q">{ask.question}</p>
      {ask.context && <p className="pauseask-ctx">{ask.context}</p>}
      {ask.options.length > 0 && (
        <div className="pauseask-valg" aria-label={ask.allowMultiple ? 'Vælg flere muligheder' : 'Vælg én mulighed'}>
          {ask.options.map((option) => (
            <button key={option} type="button" className="pauseask-btn" aria-pressed={selected.includes(option)}
              onClick={() => choose(option)} disabled={submitted}>
              {ask.allowMultiple && <span className="pauseask-circle" aria-hidden="true">{selected.includes(option) ? '●' : ''}</span>}
              <span>{option}</span>
            </button>
          ))}
        </div>
      )}
      <label className="pauseask-own-label" htmlFor={ownId}>Skriv dit eget svar</label>
      <input id={ownId} className="pauseask-own" value={ownAnswer} onChange={(event) => setOwnAnswer(event.target.value)} disabled={submitted} placeholder="Dit svar…" />
      <div className="pauseask-actions">
        {error && <span role="alert">{error}</span>}
        <button type="button" className="pauseask-send" onClick={send} disabled={submitted || offline || (!ownAnswer.trim() && selected.length === 0)}>
          {pending ? 'Sender …' : offline ? 'Afventer forbindelse …' : submitted ? 'Svar sendt' : 'Send svar'}
        </button>
      </div>
      {submittedAnswer && <p className="pauseask-sent" role="status">Dit svar: {submittedAnswer}</p>}
    </section>
  )
}
