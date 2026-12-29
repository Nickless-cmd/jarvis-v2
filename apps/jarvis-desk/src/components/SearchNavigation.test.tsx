import { afterEach, describe, expect, it, vi } from 'vitest'
import { useRef, useState } from 'react'
import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react'
import { SessionSearch } from './SessionSearch'
import type { Surface } from './shell/Sidebar'
import { useDeskHistory } from '../hooks/useDeskHistory'
import { useMessageDestination } from '../hooks/useMessageDestination'
import { useVindueretHistorik } from '../lib/vindueretHistorik'

const api = vi.hoisted(() => ({ finish: vi.fn(), contract: vi.fn(), sessions: vi.fn(), tasks: vi.fn().mockResolvedValue([]), files: vi.fn() }))
vi.mock('../lib/agentContractApi', async importOriginal => ({
  ...await importOriginal<typeof import('../lib/agentContractApi')>(), getKontraktAgent: api.contract,
}))
vi.mock('../lib/sessionSearchApi', () => ({ searchSessions: api.sessions }))
vi.mock('../lib/sideTasksApi', () => ({ getAlleSideTasks: api.tasks, setSideTaskStatus: api.finish }))
vi.mock('../lib/artefakter', () => ({ hentArtefakter: api.files, laesKodeMappe: () => ({ root: 'repo' }) }))
const cfg = { apiBaseUrl: 'http://example.test', authToken: null }
const messages = Array.from({ length: 60 }, (_, i) => ({ id: 'm' + i }))
const intent = vi.fn()

function Fixture({ owner = 'a' }: { owner?: string }) {
  const [surface, navigate] = useState<Surface>('chat')
  const [session, select] = useState('first')
  const [open, show] = useState(false)
  const history = useDeskHistory(cfg, owner, surface, session, select, navigate)
  const ref = useRef<HTMLDivElement>(null)
  const windowed = useVindueretHistorik(messages, session, ref, { basis: 4 })
  useMessageDestination(history.entry, session, false, ref, windowed.sikrId, intent, windowed.synlige)
  return <>
    <output>{surface}/{session}/{history.entry?.artifact?.path}</output>
    <div ref={ref}>{windowed.synlige.map(m => <div data-rail-id={m.id} key={m.id}>{m.id}</div>)}</div>
    <button disabled={!history.back} onClick={history.back}>Tilbage</button>
    <button disabled={!history.forward} onClick={history.forward}>Frem</button>
    <button onClick={() => show(true)}>Søg</button>
    <SessionSearch open={open} config={cfg} onSelect={select} onHit={history.openHit}
      onClose={() => show(false)} indexes={{
        artifact: target => { history.openArtifact(target); show(false) },
        session: select, gallery: () => navigate('gallery'), sessionIds: new Set(['first']),
      }} />
  </>
}
afterEach(() => {
  vi.clearAllMocks()
  vi.unstubAllGlobals()
})

