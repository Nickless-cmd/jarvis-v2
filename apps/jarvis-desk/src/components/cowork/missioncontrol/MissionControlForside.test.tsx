import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, within, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MissionControlForside } from './MissionControlForside'
import { nyKilde, kildeSvar, kildeFejl } from '../../../lib/kilde'

const apiFetch = vi.fn()
vi.mock('../../../lib/api', () => ({ apiFetch: (...a: unknown[]) => apiFetch(...a) }))
vi.mock('../../../lib/missionControlApi', () => ({ getMcRuns: (c: unknown) => apiFetch(c, 'runs') }))
vi.mock('../../../lib/routinesApi', () => ({
  listRoutines: (c: unknown) => apiFetch(c, 'routines'), rutineTitel: (r: { name: string }) => r.name,
}))
vi.mock('../../../lib/sideTasksApi', () => ({ getAlleSideTasks: (c: unknown) => apiFetch(c, 'side') }))

const alleSvar = () => ({ queue: kildeSvar(true as const), shareGuard: kildeSvar(true as const), agents: kildeSvar(true as const) })
const intet = () => ({ queue: nyKilde<true>(), shareGuard: nyKilde<true>(), agents: nyKilde<true>() })

const side = (over: Partial<Parameters<typeof MissionControlForside>[0]> = {}) => (
  <MissionControlForside config={{ apiBaseUrl: 'http://t', authToken: 't' }} isOwner queue={[]} agents={[]}
    kilder={alleSvar()} shareGuard={[]} onResolveQueue={vi.fn()} onResolveShare={vi.fn()}
    onDetalje={vi.fn()} onSeLeverancer={vi.fn()} {...over} />
)
const kort = (navn: string) => within(screen.getByRole('group', { name: navn }))
const alt = ['Igangværende kørsler', 'Kræver din handling', 'Sidste 24 timer', 'Arbejder nu']

const tomtMenKendt = async (_c: unknown, p: string) =>
  p === '/chat/active-runs' ? { sessions: [] } : p === 'runs' ? { recent_runs: [] } : []

beforeEach(() => { apiFetch.mockReset() })

describe('Mission Control-forsiden: ukendt er ikke nul', () => {
  it('viser «—» og aldrig 0 eller «Alt roligt» når alle kilder fejler', async () => {
    apiFetch.mockRejectedValue(new Error('nede'))
    const fejl = { queue: kildeFejl(nyKilde<true>()), shareGuard: kildeFejl(nyKilde<true>()), agents: kildeFejl(nyKilde<true>()) }
    render(side({ kilder: fejl }))
    await waitFor(() => expect(kort('Igangværende kørsler').getByText('Kunne ikke hentes')).toBeInTheDocument())
    for (const navn of alt) expect(kort(navn).getByText(/^— /)).toBeInTheDocument()
    expect(screen.queryByText(/^0 /)).toBeNull()
    expect(screen.queryByText(/Alt roligt/)).toBeNull()
    expect(screen.queryByText('Ingen afventende godkendelser')).toBeNull()
    expect(screen.queryByText('Ingen aktive kørsler')).toBeNull()
    expect(screen.getByRole('status')).toHaveTextContent('Status kan ikke bekræftes')
  })

  it('er ukendt før første svar', () => {
    apiFetch.mockReturnValue(new Promise(() => {}))
    render(side({ kilder: intet() }))
    for (const navn of alt) expect(kort(navn).getByText(/^— /)).toBeInTheDocument()
    expect(screen.queryByText(/Alt roligt/)).toBeNull()
  })

  it('degraded aktiv-liste (200 med tom liste) er ukendt', async () => {
    apiFetch.mockImplementation(async (c: unknown, p: string) =>
      p === '/chat/active-runs' ? { sessions: [], degraded: true } : tomtMenKendt(c, p))
    render(side())
    await waitFor(() => expect(kort('Igangværende kørsler').getByText('Kunne ikke hentes')).toBeInTheDocument())
    expect(kort('Igangværende kørsler').getByText('— aktive')).toBeInTheDocument()
    expect(screen.queryByText(/Alt roligt/)).toBeNull()
  })

  it('en fejlet kø med gammelt svar står som forældet med alder', async () => {
    apiFetch.mockImplementation(tomtMenKendt)
    const gammel = { data: true as const, at: Date.now() - 120_000, fejlet: true }
    render(side({ kilder: { ...alleSvar(), queue: gammel } }))
    expect(kort('Kræver din handling').getByText('Forældet · 2 min gammel')).toBeInTheDocument()
    expect(screen.queryByText(/Alt roligt/)).toBeNull()
  })

  it('målt nul vises som 0 og «Alt roligt»', async () => {
    apiFetch.mockImplementation(tomtMenKendt)
    render(side())
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Alt roligt'))
    expect(kort('Igangværende kørsler').getByText('0 aktive')).toBeInTheDocument()
    expect(kort('Sidste 24 timer').getByText('0 fejl')).toBeInTheDocument()
  })

  it('Godkend går til den eksisterende handling, og Afvis ligger under Vis', async () => {
    apiFetch.mockImplementation(tomtMenKendt)
    const onResolveQueue = vi.fn()
    render(side({ onResolveQueue, queue: [{ id: 'q1', kind: 'proposal', title: 'Forslag', detail: 'd', source: 's' }] }))
    await userEvent.click(screen.getByRole('button', { name: 'Godkend' }))
    expect(onResolveQueue).toHaveBeenCalledWith('q1', 'approve')
    await userEvent.click(screen.getByRole('button', { name: 'Vis' }))
    await userEvent.click(screen.getByRole('button', { name: 'Afvis' }))
    expect(onResolveQueue).toHaveBeenCalledWith('q1', 'reject')
  })
})
