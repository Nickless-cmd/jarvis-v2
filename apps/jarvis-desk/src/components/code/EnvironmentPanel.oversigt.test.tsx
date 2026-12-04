import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { EnvironmentPanel } from './EnvironmentPanel'

/**
 * Miljø er en OVERSIGTSKOLONNE (1:1 efter referencebillede 01, 02, 03, 09–12).
 *
 * Fem faste sektioner: Environment, Context (udfoldelig), Subagenter (udfoldelig),
 * Outputs (udfoldelig) og Background tasks (kompakt status).
 * Panelet ejer IKKE de øvrige paneler (Terminal, Ændringer, Browser, Filer, Baggrund).
 */

vi.mock('../../lib/api', () => ({
  getGitStatus: vi.fn().mockResolvedValue({
    branch: 'codex/code-pacing-soft',
    dirty: 0, added: 0, removed: 0,
    is_git: true, repo: 'jarvis-v2', host: 'jarvis-v2', link: 'ok',
  }),
  apiFetch: vi.fn().mockResolvedValue({ wakeups: { pending: [], fired: [], consumed: [] } }),
  pingServer: vi.fn().mockResolvedValue(12),
}))

vi.mock('../../lib/coworkApi', () => ({
  getReviewAendringer: vi.fn().mockResolvedValue({
    files: [
      { path: 'CHAT_MODE_AUDIT.md', added: 3, removed: 1 },
      { path: 'apps/jarvis-desk/src/views/ChatView.tsx', added: 9, removed: 2 },
    ],
  }),
  getKontekst: vi.fn().mockResolvedValue({
    har_data: true,
    filer: ['AGENTS.md', 'DEVLOG.md'],
    udeladt: [],
    kilder: ['memory'],
    tegn: 4000,
    dele: 2,
  }),
}))

vi.mock('../../lib/jobsApi', () => ({
  listJobs: vi.fn().mockResolvedValue({
    jobs: [],
    bridge_ok: true,
    uspecificeret: 0,
  }),
  stopJob: vi.fn().mockResolvedValue(undefined),
  varighed: (s: number) => `${Math.round(s)}s`,
}))

vi.mock('../../lib/agentContractApi', () => ({
  getKontraktOverblik: vi.fn().mockResolvedValue({
    agents: [
      { agent_id: 'a1', role: 'executor', bucket: 'active', goal: 'bygger' },
      { agent_id: 'a2', role: 'critic', bucket: 'done', goal: 'review' },
      { agent_id: 'a3', role: 'critic', bucket: 'done', goal: 'review' },
      { agent_id: 'a4', role: 'critic', bucket: 'failed', goal: 'review' },
    ],
  }),
  kontraktStop: vi.fn().mockResolvedValue({ receipt: { accepted: true } }),
}))

vi.mock('../../lib/routinesApi', () => ({
  listRoutines: vi.fn().mockResolvedValue([]),
  routineAction: vi.fn().mockResolvedValue(undefined),
}))

vi.mock('./BranchVaelger', () => ({
  BranchVaelger: ({ aktuel }: { aktuel: string }) => <span>{aktuel}</span>,
}))

vi.mock('./WorkspaceVaelger', () => ({
  WorkspaceVaelger: () => <span>workspace-vaelger</span>,
}))

const cfg = { apiBaseUrl: 'http://x', authToken: 't' }