describe('Søg og navigation', () => {
  it('viser seneste aktive samtaler før genveje uden opslag og åbner den rigtige historik', () => {
    const onHit = vi.fn()
    const onClose = vi.fn()
    const row = { title: 'Måling', updated_at: '2026-12-29T10:00:00Z' }
    const recent = [
      { ...row, id: 'old', title: 'Fastgjort', pinned: 1, updated_at: '2026-12-28T10:00:00Z' },
      { ...row, id: 'archive', archived: 1 }, { ...row, id: 'proactivity-bridge' },
      { ...row, id: 'other' }, { ...row, id: 'new', workspace_kind: 'workstation' },
    ]
    render(<SessionSearch open config={cfg} onSelect={vi.fn()} onHit={onHit} onClose={onClose}
      onNavigate={vi.fn()} indexes={{ recent, sessionIds: new Set(['old', 'archive', 'proactivity-bridge', 'new']),
        session: vi.fn(), gallery: vi.fn(), artifact: vi.fn() }} />)
    const field = screen.getByRole('textbox')
    expect(screen.getAllByText('Måling')).toHaveLength(1)
    fireEvent.keyDown(field, { key: 'ArrowDown' })
    expect(document.activeElement?.textContent).toContain('Måling')
    fireEvent.change(field, { target: { value: 'historik' } })
    expect(screen.queryByText('Seneste samtaler')).toBeNull()
    fireEvent.change(field, { target: { value: ' ' } })
    fireEvent.keyDown(field, { key: 'Enter' })
    expect(onHit).toHaveBeenCalledWith(expect.objectContaining({ session_id: 'new', kind: 'code' }))
    expect(onClose).toHaveBeenCalledOnce()
    expect(api.tasks).not.toHaveBeenCalled()
    expect(api.sessions).not.toHaveBeenCalled()
  })

  it('genskaber filen i Code uden at gøre en Chat-samtale til en Code-samtale', () => {
    const file = { root: 'repo', kind: 'container' as const, path: '/repo/b/a.ts', rel: 'b/a.ts', origin: 'first' }
    const { result } = renderHook(() => {
      const [surface, navigate] = useState<Surface>('chat')
      const [id, select] = useState<string | null>('first')
      return useDeskHistory(cfg, 'owner', surface, id, select, navigate, () => select(null))
    })
    act(() => result.current.openCodeFile(file, null))
    expect(result.current.entry).toEqual({ surface: 'code', session: null, file })
    act(() => result.current.back?.())
    expect(result.current.entry).toEqual({ surface: 'chat', session: 'first' })
    act(() => result.current.forward?.())
    expect(result.current.entry?.file).toBe(file)
  })
  it('monterer et ældre hit i Code, går tilbage og frem og rydder stakken ved ejerskift', async () => {
    vi.stubGlobal('CSS', { escape: (s: string) => s })
    const scroll = vi.fn()
    const previous = HTMLElement.prototype.scrollIntoView
    HTMLElement.prototype.scrollIntoView = scroll
    try {
      api.sessions.mockResolvedValue([{ session_id: 'other', kind: 'code', message_id: 'm2', title: 'Resultat' }])
      const view = render(<Fixture />)
      expect(screen.queryByText('m2')).toBeNull()
      fireEvent.click(screen.getByText('Søg'))
      fireEvent.change(screen.getByRole('textbox'), { target: { value: 'opsætning' } })
      fireEvent.click(await screen.findByText('Resultat'))
      await waitFor(() => expect(screen.getByText('m2')).toHaveFocus())
      expect(screen.getByText('code/other/')).toBeVisible()
      expect(intent).toHaveBeenCalledWith('soegeresultat')
      fireEvent.click(screen.getByText('Tilbage'))
      expect(screen.getByText('chat/first/')).toBeVisible()
      fireEvent.click(screen.getByText('Frem'))
      await waitFor(() => expect(scroll).toHaveBeenCalledTimes(2))
      view.rerender(<Fixture owner="b" />)
      expect(screen.getByText('Tilbage')).toBeDisabled()
      expect(screen.getByText('Frem')).toBeDisabled()
    } finally { HTMLElement.prototype.scrollIntoView = previous }
  })

  it('søger kun i det valgte indeks og åbner opgaven uden at ændre dens status', async () => {
    api.tasks.mockResolvedValue([{ side_task_id: 'side-x', title: 'Arkiv', prompt: 'understøt særtegn', session_id: 'hidden' }])
    render(<Fixture />)
    fireEvent.click(screen.getByText('Søg'))
    expect(api.tasks).not.toHaveBeenCalled()
    fireEvent.click(screen.getByText('Opgaver'))
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'særtegn' } })
    fireEvent.click(await screen.findByText('Arkiv'))
    expect(screen.getByText('understøt særtegn')).toBeVisible()
    expect(screen.queryByText('Åbn samtalen')).toBeNull()
    fireEvent.click(screen.getByText('Tilbage til opgaver'))
    expect(screen.getByRole('textbox')).toHaveValue('særtegn')
    expect(api.tasks).toHaveBeenCalledTimes(1)
    expect(api.files).not.toHaveBeenCalled()
    expect(api.sessions).not.toHaveBeenCalled()
  })

  it('skelner samme filnavn i to mapper, og et nyt valg sletter fremhistorik', async () => {
    api.files.mockResolvedValue({ ok: true, artifacts: ['a','b'].map(dir => ({
      rel: dir + '/test.ts', path: '/repo/' + dir + '/test.ts',
    })) })
    render(<Fixture />)
    for (const dir of ['b', 'a']) {
      fireEvent.click(screen.getByText('Søg'))
      fireEvent.click(screen.getByText('Bibliotek'))
      fireEvent.click(await screen.findByText(dir + '/test.ts'))
      expect(screen.getByText('artifacts/first//repo/' + dir + '/test.ts')).toBeVisible()
      expect(screen.getByText('Frem')).toBeDisabled()
      fireEvent.click(screen.getByText('Tilbage'))
    }
  })

  it('kan ikke åbne et forældet svar under en ny søgning', async () => {
    api.sessions.mockResolvedValueOnce([{ session_id: 'old', title: 'Gammelt' }])
      .mockRejectedValueOnce(new Error('offline'))
    render(<Fixture />)
    fireEvent.click(screen.getByText('Søg'))
    const input = screen.getByRole('textbox')
    fireEvent.change(input, { target: { value: 'old' } })
    await screen.findByText('Gammelt')
    fireEvent.change(input, { target: { value: 'new' } })
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(screen.queryByText('Gammelt')).toBeNull()
    expect(await screen.findByRole('alert')).toHaveTextContent('Søgningen mislykkedes')
    expect(screen.getByText('chat/first/')).toBeVisible()
  })
})

