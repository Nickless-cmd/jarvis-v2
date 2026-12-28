import { startJobsStream, type JobsStreamHandlers } from '../../lib/jobsStream'
import { listRoutines, routineAction, type Routine } from '../../lib/routinesApi'
import { getKontraktOverblik } from '../../lib/agentContractApi'

import { act, render, screen, waitFor } from '@testing-library/react'
import { getKontekst, getReviewAendringer } from '../../lib/coworkApi'
import { listJobs, stopJob } from '../../lib/jobsApi'
import { paaAendringsFokus } from '../../lib/aendringsFokus'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { EnvironmentPanel } from './EnvironmentPanel'

/**
 * Miljø er en OVERSIGTSKOLONNE (1:1 efter referencebillede 01, 02, 03, 09–12).
 *
 * Fem faste sektioner: Environment, Context (udfoldelig), Subagenter (udfoldelig),
 * Kilder (udfoldelig) og Background tasks (kompakt status).
 * Panelet ejer IKKE de øvrige paneler (Terminal, Ændringer, Browser, Filer, Baggrund).
 */

vi.mock('../../lib/api', () => ({
  getGitStatus: vi.fn().mockResolvedValue({
    branch: 'codex/code-pacing-soft',
    dirty: 0, added: 0, removed: 0,
    is_git: true, repo: 'jarvis-v2', host: 'jarvis-v2', link: 'ok',
  }),
  // `apiFetch` betjener flere flader. Side-opgave-listen skal vaere en LISTE —
  // et objekt ville give nul raekker, og saa ville tildelings-vagten nedenfor
  // vaere groen uden at have maalt noget som helst.
  apiFetch: vi.fn().mockImplementation((_cfg: unknown, sti: string) => {
    if (String(sti).includes('/cowork/side-tasks')) {
      return Promise.resolve([{
        side_task_id: 'side-1',
        title: 'Ret tre datafejl i Mission Control',
        prompt: 'Ret de tre datafejl.',
        tldr: '',
        status: 'pending',
        created_at: '2026-12-05T22:00:00Z',
      }])
    }
    return Promise.resolve({ wakeups: { pending: [], fired: [], consumed: [] } })
  }),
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

// Side-opgave-listen kommer gennem en SSE-stroem (`startSideTasksStream` kalder
// raa `fetch`), ikke gennem `apiFetch`. Uden denne mock er listen tom uanset
// hvad apiFetch svarer — og saa maalte tildelings-vagten nul raekker.
vi.mock('../../lib/sideTasksStream', () => ({
  useSideTasks: () => ({
    opgaver: [{
      side_task_id: 'side-1',
      title: 'Ret tre datafejl i Mission Control',
      prompt: 'Ret de tre datafejl.',
      tldr: '',
      status: 'pending',
      created_at: '2026-12-05T22:00:00Z',
    }],
    fejl: '',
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

vi.mock('../../lib/jobsStream', () => ({
  startJobsStream: vi.fn(() => ({ abort: vi.fn() })),
}))

vi.mock('../../lib/routinesApi', () => ({
  rutineTitel: (r: Routine) => r.name,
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

function panel(props: Record<string, unknown>) {
  return (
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
    />
  )
}

function vis(props: Record<string, unknown> = {}) {
  return render(panel(props))
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('EnvironmentPanel — 1:1 oversigt', () => {
  it.each([['chat', 'Overblik'], ['code', 'Environment']])(
    'viser %s med titlen %s og husker arbejdsområdet i det valgte miljø', async (presentation, title) => {
      const preferenceScope = 'workspace-test-' + presentation
      const props = { presentation, preferenceScope }
      const user = userEvent.setup()
      const view = vis(props)
      expect(screen.getByText(title)).toBeInTheDocument()
      const workspace = screen.getByRole('button', { name: /Arbejdsområde/ })
      expect(workspace).toHaveAttribute('aria-expanded', 'true')
      expect(await screen.findByText('codex/code-pacing-soft')).toBeInTheDocument()
      workspace.focus()
      await user.keyboard('{Enter}')
      expect(workspace).toHaveAttribute('aria-expanded', 'false')
      expect(screen.queryByRole('button', { name: 'Environment menu' })).toBeNull()
      expect(screen.queryByText('codex/code-pacing-soft')).toBeNull()
      expect(screen.getByRole('button', { name: /Context/ })).toBeInTheDocument()
      view.unmount()
      const next = vis(props)
      expect(screen.getByRole('button', { name: /Arbejdsområde/ })).toHaveAttribute('aria-expanded', 'false')
      next.rerender(panel({ ...props, preferenceScope: preferenceScope + '-other' }))
      expect(screen.getByRole('button', { name: 'Environment menu' })).toBeInTheDocument()
      next.rerender(panel(props))
      await user.click(screen.getByRole('button', { name: /Arbejdsområde/ }))
      expect(screen.getByRole('button', { name: 'Environment menu' })).toBeInTheDocument()
      localStorage.removeItem('jarvis:env:folds:1:' + preferenceScope)
    },
  )
  it('viser repository, sti, gren og reel forbindelsesstatus', async () => {
    vis()
    expect(await screen.findByText('codex/code-pacing-soft')).toBeInTheDocument()
    expect(screen.getAllByText('jarvis-v2').length).toBeGreaterThan(0)
    expect(screen.getByText(/\/media\/projects/)).toBeInTheDocument()
    // Forbindelsesstatus: `link: 'ok'` betyder at fejl-linjen ikke vises.
    // Latency-ms blev fjernet sammen med ping-visningen (agent-commit
    // 68a86b64f), men paastanden blev ladt tilbage og fejlede siden —
    // den maalte en visning der ikke findes laengere.
    expect(screen.queryByText(/Broen er nede/)).not.toBeInTheDocument()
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

  it('aabner agentens panel naar man klikker paa en koerende subagent', async () => {
    // `onOpenAgent` blev sendt ind fra BAADE CodeView og ChatView, men ingen
    // raekke kaldte den — en doed prop. En koerende agent kunne altsaa ses i
    // listen, men aldrig foelges. Vagten holder klikket fast. (5/12-2026)
    const onOpenAgent = vi.fn()
    vis({ onOpenAgent })

    await userEvent.click(await screen.findByRole('button', { name: /^Subagenter/i }))
    const raekke = await screen.findByRole('button', { name: 'bygger' })
    await userEvent.click(raekke)

    expect(onOpenAgent).toHaveBeenCalledTimes(1)
    // objectContaining frem for calls[0][0]: med noUncheckedIndexedAccess er
    // indekseringen muligvis undefined, og vagten skal maale klikket — ikke
    // kaste en typefejl i bygget.
    expect(onOpenAgent).toHaveBeenCalledWith(expect.objectContaining({
      agentId: 'a1',
      role: 'executor',
    }))
  })

  it('viser pil i BEGGE tilstande paa alle foldbare sektioner', async () => {
    vis()
    // Context-formen (Bjørn 5/12-2026): pilen skal vaere synlig ogsaa naar
    // sektionen ER aabnet. Foer viste Tasks, Kilder og Subagenter kun en pil
    // naar de var lukkede — de KUNNE foldes, men de saa ikke ud som om de
    // kunne. Background tasks havde slet ingen sektionstoggle.
    // Forankret i starten: /Tasks/i ville ogsaa ramme «Background tasks», og
    // findByRole fejler paa flertydighed — ikke paa en manglende knap.
    for (const navn of [/^Context/, /^Subagenter/, /^Tasks/, /^Kilder/, /^Background tasks/]) {
      const knap = await screen.findByRole('button', { name: navn })
      expect(knap).toHaveAttribute('aria-expanded')
      expect(knap.querySelector('.miljoe-pil')).not.toBeNull()
    }

    // Tasks er aaben som standard. Pilen skal BLIVE efter et fold — det er
    // hele pointen, og den anden halvdel af reglen.
    const tasks = screen.getByRole('button', { name: /^Tasks/ })
    expect(tasks).toHaveAttribute('aria-expanded', 'true')
    await userEvent.click(tasks)
    expect(tasks).toHaveAttribute('aria-expanded', 'false')
    expect(tasks.querySelector('.miljoe-pil')).not.toBeNull()
  })

  it('viser læsbare filnavne i Kilder uden at lange interne stier dominerer', async () => {
    vis()
    expect(await screen.findByText('CHAT_MODE_AUDIT.md')).toBeInTheDocument()
    // Kun basename vises; fuld sti ligger i title-attributten.
    const btn = screen.getByRole('button', { name: 'ChatView.tsx' })
    expect(btn).toHaveAttribute('title', 'apps/jarvis-desk/src/views/ChatView.tsx')
  })

  it.each(['chat', 'code'])('%s tæller hele køen og bevarer adgangen til sene job og filer', async presentation => {
    const files = Array.from({ length: 7 }, (_, i) => ({
      path: 'src/' + i + '.ts', added: 1, removed: 0, binary: false,
    }))
    const jobs = Array.from({ length: 5 }, (_, i) => ({
      id: String(i), kilde: 'operator' as const, navn: 'Build ' + i,
      kommando: 'build', status: i === 4 ? 'paused' : 'running',
    }))
    vi.mocked(getReviewAendringer).mockResolvedValueOnce({
      files, branch: 'test', added: 7, removed: 0, diff: '', diff_truncated: false, risks: [],
    })
    vi.mocked(listJobs).mockResolvedValueOnce({ jobs, bridge_ok: true })
    vis({ presentation })
    const more = await screen.findByRole('button', { name: 'Vis alle 6 baggrundsopgaver' })
    expect(screen.queryByText('Build 4')).toBeNull()
    more.focus()
    await userEvent.keyboard('{Enter}')
    expect(more).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Build 4')).toBeVisible()
    expect(screen.getByText('På pause')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: /^Background tasks/ }))
    await userEvent.click(screen.getByRole('button', { name: /^Background tasks 6$/ }))
    expect(screen.getByText('Build 4')).toBeVisible()
    expect(screen.queryByText('6.ts')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Vis alle 7 ændrede filer' }))
    const focus = vi.fn()
    const unsubscribe = paaAendringsFokus(focus)
    try {
      await userEvent.click(screen.getByRole('button', { name: '6.ts' }))
      expect(focus).toHaveBeenCalledWith('src/6.ts')
    } finally { unsubscribe() }
    await userEvent.click(screen.getByRole('button', { name: 'Vis færre ændrede filer' }))
    expect(screen.queryByText('6.ts')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Stop Build 4' }))
    expect(stopJob).toHaveBeenCalledWith(cfg, jobs[4])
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

  it.each(['chat', 'code'])('%s åbner den præcise kontekstfil i Kilder, også efter den første side', async presentation => {
    vi.mocked(getKontekst).mockResolvedValueOnce({
      har_data: true, tegn: 120, dele: 3, kilder: ['memory'],
      filer: ['a/A.md', ...Array.from({ length: 11 }, (_, i) => String(i)), 'b/A.md'],
      udeladt: ['c/A.md'],
    })
    vis({ presentation })
    await userEvent.click(await screen.findByRole('button', { name: /^Kilder/ }))
    await userEvent.click(screen.getByRole('button', { name: /^Context/ }))
    await userEvent.click(await screen.findByRole('button', { name: /^Filer 13/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Vis alle 13 filer' }))
    const file = screen.getByRole('button', { name: 'Vis b/A.md i Kilder' })
    file.focus()
    await userEvent.keyboard('{Enter}')
    expect(screen.getByRole('button', { name: /^Kilder/ })).toHaveAttribute('aria-expanded', 'true')
    const row = await screen.findByRole('group', { name: 'Kontekstfil · b/A.md' })
    await waitFor(() => expect(row).toHaveFocus())
    expect(row).toHaveTextContent('sidste målte tur')
    expect(row).toHaveTextContent('b/A.md')
    expect(row).not.toHaveTextContent('a/A.md')
    await userEvent.click(screen.getByRole('button', { name: /^Udeladt/ }))
    expect(screen.getByText('c/A.md')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Vis c/A.md i Kilder' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: /^Kontekstkilder/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Vis memory i Kilder' }))
    await waitFor(() => expect(screen.getByRole('group', { name:'Kontekstkilde · memory' })).toHaveFocus())
    expect(row).not.toBeInTheDocument()
  })

  it('henter aldrig standardkontekst uden en valgt session', async () => {
    const { rerender } = vis({ sessionId: null })
    await userEvent.click(screen.getByRole('button', { name: /^Context/ }))
    rerender(panel({ sessionId: '  ' }))
    rerender(panel({ contextAvailable: false }))
    expect(getKontekst).not.toHaveBeenCalled()
  })

  it('bevarer en måling ved netfejl, men rydder den ved tab af adgang', async () => {
    const { rerender } = vis({ refreshKey: 0 })
    await userEvent.click(screen.getByRole('button', { name: /^Context/ }))
    await userEvent.click(await screen.findByRole('button', { name: /^Filer 2/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Vis AGENTS.md i Kilder' }))
    vi.mocked(getKontekst).mockRejectedValueOnce(new Error('offline'))
    rerender(panel({ refreshKey: 1 }))
    const retry = await screen.findByRole('button', { name: 'Prøv igen' })
    expect(screen.getByRole('group', { name: 'Kontekstfil · AGENTS.md' })).toHaveTextContent('senest kendte måling')
    vi.mocked(getKontekst).mockRejectedValueOnce({ statusCode: 403 })
    await userEvent.click(retry)
    await waitFor(() => expect(screen.queryAllByText('AGENTS.md')).toHaveLength(0))
    await userEvent.click(await screen.findByRole('button', { name: 'Prøv igen' }))
    expect(await screen.findByRole('button', { name: 'Vis DEVLOG.md i Kilder' })).toBeVisible()
    expect(screen.queryByText(/Kunne ikke hente kontekst/)).toBeNull()
  })

  it('mærker den viste kilde ved en ny tur uden at hente eller flytte fokus fra et lukket Context', async () => {
    const { rerender } = vis({ refreshKey: 0 })
    const toggle = screen.getByRole('button', { name: /^Context/ })
    await userEvent.click(toggle)
    await userEvent.click(await screen.findByRole('button', { name: /^Filer 2/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Vis DEVLOG.md i Kilder' }))
    await userEvent.click(toggle)
    rerender(panel({ refreshKey: 1 }))
    expect(screen.getByRole('group', { name: 'Kontekstfil · DEVLOG.md' })).toHaveTextContent('senest kendte måling')
    expect(toggle).toHaveFocus()
    expect(getKontekst).toHaveBeenCalledTimes(1)
  })

  it('ignorerer forsinkede svar og skjuler målingen straks ved konto- eller sessionskift', async () => {
    const { rerender } = vis()
    await userEvent.click(screen.getByRole('button', { name: /^Context/ }))
    await userEvent.click(await screen.findByRole('button', { name: /^Filer 2/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Vis DEVLOG.md i Kilder' }))
    const mock = vi.mocked(getKontekst)
    let finish!: (data: Awaited<ReturnType<typeof getKontekst>>) => void
    mock.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
    const config = { ...cfg, authToken: cfg.authToken + '-other' }
    rerender(panel({ config }))
    expect(screen.queryAllByText('DEVLOG.md')).toHaveLength(0)
    const response = { har_data: true, filer: ['ny.md'], udeladt: [], kilder: [], tegn: 45, dele: 3 }
    mock.mockResolvedValueOnce({ ...response, session_id: 's2' })
    rerender(panel({ config, sessionId: 's2' }))
    expect(await screen.findByText('ny.md')).toBeVisible()
    await act(async () => finish({ ...response, session_id: 's1', filer: ['forsinket.md'] }))
    expect(screen.queryByText('forsinket.md')).toBeNull()
    expect(screen.getByText('ny.md')).toBeVisible()
    mock.mockResolvedValueOnce({ ...response, session_id: 's1', filer: ['forkert.md'] })
    rerender(panel({ config, sessionId: 's2', refreshKey: 3 }))
    expect(await screen.findByRole('button', { name: 'Prøv igen' })).toBeVisible()
    expect(screen.queryByText('forkert.md')).toBeNull()
    expect(screen.queryByText('ny.md')).toBeNull()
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

/**
 * Kaldesteds-vagt (6/12-2026) — den fejlform der bed os to gange paa én aften.
 *
 * Foerste gang: `onOpenAgent` var erklæret og videregivet, men aldrig kaldt.
 * Anden gang (denne): jeg satte `tildel: undefined` i viewet og monterede
 * dialogen paa en tilstand intet satte — menupunktet kunne derfor aldrig vises,
 * og boksen kunne aldrig aabne. Begge dele SAA rigtige ud i kilden.
 *
 * Vagten gaar derfor hele vejen: menupunktet skal findes, klikket skal aabne
 * boksen, og boksen skal baere opgavens titel. En test der kun tjekker at
 * teksten «Tildel en agent» staar i filen, ville have vaeret groen begge gange.
 */
describe('EnvironmentPanel — tildeling til en agent', () => {
  it('menupunktet findes og klikket aabner boksen', async () => {
    // Rækken findes kun naar panelet faar sine handlinger — uden dem er der
    // ingen «Flere valg»-knap, og saa maaler testen ingenting.
    vis({
      sideHandlinger: {
        startLokalt: vi.fn(), baggrund: vi.fn(), loesHer: vi.fn(),
      },
    })
    // Tasks er udfoldet som standard; rækken har sin egen «Flere valg».
    const mere = await screen.findByRole('button', { name: /Flere valg for/i })
    await userEvent.click(mere)
    const tildel = await screen.findByRole('menuitem', { name: /Tildel en agent/i })
    await userEvent.click(tildel)
    expect(await screen.findByTestId('tildel-agent-dialog')).toBeInTheDocument()
  })
})

/**
 * Række-vagt (6/12-2026) — samme fejlform, tredje gang.
 *
 * Bjørn: «Jeg kan stadig ikk trykke på en side opgave i tasks sektionen? Intet
 * kommer frem?» — og rækken var ganske rigtigt død: `<li>` havde ingen
 * `onClick`, så et tryk på titlen gjorde præcis ingenting. Titlen SAA klikbar
 * ud, fordi den stod i en liste med en hover-effekt.
 *
 * Vagten kræver at trykket åbner boksen OG at boksen bærer opgavens titel.
 * En test der kun grep'er efter `onClick` i kilden ville have været grøn selv
 * om handleren pegede på en tilstand intet monterede.
 */
describe('EnvironmentPanel — en sideopgave kan åbnes', () => {
  it('klik på rækken åbner detaljen med opgavens titel', async () => {
    vis()
    const raekke = await screen.findByRole('button', { name: /Ret tre datafejl/i })
    await userEvent.click(raekke)
    const boks = await screen.findByTestId('side-opgave-detalje')
    expect(boks).toBeInTheDocument()
    expect(boks).toHaveTextContent('Ret tre datafejl i Mission Control')
  })
})

it.each([
  ['chat', 'before'], ['chat', 'after'], ['chat', 'slow jobs'],
  ['code', 'before'], ['code', 'after'], ['code', 'slow jobs'],
])('%s keeps an operator job terminal across HTTP and job_finished (%s)', async (presentation, when) => {
  const running = {
    id: 'bg-104', kilde: 'operator' as const, navn: 'Local build',
    kommando: 'build', status: 'running', can_stop: true,
  }
  const done = { ...running, status: 'exited', exit_code: 1 }
  const snapshot = { jobs: [running], bridge_ok: true }
  let releaseJobs!: () => void
  if (when === 'slow jobs') {
    vi.mocked(listJobs).mockReturnValueOnce(new Promise(resolve => {
      releaseJobs = () => resolve(snapshot)
    }))
  } else vi.mocked(listJobs).mockResolvedValueOnce(snapshot)
  vi.mocked(getKontraktOverblik).mockResolvedValueOnce({
    status: 'ok', agents: [], groups: [], contract_version: 'fixture',
    counts: { active: 0, queued: 0, waiting: 0, blocked: 0, attention: 0, open: 0 },
    capability: { enabled: true, reason: '', contract_version: 'fixture' },
  })
  let release!: () => void
  vi.mocked(listRoutines).mockReturnValueOnce(new Promise(resolve => {
    release = () => resolve([])
  }))
  const view = vis({ presentation, isOwner: true, onOpenBackground: vi.fn() })
  await waitFor(() => expect(listRoutines).toHaveBeenCalledOnce())
  expect(listJobs).toHaveBeenCalledWith(cfg, true, 's1')
  const handlers: JobsStreamHandlers = vi.mocked(startJobsStream).mock.calls[0]![1]
  expect(handlers.sessionId).toBe('s1')
  const button = () => screen.queryByRole('button', { name: 'Stop Local build' })
  const summary = () => view.container.querySelector('.miljoe-bg-summary')?.textContent
  act(() => handlers.onEvent({ type: 'snapshot', cursor: 0, ...snapshot }))
  if (when !== 'after') await act(async () => { release() })
  expect(button()).toBeVisible()
  act(() => handlers.onEvent({
    type: 'job_finished', job_key: running.id, source: running.kilde, cursor: 1, session_id: '',
    payload: { job: done, status: done.status, exit_code: done.exit_code },
  }))
  expect(button()).toBeNull()
  expect(screen.getByText('1 failed')).toBeVisible()
  const before = summary()
  if (when === 'after') await act(async () => { release() })
  if (when === 'slow jobs') await act(async () => { releaseJobs() })
  expect(summary()).toBe(before)
  expect(button()).toBeNull()
  expect(stopJob).not.toHaveBeenCalled()
})

it('afviser ældre jobsvar og hændelser fra en lukket samtale, mens heartbeat tillader fallback', async () => {
  const stale = { id: 'old', kilde: 'operator' as const, navn: 'Fra s1', kommando: 'build', status: 'running' }
  const fresh = { ...stale, id: 'fresh', navn: 'Fra s2' }
  let late!: () => void
  let next!: () => void
  vi.mocked(listJobs)
    .mockReturnValueOnce(new Promise(resolve => { late = () => resolve({ jobs: [stale], bridge_ok: true }) }))
    .mockReturnValueOnce(new Promise(resolve => { next = () => resolve({ jobs: [fresh], bridge_ok: true }) }))
  const view = vis()
  await waitFor(() => expect(listJobs).toHaveBeenCalledOnce())
  view.rerender(panel({ sessionId: 's2' }))
  await waitFor(() => expect(listJobs).toHaveBeenCalledTimes(2))
  const [first, second] = vi.mocked(startJobsStream).mock.calls
  if (!first || !second) throw new Error('Der mangler en jobstrøm for en af samtalerne')
  act(() => second[1].onEvent({ type: 'heartbeat', cursor: 9 }))
  await act(async () => { next() })
  expect(screen.getByText('Fra s2')).toBeVisible()
  await act(async () => {
    late()
    first[1].onEvent({ type: 'snapshot', cursor: 10, jobs: [stale], bridge_ok: true })
  })
  expect(screen.getByText('Fra s2')).toBeVisible()
  expect(screen.queryByText('Fra s1')).toBeNull()
})

const routine = (id: string, status: Routine['status'], session = 's1'): Routine => ({
  routine_id: id, name: id, instruction: '', version: 1, status,
  created_at: '', updated_at: '', owner_user_id: 'a', access_scope: 'user_private',
  capability_scope: 'chat', trigger_kind: 'event', trigger_config: { session_id: session },
  permission_policy: {}, delivery_policy: {}, inbox_policy: {}, retention_policy: {},
  failure_policy: {}, jarvis_restart_allowed: false,
})

it.each(['chat', 'code'])('%s viser både aktive og pauserede rutiner og afventer bekræftet status', async presentation => {
  const active = routine('Dagbog', 'active')
  const paused = routine('Dagbog', 'paused')
  vi.mocked(listRoutines).mockResolvedValueOnce([
    active, { ...routine('Vejr', 'paused', 's2'), home: { session_id: 's1' } },
    routine('Anden', 'paused', 's2'), routine('Gammel', 'archived'), routine('Slut', 'stopped'),
  ])
  let confirm!: () => void
  vi.mocked(routineAction).mockReturnValueOnce(new Promise(resolve => {
    confirm = () => resolve(paused)
  })).mockResolvedValueOnce(active)
  vis({ presentation })
  await userEvent.click(await screen.findByRole('button', { name: /^Rutiner 2/ }))
  expect(screen.getByRole('button', { name: 'Genoptag Vejr' })).toBeVisible()
  expect(screen.queryByText(/^(Anden|Gammel|Slut)$/)).toBeNull()
  const pause = screen.getByRole('button', { name: 'Pause Dagbog' })
  await userEvent.dblClick(pause)
  expect(pause).toBeDisabled()
  expect(routineAction).toHaveBeenCalledTimes(1)
  expect(routineAction).toHaveBeenCalledWith(cfg, 'Dagbog', 'pause')
  await act(async () => { confirm() })
  const resume = await screen.findByRole('button', { name: 'Genoptag Dagbog' })
  expect(screen.getAllByText('På pause')).toHaveLength(2)
  await userEvent.click(resume)
  expect(routineAction).toHaveBeenLastCalledWith(cfg, 'Dagbog', 'resume')
  expect(await screen.findByRole('button', { name: 'Pause Dagbog' })).toBeEnabled()
})

it('bevarer en bekræftet rutine ved fejl og kan genlæse uden at gentage handlingen', async () => {
  const item = routine('Dagbog', 'paused')
  vi.mocked(listRoutines).mockResolvedValueOnce([item]).mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce([{ ...item, status: 'active' }])
  vi.mocked(routineAction).mockRejectedValueOnce(new Error('network'))
  vis()
  await userEvent.click(await screen.findByRole('button', { name: /^Rutiner/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Genoptag Dagbog' }))
  expect(await screen.findByText(/Kunne ikke bekræfte/)).toBeVisible()
  expect(screen.getByRole('button', { name: 'Genoptag Dagbog' })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Opdatér rutiner' }))
  expect(await screen.findByRole('button', { name: 'Pause Dagbog' })).toBeEnabled()
  expect(routineAction).toHaveBeenCalledTimes(1)
})

it('viser aldrig en sen kvittering fra en anden samtale', async () => {
  vi.mocked(listRoutines).mockResolvedValueOnce([routine('Første', 'active')])
    .mockResolvedValueOnce([routine('Næste', 'active', 's2')])
  let done!: () => void
  vi.mocked(routineAction).mockReturnValueOnce(new Promise(resolve => {
    done = () => resolve(routine('Første', 'paused'))
  }))
  const view = vis()
  await userEvent.click(await screen.findByRole('button', { name: /^Rutiner/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Pause Første' }))
  view.rerender(panel({ sessionId: 's2' }))
  expect(await screen.findByText('Næste')).toBeVisible()
  await act(async () => { done() })
  expect(screen.queryByText('Første')).toBeNull()
  expect(screen.getByRole('button', { name: 'Pause Næste' })).toBeEnabled()
})

it('fjerner tidligere data hvis adgangen til rutiner bortfalder', async () => {
  vi.mocked(listRoutines).mockResolvedValueOnce([routine('Dagbog', 'active')])
    .mockRejectedValueOnce({ category: 'auth', statusCode: 403 })
  vi.mocked(routineAction).mockRejectedValueOnce({ category: 'auth', statusCode: 403 })
  vis()
  await userEvent.click(await screen.findByRole('button', { name: /^Rutiner/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Pause Dagbog' }))
  await waitFor(() => expect(screen.queryByText('Dagbog')).toBeNull())
  expect(screen.queryByRole('button', { name: /^Rutiner/ })).toBeNull()
})

it.each(['chat', 'code'])('%s åbner rutinen med dens id uden at ændre den', async presentation => {
  const onOpenRoutine = vi.fn()
  vi.mocked(listRoutines).mockResolvedValueOnce([
    { ...routine('r-a', 'paused'), name: 'Første' }, { ...routine('r-b', 'active'), name: 'Anden' },
  ])
  vis({ presentation, onOpenRoutine })
  await userEvent.click(await screen.findByRole('button', { name: /^Rutiner 2/ }))
  const open = screen.getByRole('button', { name: 'Åbn rutinen Anden' })
  open.focus()
  await userEvent.keyboard('{Enter}')
  expect(onOpenRoutine).toHaveBeenCalledTimes(1)
  expect(onOpenRoutine).toHaveBeenCalledWith('r-b')
  expect(routineAction).not.toHaveBeenCalled()
})
