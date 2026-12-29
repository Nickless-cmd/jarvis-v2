import { useEffect, useState } from 'react'
import { Bot, ChevronDown, ChevronUp } from 'lucide-react'
import type { ApiConfig } from '../lib/api'
import { bucketLabel, getKontraktAgent, type ContractDetail } from '../lib/agentContractApi'

interface Props {
  config: ApiConfig
  agent: string
  assignment: string
  run?: string
}

function status(value: string) {
  if (value === 'completed' || value === 'succeeded') return 'Færdig'
  if (value === 'running') return 'Kører'
  return bucketLabel(value || 'unknown')
}

// An agent can be reused. Its latest assignment, run and bucket may belong to another task.
function describe(detail: ContractDetail | null, { agent, assignment, run }: Props) {
  if (!detail || detail.agent.agent_id !== agent) return null
  const linked = detail.assignments.find(a => a.assignment_id === assignment)
  if (!linked) return null
  const attempt = run && detail.runs.find(r => r.assignment_id === assignment && r.run_id === run)
  return {
    role: detail.agent.role || 'Agent',
    state: status(linked.status),
    attempt: attempt && [attempt.attempt_no ? 'Forsøg ' + attempt.attempt_no : 'Kørsel',
      attempt.model, status(attempt.status)].filter(Boolean).join(' · '),
  }
}

function AgentDetails({ config, agent, assignment, run }: Props) {
  const [revision, retry] = useState(0)
  const [result, setResult] = useState<{ source: ApiConfig; value: ReturnType<typeof describe> | 'error' }>()
  useEffect(() => {
    let current = true
    getKontraktAgent(config, agent).then(detail => {
      if (current) setResult({ source: config, value: describe(detail, { config, agent, assignment, run }) })
    }).catch(() => { if (current) setResult({ source: config, value: 'error' }) })
    return () => { current = false }
  }, [config, agent, assignment, run, revision])

  const value = result?.source === config ? result.value : undefined
  if (value === undefined) return <p role="status">Henter agent…</p>
  if (value === 'error') return <div role="alert">Agenten kunne ikke hentes.
    <button type="button" className="index-link" onClick={() => { setResult(undefined); retry(n => n + 1) }}>Prøv igen</button>
  </div>
  if (!value) return <p role="status">Tildelingen er ikke tilgængelig.</p>
  return <section className="search-task-progress" aria-label="Agentens tildeling">
    <strong>{value.role}</strong> · {value.state}
    {value.attempt && <p>{value.attempt}</p>}
    {run && !value.attempt && <p>Kørslen er ikke tilgængelig.</p>}
  </section>
}

export function SearchTaskAgent(props: Props) {
  const [open, toggle] = useState(false)
  const Chevron = open ? ChevronUp : ChevronDown
  return <>
    <button type="button" className="index-link search-task-conversation" aria-expanded={open}
      onClick={() => toggle(v => !v)}>
      <Bot size={16} aria-hidden="true" />
      {open ? 'Skjul agent og kørsel' : 'Vis agent og kørsel'}
      <Chevron size={16} aria-hidden="true" />
    </button>
    {open && <AgentDetails key={JSON.stringify([props.agent, props.assignment, props.run])} {...props} />}
  </>
}
