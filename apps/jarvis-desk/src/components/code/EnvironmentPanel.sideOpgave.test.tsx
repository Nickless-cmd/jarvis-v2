import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'

/**
 * 1:1 reference-disciplin i Miljøpanelet (4/12-2026):
 * Miljøpanelet indeholder KUN de fem sektioner fra referencebillederne
 * (Environment, Context, Subagenter, Outputs, Background tasks) og tilføjer
 * ikke ekstra handlingsknapper som «Opret side-opgave» i bunden. Sideopgaver
 * håndteres i deres eget panel via menuen.
 */
const getGitStatus = vi.fn()
vi.mock('../../lib/api', async (orig) => ({
  ...(await orig() as object),
  getGitStatus: (...a: unknown[]) => getGitStatus(...a),
  pingServer: vi.fn().mockResolvedValue(10),
}))

import { EnvironmentPanel } from './EnvironmentPanel'
const cfg = { apiBaseUrl: 'http://x', authToken: 't' }

describe('EnvironmentPanel — ingen ekstra handlinger uden for referencerne', () => {
  beforeEach(() => {
    getGitStatus.mockReset()
    getGitStatus.mockResolvedValue({ is_git: true, branch: 'main', dirty: 0, added: 0, removed: 0 })
  })

  it('tilføjer ikke ekstra Opret side-opgave- eller Pull request-knapper i miljøoversigten', async () => {
    render(<EnvironmentPanel config={cfg} kind="container" root="repo" working
      isOwner onOpretSideOpgave={vi.fn()} />)
    await waitFor(() => expect(screen.getByText('main')).toBeInTheDocument())
    expect(screen.queryByRole('button', { name: 'Opret side-opgave' })).toBeNull()
    expect(screen.queryByRole('button', { name: /Opret pull request/ })).toBeNull()
  })
})
