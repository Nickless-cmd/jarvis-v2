import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'

// Sidebar-hooks kræver providers + netværk; mock dem til ren render-test.
vi.mock('../../hooks/useSessions', () => ({
  useSessions: () => ({ sessions: [], activeId: null, select: vi.fn(), create: vi.fn(), rename: vi.fn(), remove: vi.fn() }),
}))
vi.mock('../../hooks/useSettings', () => ({
  useSettings: () => ({ settings: null }),
}))
vi.mock('../../hooks/useStream', () => ({
  useStream: () => ({ workingSessionId: null }),
  useStreamUdsnit: (vaelg: (v: any) => unknown) => vaelg(({ workingSessionId: null })),
}))
vi.mock('../../lib/api', () => ({
  searchSessions: vi.fn().mockResolvedValue([]),
  getActiveRuns: vi.fn().mockResolvedValue([]),
}))

import { Sidebar } from './Sidebar'

describe('Sidebar mode-bevidst', () => {
  it('viser kun arbejdszoner i cowork-surface uden indstillings-punkter', () => {
    render(<Sidebar surface="cowork" onSurface={() => {}} userName="Bjørn" />)
    expect(screen.getByText('Mission Control')).toBeInTheDocument()
    expect(screen.getByText('Arbejdsområde')).toBeInTheDocument()
    expect(screen.getByText('Opgaver')).toBeInTheDocument()
    expect(screen.getByText('Rutiner')).toBeInTheDocument()
    expect(screen.getByText('Notifikationer')).toBeInTheDocument()
    expect(screen.queryByText('Generelt')).not.toBeInTheDocument()
    expect(screen.queryByText('Konto og sikkerhed')).not.toBeInTheDocument()
    expect(screen.queryByText('Værktøjer og forbindelser')).not.toBeInTheDocument()
    expect(screen.queryByText('Om og hjælp')).not.toBeInTheDocument()
    expect(screen.queryByText('Ny samtale')).not.toBeInTheDocument()
  })

  it('viser session-liste i chat-surface', () => {
    render(<Sidebar surface="chat" onSurface={() => {}} userName="Bjørn" />)
    expect(screen.getByText('Ny samtale')).toBeInTheDocument()
    expect(screen.queryByText('Marketplace')).not.toBeInTheDocument()
  })
})
