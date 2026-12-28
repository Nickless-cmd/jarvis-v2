import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

const getSession = vi.fn()
const listOriginSessions = vi.fn().mockResolvedValue([])
vi.mock('../../lib/api', async (original) => ({
  ...(await original<typeof import('../../lib/api')>()),
  getSession: (...args: unknown[]) => getSession(...args),
}))

const listRoutineRuns = vi.fn().mockResolvedValue([{
  run_id: 'run-1', routine_id: 'routine-1', owner_user_id: 'member-1',
  access_scope: 'user_private', routine_version: 1, status: 'succeeded',
  lease_holder: null, lease_generation: 1, idempotency_key: 'manual:1',
  created_at: '2026-10-13T08:00:00Z',
}])
const listRoutineEvents = vi.fn().mockResolvedValue([
  { event_id: 'event-1', run_id: 'run-1', seq: 1, kind: 'model_fragment',
    payload: { text: 'Det private resultat' }, terminal: false,
    created_at: '2026-10-13T08:00:01Z' },
  { event_id: 'event-2', run_id: 'run-1', seq: 2, kind: 'tool_result',
    payload: { output: 'Værktøjets svar', name: 'safe_tool' }, terminal: false,
    created_at: '2026-10-13T08:00:02Z' },
])
// Resultatet ligger i routine_runs.result_enc og kommer KUN med GET /runs/{id}.
// Listen (list_runs i db-laget) dekrypterer ikke, så den bærer det aldrig.
const getRoutineRun = vi.fn().mockResolvedValue({
  run_id: 'run-1', routine_id: 'routine-1', status: 'succeeded',
  created_at: '2026-10-13T08:00:00Z',
  result: 'Tre middagsopskrifter til ugen: boller i karry, torsk i pakke, gnocchi.',
})

vi.mock('../../lib/routinesApi', async (original) => ({
  ...(await original<typeof import('../../lib/routinesApi')>()),
  listOriginSessions: (...args: unknown[]) => listOriginSessions(...args),
  listRoutineRuns: (...args: unknown[]) => listRoutineRuns(...args),
  listRoutineEvents: (...args: unknown[]) => listRoutineEvents(...args),
  getRoutineRun: (...args: unknown[]) => getRoutineRun(...args),
}))

import { RoutineRuns } from './RoutineRuns'

const CONFIG = { apiBaseUrl: 'http://desk.test', authToken: 'token' }

const aabn = async (instruction?: string) => {
  render(<RoutineRuns config={CONFIG} routineId="routine-1" instruction={instruction} />)
  fireEvent.click(await screen.findByRole('button', { name: /succeeded/i }))
}

/** Folden måles på `open`-attributten frem for på toBeVisible: attributten er
 *  den faktiske tilstand, mens synligheds-assertioner afhænger af hvordan
 *  jsdom-versionen behandler <details> — og den målte jeg ikke på forhånd. */
const detaljeFold = () => document.querySelector('details.routine-events')

describe('RoutineRuns', () => {
  it('viser rutinens SAMLEDE resultat — ikke kun de rå hændelser', async () => {
    // Målt 26/10-2026: fladen viste kun routine_run_events, så Michelles
    // madopskrift-rutine fremstod tom mens svaret lå i result_enc. En push
    // uden en flade at åbne er et svar der ikke kan læses.
    await aabn()

    await waitFor(() => expect(getRoutineRun).toHaveBeenCalledWith(
      expect.anything(), 'run-1',
    ))
    expect(await screen.findByText(/Tre middagsopskrifter til ugen/)).toBeVisible()
    expect(screen.getByRole('heading', { name: /svar/i })).toBeVisible()
  })

  it('renderer svaret som markdown — ikke som rå tekst', async () => {
    // Målt 27/10-2026: `detail.result` blev skrevet ind i en rå <div>, så
    // **fed**, lister og overskrifter stod som tegn. Et svar der skal læses
    // skal gennem samme renderer som chatten.
    getRoutineRun.mockResolvedValueOnce({
      run_id: 'run-1', routine_id: 'routine-1', status: 'succeeded',
      created_at: '2026-10-13T08:00:00Z',
      result: 'Ugens **bedste** ret er torsk i pakke.',
    })
    await aabn()

    const fed = await screen.findByText('bedste')
    expect(fed.tagName).toBe('STRONG')
    expect(screen.queryByText(/\*\*bedste\*\*/)).toBeNull()
  })

  it('viser rutinens opgave sammen med svaret', async () => {
    // En kørsel uden sin opgave er et svar uden spørgsmål: man kan ikke se
    // hvad rutinen blev bedt om at gøre.
    await aabn('Lav tre middagsopskrifter til ugen')

    expect(await screen.findByText('Lav tre middagsopskrifter til ugen')).toBeVisible()
    expect(screen.getByRole('heading', { name: /opgave/i })).toBeVisible()
  })

  it('holder hændelser og rå tool-payload bag en fold der er LUKKET som standard', async () => {
    // Målt 27/10-2026: `<details ... open>` betød at ALLE hændelser stod åbne
    // fra start, med rå tool-JSON dumpet ind i tidslinjen.
    await aabn()

    await waitFor(() => expect(detaljeFold()).not.toBeNull())
    const fold = detaljeFold()!
    expect(fold.hasAttribute('open')).toBe(false)

    // Payloaden findes stadig — den er bare ikke det man møder først.
    fireEvent.click(screen.getByText(/^Teknisk log/))
    expect(await screen.findByText('Værktøjets svar')).toBeVisible()
    expect(screen.getByText('Det private resultat')).toBeVisible()
  })

  it('siger det hoejt naar et gennemfoert run ikke gemte tekst', async () => {
    getRoutineRun.mockResolvedValueOnce({
      run_id: 'run-1', routine_id: 'routine-1', status: 'succeeded',
      created_at: '2026-10-13T08:00:00Z', result: null,
    })
    await aabn()

    expect(await screen.findByText(/gemte intet tekstresultat/i)).toBeVisible()
  })
})

