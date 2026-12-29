import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, cleanup, waitFor } from '@testing-library/react'
import * as api from '../../lib/api'
import { Kontinuitet } from './Kontinuitet'

vi.mock('../../lib/api', () => ({ getKontinuitet: vi.fn() }))

const cfg = { apiBaseUrl: 'http://t', authToken: 't' }
const OK = {
  status: 'ok', revision: 4, age_s: 30,
  sources: [
    { source: 'heartbeat', last_good: '2026-12-29T12:07:00Z', age_s: 180, enabled: true },
    { source: 'bridge', last_good: null, age_s: null, enabled: false },
  ],
  coverage: { gaps: 2, open: 1 }, obligations: [{ ref: 't7', execution: 'completed', review: 'pending' }],
  omitted: { optional_groups: 3 }, pending_delivery: { measured: false }, runtime: { measured: false },
  sections: { handoff: { on: false, reason: 'flag_off' } }, local_response: { available: false, reason: 'flag_off' },
  time: { n: 0, measured: false },
}

afterEach(() => { cleanup(); vi.clearAllMocks() })

describe('Kontinuitet', () => {
  it('viser kilder, huller, løfter og siger umålt hvor intet er målt', async () => {
    vi.mocked(api.getKontinuitet).mockResolvedValue(OK as never)
    render(<Kontinuitet config={cfg} />)
    expect(await screen.findByText('heartbeat')).toBeInTheDocument()
    expect(screen.getByText(/Revision 4 · 30 s gammel · 2 huller \(1 åbne\) · 1 løfter · 3 udeladte grupper/)).toBeInTheDocument()
    expect(screen.getByText('ingen god opdatering')).toBeInTheDocument()
    expect(screen.getByText('slukket')).toBeInTheDocument()
    expect(screen.getByText('Umålt')).toBeInTheDocument()  // levering
    expect(screen.getByText(/Jobbet har intet hjerteslag/)).toBeInTheDocument()
    expect(screen.getByText('fra (flag_off)')).toBeInTheDocument()
    expect(screen.getByText('ikke muligt (flag_off)')).toBeInTheDocument()
    expect(screen.getByText('t7')).toBeInTheDocument()
  })

  it('viser episoder: åben markeret, lukket med interval, og tom kildeliste forklarer sig', async () => {
    vi.mocked(api.getKontinuitet).mockResolvedValue({
      ...OK, sources: [],
      episodes: { open: 1, closed: 1, recent: [
        { subject: 'discord', opened_at: '2026-12-29T15:24:21Z', closed_at: null },
        { subject: 'heartbeat', opened_at: '2026-12-29T15:20:00Z', closed_at: '2026-12-29T15:24:21Z' }] },
    } as never)
    const { container } = render(<Kontinuitet config={cfg} />)
    expect(await screen.findByText('Episoder: 1 åbne · 1 lukkede')).toBeInTheDocument()
    const prik = (navn: string) => screen.getByText(navn).previousElementSibling
    expect(prik('discord')).toHaveClass('on')      // åben episode: tændt prik
    expect(prik('heartbeat')).toHaveClass('off')   // lukket: slukket prik
    expect(container.querySelectorAll('[aria-label="Episoder"] .jm-dot')).toHaveLength(2)
    expect(screen.getByText('åben siden 2026-12-29T15:24:21Z')).toHaveClass('mk-tone-warn')
    expect(screen.getByText('2026-12-29T15:20:00Z → 2026-12-29T15:24:21Z')).toHaveClass('jm-dim')
    expect(screen.getByText('Ingen kilder med målt dækning endnu.')).toBeInTheDocument()
  })

  it('uden episoder i svaret står der nul og ingen liste', async () => {
    vi.mocked(api.getKontinuitet).mockResolvedValue(OK as never)
    render(<Kontinuitet config={cfg} />)
    expect(await screen.findByText('Episoder: 0 åbne · 0 lukkede')).toBeInTheDocument()
  })

  it('et job der står stille og forældet levering er tydeligt dårligt', async () => {
    vi.mocked(api.getKontinuitet).mockResolvedValue({
      ...OK,
      runtime: { last_tick_at: 'x', age_s: 900, interval_s: 30, stale: true, status: 'ok', added: 0, error: null,
        ticks: 5, pending: 3, lost: 0, degraded: false, last_bus_id: 1 },
      pending_delivery: { pending: 3, lost: 0, degraded: false, stale: true },
    } as never)
    render(<Kontinuitet config={cfg} />)
    const job = await screen.findByText(/Jobbet står stille — sidste tick for 15 min siden/)
    expect(job).toHaveClass('mk-tone-bad')
    expect(screen.getByText(/3 ventende · 0 tabt — FORÆLDET/)).toHaveClass('mk-tone-bad')
  })

  it('en ikke-ok status forklarer sig og viser ikke en tom tabel', async () => {
    vi.mocked(api.getKontinuitet).mockResolvedValue({ status: 'not_started', reason: 'no_store' } as never)
    render(<Kontinuitet config={cfg} />)
    expect(await screen.findByText(/Kontinuitetslageret findes ikke endnu/)).toBeInTheDocument()
    expect(screen.queryByLabelText('Kilder')).toBeNull()
  })

  it('en fejl i hentningen siges højt og bliver ikke til tomhed', async () => {
    vi.mocked(api.getKontinuitet).mockRejectedValue(new Error('403'))
    render(<Kontinuitet config={cfg} />)
    await waitFor(() => expect(screen.getByText(/Kunne ikke hente kontinuiteten: .*403/)).toBeInTheDocument())
  })
})