function vis(props: Record<string, unknown> = {}) {
  return render(
    <EnvironmentPanel
      config={cfg}
      kind="container"
      root="repo"
      working
      hasHistory
      sessionId="s1"
      kontekstTokens={72000}
      overheadTokens={4000}
      komprimerVed={80000}
      {...props}
    />,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('EnvironmentPanel — 1:1 oversigt', () => {
  it('viser repository, sti, gren og reel forbindelsesstatus', async () => {
    vis()
    expect(await screen.findByText('codex/code-pacing-soft')).toBeInTheDocument()
    expect(screen.getAllByText('jarvis-v2').length).toBeGreaterThan(0)
    expect(screen.getByText(/\/media\/projects/)).toBeInTheDocument()
    expect(await screen.findByText('12 ms')).toBeInTheDocument()
  })

  it('viser kompakt kontekst-procent og folder detaljeret fordeling ud ved klik', async () => {
    const onCompact = vi.fn()
    vis({ onManualCompact: onCompact })
    expect(await screen.findByText('90%')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /Context/i }))
    expect(await screen.findByText('90% used')).toBeInTheDocument()
    expect(screen.getByText('Messages')).toBeInTheDocument()
    expect(screen.getByText('Free space')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Compact session' }))
    expect(onCompact).toHaveBeenCalledTimes(1)
  })

  it('viser kørende subagenter med status-ikon når listen foldes ud', async () => {
    vis()
    // Foldet: kun de agenter der kræver opmærksomhed — den kørende og den
    // fejlede. De to færdige tælles ikke med, for de er ikke nyt for nogen.
    expect(await screen.findByText('2 aktive')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /Subagenter/i }))
    // Den fejlede agent findes KUN her — baggrundslisten viser kun de kørende,
    // så teksten beviser at det er subagent-listen der åbnede.
    expect(await screen.findByText('review')).toBeInTheDocument()
    // Samme status-ikon-form som Tasks-rækken bruger.
    expect(document.querySelectorAll('.miljoe-task-status').length).toBeGreaterThan(0)
  })

  it('viser læsbare filnavne i Outputs uden at lange interne stier dominerer', async () => {
    vis()
    expect(await screen.findByText('CHAT_MODE_AUDIT.md')).toBeInTheDocument()
    // Kun basename vises; fuld sti ligger i title-attributten.
    const btn = screen.getByRole('button', { name: 'ChatView.tsx' })
    expect(btn).toHaveAttribute('title', 'apps/jarvis-desk/src/views/ChatView.tsx')
  })

  it('viser kompakt baggrundsstatus fra autoritative data og åbner panelet ved klik', async () => {
    const onOpenBg = vi.fn()
    vis({ onOpenBackground: onOpenBg })
    expect(await screen.findByText('bygger')).toBeInTheDocument()
    expect(screen.getByText('2 finished')).toBeInTheDocument()
    expect(screen.getByText('1 failed')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /2 finished/i }))
    expect(onOpenBg).toHaveBeenCalledTimes(1)
  })

  it('viser kilder og lader dem åbne inspectoren', async () => {
    const onOpenSource = vi.fn()
    vis({
      evidence: {
        sources: [{ url: 'https://docs.example.com/api', domaene: 'docs.example.com' }],
        tools: [], agents: [],
      },
      onOpenSource,
    })
    const knap = await screen.findByRole('button', { name: 'docs.example.com' })
    await userEvent.click(knap)
    expect(onOpenSource).toHaveBeenCalled()
  })

  it('rendres OGSÅ i en ny samtale — panelet skjuler sig ikke', () => {
    const { container } = vis({ working: false, hasHistory: false })
    expect(container.querySelector('.miljoe')).not.toBeNull()
  })
})

describe('EnvironmentPanel — arkitekturen', () => {
  it('er en selvstændig oversigt og indlejrer ikke de øvrige paneler', async () => {
    const { container } = vis()
    await screen.findByText('90%')
    expect(container.querySelector('.side-skinne')).not.toBeInTheDocument()
    expect(container.querySelector('.changes-panel')).not.toBeInTheDocument()
    expect(container.querySelector('.jobs-panel')).not.toBeInTheDocument()
    expect(container.querySelector('.jbrowser')).not.toBeInTheDocument()
    expect(container.querySelector('.terminal-panel')).not.toBeInTheDocument()
    expect(container.querySelector('.files-panel')).not.toBeInTheDocument()
  })
})