describe('Opdatering af kørsler', () => {
  const running = { run_id: 'run-1', routine_id: 'routine-1', status: 'running', created_at: '2026-10-13T08:00:00Z' }
  const openRunning = async () => {
    listRoutineRuns.mockResolvedValueOnce([running])
    getRoutineRun.mockResolvedValueOnce(running)
    const view = render(<RoutineRuns config={CONFIG} routineId="routine-1" runId="run-1" />)
    await screen.findByText(/status: running/)
    return view
  }

  it('henter slutresultatet og loggen uden at flytte fokus eller lukke loggen', async () => {
    await openRunning()
    const summary = screen.getByText(/Teknisk log/)
    summary.focus()
    fireEvent.click(summary)
    listRoutineEvents.mockResolvedValueOnce([])
    fireEvent.focus(window)
    expect(await screen.findByText(/Tre middagsopskrifter/)).toBeVisible()
    expect(screen.getByText('succeeded')).toBeVisible()
    expect(summary).toHaveFocus()
    expect(detaljeFold()).toHaveAttribute('open')
    expect(summary).toHaveTextContent('0 hændelser')
  })

  it('springer skjulte faner over og stopper opslag ved lukning', async () => {
    const visibility = vi.spyOn(document, 'visibilityState', 'get')
    vi.useFakeTimers()
    try {
      listRoutineRuns.mockResolvedValueOnce([running])
      getRoutineRun.mockResolvedValueOnce(running)
      const view = render(<RoutineRuns config={CONFIG} routineId="routine-1" runId="run-1" />)
      await act(async () => { await vi.advanceTimersByTimeAsync(0) })
      const before = listRoutineRuns.mock.calls.length
      visibility.mockReturnValue('hidden')
      await act(async () => { await vi.advanceTimersByTimeAsync(30_000) })
      expect(listRoutineRuns).toHaveBeenCalledTimes(before)
      visibility.mockReturnValue('visible')
      await act(async () => { await vi.advanceTimersByTimeAsync(30_000) })
      expect(listRoutineRuns).toHaveBeenCalledTimes(before + 1)
      view.unmount()
      fireEvent.focus(window)
      await vi.advanceTimersByTimeAsync(30_000)
      expect(listRoutineRuns).toHaveBeenCalledTimes(before + 1)
    } finally {
      visibility.mockRestore()
      vi.useRealTimers()
    }
  })

  it('samler samtidige opslag, beholder valget ved læsefejl og fjerner tilbagekaldt kørsel', async () => {
    await openRunning()
    const before = listRoutineRuns.mock.calls.length
    listRoutineRuns.mockRejectedValueOnce(new Error('Afbrudt'))
    fireEvent.focus(window)
    fireEvent(document, new Event('visibilitychange'))
    expect(await screen.findByRole('alert')).toHaveTextContent('Afbrudt')
    expect(listRoutineRuns).toHaveBeenCalledTimes(before + 1)
    expect(screen.getByText(/status: running/)).toBeVisible()
    listRoutineRuns.mockResolvedValueOnce([{ ...running, routine_id: 'foreign' }])
    fireEvent.focus(window)
    expect(await screen.findByRole('status')).toHaveTextContent('ikke længere tilgængelig')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByText(/status: running/)).toBeNull()
  })
})

it('ignorerer et sent sessionsopslag efter at brugeren forlader fanen', async () => {
  listOriginSessions.mockResolvedValueOnce([{ session_id: 's1', title: 'Min oprindelse', updated_at: '2026-10-13' }])
  listRoutineRuns.mockResolvedValueOnce([])
  let finish!: (value: unknown) => void
  getSession.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  const open = vi.fn()
  const view = render(<RoutineRuns config={CONFIG} routineId="routine-1" onOpenSession={open} />)
  fireEvent.click(await screen.findByText('Min oprindelse'))
  expect(getSession).toHaveBeenCalledWith(CONFIG, 's1')
  view.unmount()
  await act(async () => { finish({ session: { id: 's1', kind: 'chat' } }) })
  expect(open).not.toHaveBeenCalled()
})