describe('Tastatur i søgning', () => {
  it('går til næste opgave, viser den og vender tilbage til præcis samme række med Escape', async () => {
    api.tasks.mockResolvedValue(['Æbler', 'Pærer'].map((title, i) => ({
      side_task_id: 'task-' + i, title, prompt: 'Frugt på lager', session_id: 'first',
    })))
    render(<Fixture />)
    fireEvent.click(screen.getByText('Søg'))
    fireEvent.click(screen.getByText('Opgaver'))
    const input = screen.getByRole('textbox')
    fireEvent.change(input, { target: { value: 'frugt' } })
    const a = await screen.findByRole('button', { name: /Æbler/ })
    const b = screen.getByRole('button', { name: /Pærer/ })
    fireEvent.keyDown(input, { key: 'ArrowDown', isComposing: true })
    expect(input).toHaveFocus()
    fireEvent.keyDown(input, { key: 'ArrowDown' })
    expect(a).toHaveFocus()
    fireEvent.keyDown(a, { key: 'ArrowDown' })
    expect(b).toHaveFocus()
    fireEvent.click(b)
    expect(screen.getByRole('heading', { name: 'Pærer' })).toBeVisible()
    const back = screen.getByText('Tilbage til opgaver')
    expect(back).toHaveFocus()
    expect(fireEvent.keyDown(back, { key: 'Escape' })).toBe(false)
    expect(b).toHaveFocus()
    fireEvent.keyDown(b, { key: 'ArrowUp' })
    fireEvent.keyDown(a, { key: 'ArrowUp' })
    expect(input).toHaveFocus()
    expect(input).toHaveValue('frugt')
    expect(api.tasks).toHaveBeenCalledTimes(1)
  })

  it('lader et nyt filter beholde fokus og går fra søgefeltet til sidste synlige fil', async () => {
    api.files.mockResolvedValue({ ok: true, artifacts: ['a','b','c'].map(dir => ({
      rel: dir + '/test.ts', path: '/repo/' + dir + '/test.ts',
    })) })
    render(<Fixture />)
    fireEvent.click(screen.getByText('Søg'))
    fireEvent.click(screen.getByText('Bibliotek'))
    const input = screen.getByRole('textbox')
    const last = await screen.findByRole('button', { name: 'c/test.ts' })
    fireEvent.keyDown(input, { key: 'ArrowUp' })
    expect(last).toHaveFocus()
    fireEvent.keyDown(last, { key: 'Home' })
    expect(screen.getByRole('button', { name: 'a/test.ts' })).toHaveFocus()
    fireEvent.keyDown(document.activeElement!, { key: 'End' })
    expect(last).toHaveFocus()
    input.focus()
    fireEvent.change(input, { target: { value: 'b/test' } })
    fireEvent.keyDown(input, { key: 'ArrowDown' })
    expect(screen.getByRole('button', { name: 'b/test.ts' })).toHaveFocus()
    expect(api.files).toHaveBeenCalledTimes(1)
  })
})

