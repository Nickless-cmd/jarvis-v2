import { beforeEach, describe, it, expect, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { act } from 'react'
import { emitZone } from '../lib/coworkZone'
import { onOpenSettingsModal } from '../lib/settingsModal'

vi.mock('../hooks/useSettings', () => ({
  useSettings: () => ({ settings: { apiBaseUrl: 'http://x', authToken: 't' }, auth: { role: 'owner' } }),
}))
vi.mock('../hooks/useCoworkData', () => ({
  useCoworkData: () => ({
    queue: [], plans: [], todos: [], channels: [{ name: 'discord', online: true, unread: 0 }],
    shareGuard: [], agents: [], resolve: vi.fn(), resolveShare: vi.fn(),
    kilder: {
      queue: { data: null, at: null, fejlet: false },
      shareGuard: { data: null, at: null, fejlet: false },
      agents: { data: null, at: null, fejlet: false },
    },
  }),
}))
vi.mock('../lib/coworkApi', async (orig) => ({
  ...(await orig<typeof import('../lib/coworkApi')>()),
  getAccountWorkspace: vi.fn().mockResolvedValue({
    path_name: '/workspace', files: 4, disk_bytes: 1024, encrypted: true, trusted: true,
  }),
  getOperatorChannel: vi.fn().mockResolvedValue({ open: false }),
  getCheckpoints: vi.fn().mockResolvedValue({ antal: 0, punkter: [] }),
}))
vi.mock('../components/cowork/ExternalWorkforcePanel', () => ({
  ExternalWorkforcePanel: () => <div>external-workforce</div>,
}))

import { CoworkView } from './CoworkView'

describe('CoworkView command center', () => {
  beforeEach(() => emitZone('mc'))

  it('owner: forsiden vises, og detaljevisningerne (inkl. Agenter) kan åbnes', async () => {
    render(<CoworkView role="owner" />)
    expect(screen.getByRole('heading', { name: 'Mission Control', level: 1 })).toBeInTheDocument()
    await act(async () => { screen.getByRole('button', { name: 'Alle visninger' }).click() })
    expect(screen.getByText('Oversigt')).toBeTruthy()
    expect(screen.getAllByText('Agenter').length).toBeGreaterThan(0)  // owner-only fane+rude
    await act(async () => { screen.getByRole('button', { name: 'Overblik' }).click() })
    expect(screen.getByRole('button', { name: 'Alle visninger' })).toBeInTheDocument()
  })

  it('member: ingen Agenter (owner-only)', async () => {
    render(<CoworkView role="member" />)
    await act(async () => { screen.getByRole('button', { name: 'Alle visninger' }).click() })
    expect(screen.getByText('Oversigt')).toBeTruthy()
    expect(screen.queryAllByText('Agenter').length).toBe(0)
  })

  it('workspace beholder operationel arbejdskontrol uden globale runtime-kontakter eller dublet-sideopgaver', async () => {
    render(<CoworkView role="owner" />)
    act(() => emitZone('workspace'))
    expect(screen.getByRole('heading', { name: 'Arbejdsområde', level: 1 })).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('Adgang til denne computer')).toBeInTheDocument())
    expect(screen.getByText('Fortryd redigeringsrunde')).toBeInTheDocument()
    expect(screen.queryByText(/Begræns terminalkommandoer med en sandkasse/i)).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Sideopgaver' })).not.toBeInTheDocument()
  })

  it('indstillings-zoner via emitZone skifter IKKE Arbejde-fladen væk fra Mission Control', () => {
    let modalTarget: { category: string; focusSection?: string } | null = null
    const off = onOpenSettingsModal((target) => { modalTarget = target })
    render(<CoworkView role="owner" />)
    act(() => emitZone('location'))
    expect(screen.getByRole('heading', { name: 'Mission Control', level: 1 })).toBeInTheDocument()
    expect(modalTarget).toEqual({ category: 'general', focusSection: 'location' })
    off()
  })
})
