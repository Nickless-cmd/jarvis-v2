import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { EnvironmentPanel } from './EnvironmentPanel'

/**
 * Miljø er en KOMPAKT OVERSIGT (Bjørn 4/12-2026).
 *
 * Testene værner to ting: at oversigten viser det den skal, og at panelet ikke
 * udvikler sig til en container for de øvrige paneler. Den anden er lige så
 * vigtig som den første — den var netop fejlen: miljøet blev en skal med
 * ændringer, baggrund og browser indlejret som ekspanderbare sektioner.
 */

vi.mock('../../lib/api', () => ({
  getGitStatus: vi.fn().mockResolvedValue({
    branch: 'codex/code-pacing-soft',
    dirty: 0, added: 0, removed: 0,
    is_git: true, repo: 'jarvis-v2', host: 'jarvis-v2', link: 'ok',
  }),
  apiFetch: vi.fn().mockResolvedValue({ wakeups: { pending: [], fired: [], consumed: [] } }),
}))

vi.mock('../../lib/connectorsApi', () => ({
  getConnectors: vi.fn().mockResolvedValue([
    { id: 'gmail', name: 'Gmail', connected: true, enabled: true, status: 'ok' },
    { id: 'slack', name: 'Slack', connected: false, enabled: false, status: 'ok' },
  ]),
  setEnabled: vi.fn().mockResolvedValue(undefined),
}))

vi.mock('../../lib/coworkApi', () => ({
  getReviewAendringer: vi.fn().mockResolvedValue({
    files: [
      { path: 'CHAT_MODE_AUDIT.md', added: 3, removed: 1 },
      { path: 'apps/jarvis-desk/src/views/ChatView.tsx', added: 9, removed: 2 },
    ],
  }),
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
}))

vi.mock('../../lib/routinesApi', () => ({
  listRoutines: vi.fn().mockResolvedValue([]),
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
      kontekstTokens={72}
      komprimerVed={80}
      {...props}
    />,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('EnvironmentPanel — den kompakte oversigt', () => {
  it('viser repository, sti og gren', async () => {
    vis()
    expect(await screen.findByText('codex/code-pacing-soft')).toBeInTheDocument()
    // «jarvis-v2» staar baade som repo og som vaert — begge er rigtige.
    expect(screen.getAllByText('jarvis-v2').length).toBeGreaterThan(0)
    expect(screen.getByText('/media/projects')).toBeInTheDocument()
  })

  it('viser kontekst som procent af komprimerings-loftet', async () => {
    vis()
    // 72 af 80 = 90 %
    expect(await screen.findByText('90%')).toBeInTheDocument()
  })

  it('viser hvor mange connectors der skal genoprettes', async () => {
    vis()
    expect(await screen.findByText('1 at genoprette')).toBeInTheDocument()
  })

  it('viser de synlige outputs', async () => {
    vis()
    expect(await screen.findByText('CHAT_MODE_AUDIT.md')).toBeInTheDocument()
  })

  it('viser kompakt baggrundsstatus: kørende, færdige og fejlede', async () => {
    vis()
    expect(await screen.findByText('1 kører')).toBeInTheDocument()
    expect(screen.getByText('2 færdige')).toBeInTheDocument()
    expect(screen.getByText('1 fejlede')).toBeInTheDocument()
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

  it('tilbyder opret side-opgave', async () => {
    const onOpret = vi.fn()
    vis({ onOpretSideOpgave: onOpret })
    await userEvent.click(await screen.findByRole('button', { name: /opret side-opgave/i }))
    expect(onOpret).toHaveBeenCalled()
  })

  it('rendres OGSÅ i en ny samtale — panelet skjuler sig ikke', () => {
    // REGRESSION (målt 4/12-2026). Panelet havde `const everRan = hasHistory ||
    // working` og `if (!everRan) return null`. I en ny samtale er begge falske,
    // så panelet returnerede null netop der hvor man har mest brug for at se
    // miljøet — en mekanisme der så ud som om den fandtes, men hvis betingelse
    // gjorde den usynlig. Målt i den kørende klient: de tre andre paneler
    // rendrede, `.miljoe` var fraværende med `jarvis-desk:panel:env = "true"`.
    const { container } = vis({ working: false, hasHistory: false })
    expect(container.querySelector('.miljoe')).not.toBeNull()
  })
})

describe('EnvironmentPanel — arkitekturen', () => {
  it('er ét panel — ikke en container med ekspanderbare sektioner', async () => {
    const { container } = vis()
    await screen.findByText('90%')
    expect(container.querySelector('.side-skinne')).not.toBeInTheDocument()
    expect(container.querySelectorAll('.side-skinne-sektion')).toHaveLength(0)
    expect(container.querySelectorAll('[aria-expanded]')).toHaveLength(0)
  })

  it('indeholder ikke de andre panelers indhold', async () => {
    const { container } = vis()
    await screen.findByText('90%')
    expect(container.querySelector('.changes-panel')).not.toBeInTheDocument()
    expect(container.querySelector('.jobs-panel')).not.toBeInTheDocument()
    expect(container.querySelector('.jbrowser')).not.toBeInTheDocument()
  })
})
