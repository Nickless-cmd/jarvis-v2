import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { SystemStatus } from '../components/cowork/SystemStatus'
import { getMindIndex, getMindSection, streamCentral } from '../lib/api'
import { subscribeCentralStream } from '../lib/centralStream'
import { emitZone } from '../lib/coworkZone'
import { CoworkView } from './CoworkView'

const abort = vi.hoisted(() => vi.fn())
const config = { apiBaseUrl: 'https://example.invalid', authToken: 'test-a' }
vi.mock('../hooks/useSettings', () => ({ useSettings: () => ({ settings: config }) }))
vi.mock('../hooks/useCoworkData', () => ({ useCoworkData: () => ({}) }))
vi.mock('../lib/api', async (original) => ({
  ...await original<typeof import('../lib/api')>(),
  getMindIndex: vi.fn().mockResolvedValue({ index: [{ section: 'mind', label: 'Prøveindeks', ready: true }] }),
  getMindSection: vi.fn().mockResolvedValue({ active: true }),
  pingServer: vi.fn().mockResolvedValue(10),
  streamCentral: vi.fn(() => ({ abort })),
}))

const event = {
  cluster: 'test', nerve: 'probe', decision: 'Syntetisk signal',
  kind: 'test', reason: '', run_id: 'test', security: false,
}

function expectClosed() {
  expect({
    mounted: !!screen.queryByRole('tablist', { name: 'Jarvis Mind' }),
    index: vi.mocked(getMindIndex).mock.calls.length,
    sections: vi.mocked(getMindSection).mock.calls.length,
    streams: vi.mocked(streamCentral).mock.calls.length,
  }).toEqual({ mounted: false, index: 0, sections: 0, streams: 0 })
}

describe('Jarvis Mind i Systemstatus', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    emitZone('jarvisMind')
  })

  afterEach(() => { cleanup(); emitZone('mc') })

  it.each(['partner', 'member', 'guest', undefined] as const)('holder ejerens panel lukket ved rollen %s', role => {
    render(<CoworkView role={role} />)
    expectClosed()
  })

  it('afviser også direkte visning uden ejerstatus', () => {
    render(<SystemStatus config={config} isOwner={false} initialSection="jarvisMind" />)
    expectClosed()
  })

  it('fjerner panelet og lukker strømmen ved skift fra ejer til partner', async () => {
    const view = render(<CoworkView role="owner" />)
    expect(await screen.findByRole('tab', { name: 'Prøveindeks' })).toBeInTheDocument()
    expect(getMindSection).toHaveBeenCalled()
    const stream = vi.mocked(streamCentral)
    act(() => stream.mock.calls[0]![1](event))
    expect(screen.getByText(event.decision)).toBeInTheDocument()
    view.rerender(<CoworkView role="partner" />)
    expect(abort).toHaveBeenCalledOnce()
    expect(screen.queryByText(event.decision)).toBeNull()
    expect(screen.queryByRole('tablist', { name: 'Jarvis Mind' })).toBeNull()
  })

  it('rydder også det gamle panels puls når et andet panel skifter login først', async () => {
    render(<SystemStatus config={config} isOwner initialSection="jarvisMind" />)
    await screen.findByRole('tab', { name: 'Prøveindeks' })
    const stream = vi.mocked(streamCentral)
    act(() => stream.mock.calls[0]![1](event))
    expect(screen.getByText(event.decision)).toBeInTheDocument()
    const other = vi.fn()
    let off: (() => void) | undefined
    try {
      act(() => { off = subscribeCentralStream({ ...config, authToken: 'test-b' }, other) })
      expect(screen.queryByText(event.decision)).toBeNull()
      act(() => stream.mock.calls[1]![1]({ ...event, decision: 'Andet login' }))
      expect(other).toHaveBeenCalledOnce()
      expect(screen.queryByText('Andet login')).toBeNull()
    } finally { off?.() }
  })

  it.each([
    { next: { ...config, authToken: 'test-b' }, shared: false },
    { next: { ...config, apiBaseUrl: 'https://other.invalid' }, shared: false },
    { next: { ...config, authToken: 'test-b' }, shared: true },
    { next: { ...config, apiBaseUrl: 'https://other.invalid' }, shared: true },
  ])(
    'rydder gammel puls ved skift af forbindelse %#', async ({ next, shared }) => {
      const other = vi.fn()
      const off = shared ? subscribeCentralStream({ ...config }, other) : null
      try {
        const view = render(<SystemStatus config={config} isOwner initialSection="jarvisMind" />)
        await screen.findByRole('tab', { name: 'Prøveindeks' })
        const stream = vi.mocked(streamCentral)
        expect(stream).toHaveBeenCalledOnce()
        act(() => stream.mock.calls[0]![1](event))
        expect(screen.getByText(event.decision)).toBeInTheDocument()
        view.rerender(<SystemStatus config={next} isOwner initialSection="jarvisMind" />)
        expect(abort).toHaveBeenCalledOnce()
        expect(stream).toHaveBeenCalledTimes(2)
        expect(stream.mock.calls[1]![0]).toEqual(next)
        expect(screen.queryByText(event.decision)).toBeNull()
        expect(screen.queryByLabelText('Jarvis arbejder…')).toBeNull()
        act(() => stream.mock.calls[0]![1]({ ...event, decision: 'Forsinket' }))
        expect(screen.queryByText('Forsinket')).toBeNull()
        await act(async () => {
          stream.mock.calls[1]![1]({ ...event, decision: 'Nyt signal' })
        })
        expect(screen.getByText('Nyt signal')).toBeInTheDocument()
        expect(screen.queryByText('Forsinket')).toBeNull()
        expect(other).toHaveBeenCalledTimes(shared ? 1 : 0)
      } finally { off?.() }
    },
  )
})
