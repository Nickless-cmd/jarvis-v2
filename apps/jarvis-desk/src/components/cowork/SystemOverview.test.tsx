import { render, screen, waitFor } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import { SystemOverview } from './SystemOverview'
import { getCentralRealtime } from '../../lib/api'
vi.mock('../../lib/api', () => ({ getCentralRealtime: vi.fn() }))
vi.mock('../../lib/centralStream', () => ({ subscribeCentralStream: vi.fn(() => () => {}) }))

describe('systemoverblik', () => {
  it('viser ukendt ved fejl og hændelser når Central svarer', async () => {
    vi.mocked(getCentralRealtime).mockRejectedValueOnce(new Error('offline'))
    const { unmount } = render(<SystemOverview config={{ apiBaseUrl: 'http://example', authToken: 'x' }} />)
    expect(await screen.findByText(/ikke hente Centralens status/)).toBeTruthy()
    unmount()
    vi.mocked(getCentralRealtime).mockResolvedValueOnce({ status: 'yellow', coverage: {}, diagnose: {}, feed: [], incidents: [{cluster:'c',nerve:'n',kind:'incident',severity:'warning',message:'Test hændelse',ts:'x'}], open_breakers: [], config_drift: null, learning: {} })
    render(<SystemOverview config={{ apiBaseUrl: 'http://example', authToken: 'x' }} />)
    await waitFor(() => expect(screen.getByText('Test hændelse')).toBeTruthy())
    expect(screen.getByText('Opmærksomhed')).toBeTruthy()
  })
})
