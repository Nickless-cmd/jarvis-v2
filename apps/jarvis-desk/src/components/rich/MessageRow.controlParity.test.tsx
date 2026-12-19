import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MessageRow } from './MessageRow'
import { RAEKKE_KEY } from '../../lib/visningsPref'

const apiFetch = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', async (original) => ({ ...(await original<typeof import('../../lib/api')>()), apiFetch }))

afterEach(() => { localStorage.removeItem(RAEKKE_KEY); apiFetch.mockReset() })

describe('Persisted surface identity disclosure', () => {
  it.each(['chat', 'code'] as const)('uses the historical run in %s', async (presentation) => {
    apiFetch.mockResolvedValue({ surfaces: [{ surface_id: 'synthetic-surface', revision: 1 }] })
    const text = '```jarvis-ui\n{"type":"stats","items":[{"label":"Fixture total","value":"42"}]}\n```'
    render(<MessageRow presentation={presentation} role="assistant" density="compact" streaming={false}
      blocks={[{ type: 'text', text }]} sessionId="synthetic-session" runId="visible-history-run"
      config={{ apiBaseUrl: 'http://synthetic', authToken: 'synthetic' }} />) // noqa: literal-credential
    expect(apiFetch).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Vis flade-ID’er' }))
    expect(await screen.findByText('synthetic-surface')).toBeInTheDocument()
    expect(apiFetch).toHaveBeenCalledWith(expect.anything(),
      '/chat/sessions/synthetic-session/runs/visible-history-run/surface-identities', { method: 'POST' })
  })
})

describe('Code control parity', () => {
  it.each(['0', '1'])('keeps distinct surface instances across text blocks in layout %s', async (layout) => {
    localStorage.setItem(RAEKKE_KEY, layout)
    apiFetch.mockRejectedValue({ statusCode: 503 })
    const text = '```jarvis-ui\n' + JSON.stringify({ type: 'control', title: 'Kontrol', fields: [
      { kind: 'slider', bind: 'antal', label: 'Antal', min: 0, max: 10, value: 3 },
    ] }) + '\n```'
    render(<MessageRow presentation="code" role="assistant" density="compact" streaming={false}
      blocks={[{ type: 'text', text, blokId: 'first' }, { type: 'text', text, blokId: 'second' }]}
      sessionId="synthetic-session" beskedId="synthetic-message"
      config={{ apiBaseUrl: 'http://synthetic', authToken: 'synthetic' }} />)  // noqa: literal-credential
    expect(await screen.findAllByRole('slider')).toHaveLength(2)
    await waitFor(() => expect(apiFetch).toHaveBeenCalledTimes(2))
    const instances = apiFetch.mock.calls.map((call) => new URL(String(call[1]), 'http://synthetic').searchParams.get('instans'))
    expect(new Set(instances).size).toBe(2)
  })
  it.each(['0', '1'])('does not request revisions without block IDs in layout %s', async (layout) => {
    localStorage.setItem(RAEKKE_KEY, layout)
    apiFetch.mockRejectedValue({ statusCode: 503 })
    const text = '```jarvis-ui\n' + JSON.stringify({ type: 'control', title: 'Kontrol', fields: [
      { kind: 'slider', bind: 'antal', label: 'Antal', min: 0, max: 10, value: 3 },
    ] }) + '\n```'
    render(<MessageRow presentation="code" role="assistant" density="compact" streaming={false}
      blocks={[{ type: 'text', text }, { type: 'text', text }]}
      sessionId="synthetic-session" beskedId="synthetic-message"
      config={{ apiBaseUrl: 'http://synthetic', authToken: 'synthetic' }} />)  // noqa: literal-credential
    const sliders = await screen.findAllByRole('slider')
    expect(sliders).toHaveLength(2)
    expect(await screen.findAllByText(/Revisionshistorik er midlertidigt utilgængelig/)).toHaveLength(2)
    fireEvent.change(sliders[0]!, { target: { value: '5' } })
    await new Promise((resolve) => setTimeout(resolve, 700))
    expect(apiFetch).not.toHaveBeenCalled()
  })
  it.each([['0', 'control'], ['1', 'control'], ['0', 'form'], ['1', 'form']])('shows %s layout and %s without writing on render', async (layout, type) => {
    localStorage.setItem(RAEKKE_KEY, layout)
    apiFetch.mockRejectedValue({ statusCode: 503 })
    const text = '```jarvis-ui\n' + JSON.stringify({ type, title: 'Kontrol', fields: [
      { kind: 'slider', bind: 'antal', label: 'Antal', min: 0, max: 10, value: 3 },
    ] }) + '\n```'
    render(<MessageRow presentation="code" role="assistant" density="compact" streaming={false}
      blocks={[{ type: 'text', text, blokId: 'synthetic-block' }]} sessionId="synthetic-session" beskedId="synthetic-message"
      config={{ apiBaseUrl: 'http://synthetic', authToken: 'synthetic' }} />)  // noqa: literal-credential
    expect(await screen.findByRole('slider')).toHaveValue('3')
    expect(await screen.findByText(/Revisionshistorik er midlertidigt utilgængelig/)).toBeInTheDocument()
    await waitFor(() => expect(apiFetch).toHaveBeenCalled())
    expect(apiFetch.mock.calls.every((call) => !call[2] || (call[2] as { method?: string }).method !== 'POST')).toBe(true)
    expect(String(apiFetch.mock.calls[0]?.[1])).toContain('session_id=synthetic-session')
    expect(String(apiFetch.mock.calls[0]?.[1])).toContain('besked_id=synthetic-message')
  })
})