describe('Opgaver i den fælles søgning', () => {
  const jump = vi.fn()
  const showTasks = (sessions: string[]) => render(<SessionSearch config={cfg} open initial="tasks"
    onSelect={vi.fn()} onClose={vi.fn()}
    indexes={{ sessionIds: new Set(sessions), session: jump, artifact: vi.fn(), gallery: vi.fn() }} />)
  const task = { side_task_id: 's-1', title: 'Havnen', prompt: 'Hent kort', tldr: 'Billeder',
    session_id: 'chat', arbejds_session: 'code', status: 'running' }

  const assigned = { ...task, agent_id: 'agent-1', assignment_id: 'asg-1', arbejds_run_id: 'run-1' }
  const contract = {
    agent: { agent_id: 'agent-1', role: 'Kortlæser', assignment_id: 'asg-new', bucket: 'failed' },
    assignments: [{ assignment_id: 'asg-1', status: 'completed' }],
    runs: [
      { assignment_id: 'asg-new', run_id: 'run-2', model: 'Anden model' },
      { assignment_id: 'asg-1', run_id: 'run-1', model: 'Flash', status: 'completed', attempt_no: 2 },
    ],
  }

  it('henter først på klik og adskiller agentens forsøg fra opgavens status', async () => {
    api.tasks.mockResolvedValue([assigned])
    api.contract.mockResolvedValue(contract)
    showTasks(['chat'])
    fireEvent.click(await screen.findByText('Havnen'))
    expect(api.contract).not.toHaveBeenCalled()
    fireEvent.click(screen.getByText('Vis agent og kørsel'))
    expect(await screen.findByText('Kortlæser')).toBeVisible()
    expect(screen.getByText('Forsøg 2 · Flash · Færdig')).toBeVisible()
    expect(screen.getByRole('region', { name: 'Opgavestatus' })).toHaveTextContent('Kører')
    expect(screen.queryByText(/Anden model|Fejlet/)).toBeNull()
    expect(api.contract).toHaveBeenCalledWith(cfg, 'agent-1')
    expect(api.contract).toHaveBeenCalledOnce()
  })

  it('viser ingen fremmed agent eller kørsel ved skift af tildeling', async () => {
    api.tasks.mockResolvedValue([assigned])
    api.contract.mockResolvedValueOnce({ ...contract, agent: { ...contract.agent, agent_id: 'other' } })
      .mockResolvedValueOnce({ ...contract, assignments: [] })
      .mockResolvedValueOnce({ ...contract, runs: [{ ...contract.runs[1], assignment_id: 'other' }] })
    showTasks(['chat'])
    fireEvent.click(await screen.findByText('Havnen'))
    for (let i = 0; i < 2; i++) {
      fireEvent.click(screen.getByText('Vis agent og kørsel'))
      expect(await screen.findByText('Tildelingen er ikke tilgængelig.')).toBeVisible()
      expect(screen.queryByText('Kortlæser')).toBeNull()
      fireEvent.click(screen.getByText('Skjul agent og kørsel'))
    }
    fireEvent.click(screen.getByText('Vis agent og kørsel'))
    expect(await screen.findByText('Kortlæser')).toBeVisible()
    expect(screen.queryByText(/Flash/)).toBeNull()
  })

  it('kan prøve igen efter et afvist opslag og skjuler tekniske fejl', async () => {
    api.tasks.mockResolvedValue([assigned])
    api.contract.mockRejectedValueOnce(Error('Privat fejl')).mockResolvedValueOnce(contract)
    showTasks(['chat'])
    fireEvent.click(await screen.findByText('Havnen'))
    fireEvent.click(screen.getByText('Vis agent og kørsel'))
    fireEvent.click(await screen.findByText('Prøv igen'))
    expect(await screen.findByText('Kortlæser')).toBeVisible()
    expect(screen.queryByText(/Privat fejl/)).toBeNull()
  })

  it('kræver bevis, bevarer det ved fejl og henter opgaven igen efter bekræftelse', async () => {
    const bevis = 'Testet og udgivet i revision abc123'
    api.tasks.mockResolvedValueOnce([task]).mockResolvedValueOnce([{ ...task, status: 'completed', bevis }])
    api.finish.mockRejectedValueOnce(Error('Kunne ikke gemme')).mockResolvedValueOnce(undefined)
    showTasks(['chat'])
    fireEvent.click(await screen.findByText('Havnen'))
    fireEvent.click(screen.getByText('Markér færdig'))
    const field = screen.getByLabelText('Bevis')
    const confirm = screen.getByRole('button', { name: 'Bekræft lukning' })
    fireEvent.change(field, { target: { value: '       ok       ' } })
    expect(confirm).toBeDisabled()
    expect(api.finish).not.toHaveBeenCalled()
    fireEvent.change(field, { target: { value: ' ' + bevis + ' ' } })
    fireEvent.click(confirm)
    expect(await screen.findByRole('alert')).toHaveTextContent('Kunne ikke gemme')
    expect(field).toHaveValue(' ' + bevis + ' ')
    expect(api.tasks).toHaveBeenCalledOnce()
    fireEvent.click(confirm)
    expect(confirm).toBeDisabled()
    expect(api.finish).toHaveBeenLastCalledWith(cfg, task.side_task_id, 'completed', { bevis })
    await waitFor(() => expect(api.tasks).toHaveBeenCalledTimes(2))
    expect(await screen.findByText(/Testet og udgivet/)).toBeVisible()
    expect(screen.queryByText('Markér færdig')).toBeNull()
  })

  it('bevarer en bekræftet afslutning i detaljen, når en ældre opgave falder ud af listen', async () => {
    api.tasks.mockResolvedValueOnce([task]).mockResolvedValueOnce([])
    api.finish.mockResolvedValueOnce(undefined)
    showTasks(['chat'])
    fireEvent.click(await screen.findByText('Havnen'))
    fireEvent.click(screen.getByText('Markér færdig'))
    fireEvent.change(screen.getByLabelText('Bevis'), { target: { value: 'Rettet i revision 123' } })
    fireEvent.click(screen.getByRole('button', { name: 'Bekræft lukning' }))
    await waitFor(() => expect(api.tasks).toHaveBeenCalledTimes(2))
    expect(screen.getByRole('region', { name: 'Opgavestatus' })).toHaveTextContent('Rettet i revision 123')
    fireEvent.click(screen.getByText('Tilbage til opgaver'))
    expect(screen.getByRole('status')).toHaveTextContent('0 af 0')
    expect(screen.queryByText('Havnen')).toBeNull()
    expect(screen.getByRole('combobox')).toHaveFocus()
  })

  it('lader en pauseret opgave stå åben ved annullering', async () => {
    api.tasks.mockResolvedValue([{ ...task, status: 'paused' }])
    showTasks(['chat'])
    fireEvent.click(await screen.findByText('Havnen'))
    fireEvent.click(screen.getByText('Markér færdig'))
    fireEvent.click(screen.getByRole('button', { name: 'Annullér' }))
    expect(screen.queryByLabelText('Bevis')).toBeNull()
    expect(screen.getByRole('region', { name: 'Opgavestatus' })).toHaveTextContent('På pause')
    expect(api.finish).not.toHaveBeenCalled()
  })

  it('samler alle uafsluttede statusser, også opgaver efter de første 50', async () => {
    const states = ['pending', 'paused', 'running', 'queued', 'activated', 'failed', 'blocked']
    api.tasks.mockResolvedValue([
      ...Array.from({ length: 50 }, (_, i) => ({ ...task, side_task_id: String(i),
        status: i % 2 ? 'completed' : 'dismissed', title: 'Historik' })),
      ...states.map(status => ({ ...task, side_task_id: status, title: 'Sag ' + status, status })),
    ])
    showTasks(['chat'])
    const filter = await screen.findByRole('combobox', { name: 'Opgavestatus' })
    expect(screen.getByRole('option', { name: 'Uafsluttede' })).toBeVisible()
    fireEvent.change(filter, { target: { value: 'open' } })
    expect(screen.getByRole('status')).toHaveTextContent('7 af 57')
    expect(screen.queryByText('Historik')).toBeNull()
    for (const status of states) expect(screen.getByText('Sag ' + status)).toBeVisible()
    fireEvent.change(filter, { target: { value: 'pending' } })
    expect(screen.getByRole('status')).toHaveTextContent('1 af 57')
    expect(api.tasks).toHaveBeenCalledOnce()
  })

  it('søger i begge samtaletitler inden for det aktuelle udsnit uden nye opslag', async () => {
    api.tasks.mockResolvedValue([task])
    const recent = [{ id: 'chat', title: 'Cykelturen', updated_at: '' },
      { id: 'code', title: 'Kystmåling', updated_at: '', kind: 'code' }]
    const view = (ids: string[]) => <SessionSearch config={cfg} open initial="tasks"
      onSelect={vi.fn()} onClose={vi.fn()} indexes={{ recent, sessionIds: new Set(ids),
        session: jump, artifact: vi.fn(), gallery: vi.fn() }} />
    const { rerender } = render(view(['chat', 'code']))
    const field = screen.getByRole('textbox')
    fireEvent.change(field, { target: { value: 'CYKEL' } })
    expect(await screen.findByText('Tilknyttet samtale · Cykelturen')).toBeVisible()
    fireEvent.change(field, { target: { value: 'måling' } })
    expect(screen.getByText('Arbejdssamtale · Kystmåling')).toBeVisible()
    rerender(view(['chat']))
    expect(screen.queryByText(/Kystmåling|Havnen/)).toBeNull()
    expect(screen.getByRole('status')).toHaveTextContent('0 af 1')
    expect(api.tasks).toHaveBeenCalledOnce()
    expect(api.sessions).not.toHaveBeenCalled()
  })

  it('bevarer samtaletræf fra fælles søgning til filtreret opgaveliste', async () => {
    api.sessions.mockResolvedValue([])
    api.tasks.mockResolvedValue(Array.from({ length: 8 }, (_, i) => ({ ...task, side_task_id: String(i),
      status: i === 7 ? 'paused' : 'completed', title: 'Sag ' + i })))
    render(<SessionSearch config={cfg} open onSelect={vi.fn()} onClose={vi.fn()}
      indexes={{ recent: [{ id: 'chat', title: 'Havprojekt', updated_at: '' }],
        sessionIds: new Set(['chat']), session: jump, artifact: vi.fn(), gallery: vi.fn() }} />)
    const field = screen.getByRole('textbox')
    fireEvent.change(field, { target: { value: 'projekt' } })
    fireEvent.click(await screen.findByText('Vis alle 8 opgaver'))
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'open' } })
    expect(field).toHaveValue('projekt')
    expect(screen.getByRole('status')).toHaveTextContent('1 af 8')
    fireEvent.click(screen.getByText('Sag 7'))
    fireEvent.click(screen.getByText('Tilbage til opgaver'))
    expect(screen.getByRole('combobox')).toHaveValue('open')
    expect(api.tasks).toHaveBeenCalledOnce()
  })

  it('navngiver begge tilknyttede samtaler fra det aktuelle udsnit og fjerner forældede titler', async () => {
    api.tasks.mockResolvedValue([task])
    const recent = [
      { id: 'chat', title: 'Vejret på cykelturen', updated_at: '' },
      { id: 'code', title: 'Pilotens sidste måling', updated_at: '', kind: 'code' },
    ]
    const view = (ids: string[]) => <SessionSearch config={cfg} open initial="tasks"
      onSelect={vi.fn()} onClose={vi.fn()}
      indexes={{ recent, sessionIds: new Set(ids), session: jump, artifact: vi.fn(), gallery: vi.fn() }} />
    const { rerender } = render(view(['chat', 'code']))
    fireEvent.click(await screen.findByRole('button', { name: /Havnen/ }))
    expect(screen.getByText('Vejret på cykelturen')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: /Pilotens sidste måling/ }))
    expect(jump).toHaveBeenLastCalledWith('code')
    rerender(view(['chat']))
    expect(screen.queryByText('Pilotens sidste måling')).toBeNull()
    expect(screen.getByText('Vejret på cykelturen')).toBeVisible()
    expect(api.tasks).toHaveBeenCalledOnce()
    expect(api.sessions).not.toHaveBeenCalled()
  })

  it('kombinerer status og fritekst, bevarer valget og skelner de to samtaler', async () => {
    api.tasks.mockResolvedValue([task, { ...task, side_task_id: 's-2', title: 'Broen', status: 'completed' },
      { ...task, side_task_id: 's-3', title: 'Parken', prompt: 'Frø' }])
    showTasks(['chat', 'code'])
    const filter = await screen.findByRole('combobox', { name: 'Opgavestatus' })
    fireEvent.change(filter, { target: { value: 'running' } })
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'kort' } })
    expect(screen.getByRole('status')).toHaveTextContent('1 af 3')
    expect(screen.queryByText('Broen')).toBeNull()
    expect(screen.queryByText('Parken')).toBeNull()
    const hit = screen.getByRole('button', { name: /Havnen/ })
    fireEvent.click(hit)
    fireEvent.click(screen.getByRole('button', { name: 'Åbn arbejdssamtalen' }))
    expect(jump).toHaveBeenLastCalledWith('code')
    fireEvent.click(screen.getByRole('button', { name: 'Åbn samtalen' }))
    expect(jump).toHaveBeenLastCalledWith('chat')
    fireEvent.click(screen.getByText('Tilbage til opgaver'))
    expect(filter).toHaveValue('running')
    expect(hit).toHaveFocus()
    expect(screen.getByRole('textbox')).toHaveValue('kort')
    expect(api.tasks).toHaveBeenCalledTimes(1)
  })

  it.each([['hidden'], ['chat']])('viser ikke ukendt eller gentaget arbejdssamtale %s', async id => {
    api.tasks.mockResolvedValue([{ ...task, arbejds_session: id }])
    showTasks(['chat'])
    fireEvent.click(await screen.findByText('Havnen'))
    expect(screen.getByRole('button', { name: 'Åbn samtalen' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Åbn arbejdssamtalen' })).toBeNull()
  })
})

describe('Samtaler og opgaver i samme resultatliste', () => {
  function search(text: string) {
    render(<Fixture />)
    fireEvent.click(screen.getByText('Søg'))
    const field = screen.getByRole('textbox')
    fireEvent.change(field, { target: { value: text } })
    return field
  }
  const task = { side_task_id: 'a', title: 'Havnekort', session_id: 'first', status: 'pending' }

  it('samler træf og vender fra en opgave tilbage til samme række med ét opslag', async () => {
    api.sessions.mockResolvedValue([{ session_id: 'first', title: 'Havnen i dag' }])
    api.tasks.mockResolvedValue([task, { ...task, side_task_id: 'b', title: 'Skoven' }])
    const field = search('havn')
    expect(api.tasks).not.toHaveBeenCalled()
    const hit = await screen.findByRole('button', { name: /Havnekort/ })
    expect(screen.getByText('Havnen i dag')).toBeVisible()
    expect(screen.queryByText('Skoven')).toBeNull()
    fireEvent.click(hit)
    expect(screen.getByRole('heading', { name: 'Havnekort' })).toBeVisible()
    fireEvent.keyDown(screen.getByText('Tilbage til søgeresultater'), { key: 'Escape' })
    expect(hit).toHaveFocus()
    fireEvent.change(field, { target: { value: 'skov' } })
    expect(screen.queryByText('Havnekort')).toBeNull()
    expect(screen.getByText('Skoven')).toBeVisible()
    fireEvent.change(field, { target: { value: '' } })
    expect(screen.queryByText('Skoven')).toBeNull()
    expect(api.tasks).toHaveBeenCalledTimes(1)
  })

  it('viser kun et udsnit og genbruger den hentede liste i Opgaver', async () => {
    api.sessions.mockResolvedValue([])
    api.tasks.mockResolvedValue(Array.from({ length: 10 }, (_, i) =>
      ({ ...task, side_task_id: String(i), title: 'Havnekort ' + i })))
    const input = search('havn')
    fireEvent.click(await screen.findByText('Vis alle 10 opgaver'))
    expect(screen.getByText('Havnekort 9')).toBeVisible()
    expect(screen.getByRole('combobox')).toBeVisible()
    expect(input).toHaveValue('havn')
    expect(api.tasks).toHaveBeenCalledTimes(1)
    expect(api.files).not.toHaveBeenCalled()
  })

  it('bevarer samtaler ved fejl i opgavelisten', async () => {
    api.sessions.mockResolvedValue([{ session_id: 'first', title: 'Havnen i dag' }])
    api.tasks.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce([task])
    search('havn')
    expect(await screen.findByText('Havnen i dag')).toBeVisible()
    expect(await screen.findByRole('alert')).toHaveTextContent('Opgaver kunne ikke hentes')
    fireEvent.click(screen.getByText('Prøv igen'))
    expect(await screen.findByText('Havnekort')).toBeVisible()
    expect(api.sessions).toHaveBeenCalledTimes(1)
  })

  it('åbner kun opgaven med Enter når samtalesøgningen er færdig uden træf', async () => {
    api.sessions.mockResolvedValue([])
    api.tasks.mockResolvedValue([task])
    const input = search('havn')
    await screen.findByText('Havnekort')
    expect(screen.queryByText('Ingen match.')).toBeNull()
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(screen.getByRole('heading', { name: 'Havnekort' })).toBeVisible()
  })
})

describe('Status og kildebevis i opgavesøgning', () => {
  it.each([
    ['completed', 'Færdig', 'Bevis', 'Godkendt i revision abc123'],
    ['dismissed', 'Afvist', 'Afvist fordi', 'Dublet af planen'],
    ['running', 'Kører', 'Aktuelt trin', 'Måler svartid'],
    ['blocked', 'Blokeret', 'Årsag', 'Mangler svar'],
  ])('viser kun relevante oplysninger for %s', async (status, label, heading, detail) => {
    api.tasks.mockResolvedValue([{ side_task_id: 's-1', title: 'Broen', session_id: 'first', status,
      bevis: 'Godkendt i revision abc123', dismiss_reason: 'Dublet af planen',
      state_reason: 'Mangler svar', current_step: 'Måler svartid', prompt: 'Undersøg broen' }])
    render(<Fixture />)
    fireEvent.click(screen.getByText('Søg'))
    fireEvent.click(screen.getByText('Opgaver'))
    fireEvent.change(screen.getByRole('textbox'), { target: { value: detail } })
    fireEvent.click(await screen.findByText('Broen'))
    const summary = screen.getByRole('region', { name: 'Opgavestatus' })
    expect(summary).toHaveTextContent(label)
    expect(summary).toHaveTextContent(heading)
    expect(summary).toHaveTextContent(detail)
    for (const other of ['Godkendt i revision abc123', 'Dublet af planen', 'Mangler svar', 'Måler svartid']) {
      if (other !== detail) expect(summary).not.toHaveTextContent(other)
    }
    fireEvent.click(screen.getByText('Tilbage til opgaver'))
    expect(screen.getByRole('textbox')).toHaveValue(detail)
    fireEvent.change(screen.getByRole('textbox'), { target: { value: status === 'completed' ? 'Dublet' : 'abc123' } })
    expect(screen.queryByText('Broen')).toBeNull()
  })
})
