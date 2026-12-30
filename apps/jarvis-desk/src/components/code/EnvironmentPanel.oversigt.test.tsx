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
    // sektionen ER aabnet. Foer viste Tasks, Outputs og Subagenter kun en pil
    // naar de var lukkede — de KUNNE foldes, men de saa ikke ud som om de
    // kunne. Background tasks havde slet ingen sektionstoggle.
    // Forankret i starten: /Tasks/i ville ogsaa ramme «Background tasks», og
    // findByRole fejler paa flertydighed — ikke paa en manglende knap.
    for (const navn of [/^Context/, /^Subagenter/, /^Tasks/, /^Outputs/, /^Background tasks/]) {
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

  it('viser læsbare filnavne i Changes og Outputs uden at lange interne stier dominerer', async () => {
    vis()
    // Filen vises i baade Changes (med +/−) og Outputs (Bjoern 30/12-2026).
    expect((await screen.findAllByText('CHAT_MODE_AUDIT.md')).length).toBeGreaterThan(0)
    // Kun basename vises; fuld sti ligger i title-attributten.
    const btn = screen.getAllByRole('button', { name: /ChatView\.tsx/ })[0]
    expect(btn).toHaveAttribute('title', 'apps/jarvis-desk/src/views/ChatView.tsx')
  })

  it('har en Changes-sektion med ændrede filer og +/− tal', async () => {
    vis()
    const changes = await screen.findByRole('button', { name: /^Changes/ })
    expect(changes).toHaveAttribute('aria-expanded')
    // Changes staar EFTER Tasks og FOER Kilder i DOM'en.
    const tasks = screen.getByRole('button', { name: /^Tasks/ })
    const kilder = screen.getByRole('button', { name: /^Kilder/ })
    expect(tasks.compareDocumentPosition(changes) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(changes.compareDocumentPosition(kilder) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(await screen.findAllByText(/^\+\d+ −\d+$/)).not.toHaveLength(0)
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
