import { render, screen, fireEvent } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import { SystemStatus } from './SystemStatus'
vi.mock('./JarvisMind', () => ({ JarvisMind: ({ advanced }: { advanced?: boolean }) => <div>Jarvis indre {advanced ? 'rå' : 'menneskelig'}</div> }))
vi.mock('./MatrixKarakterer', () => ({ MatrixKarakterer: () => <div>Karakterernes kørsel</div> }))
vi.mock('../shell/CentralBadge', () => ({ CentralBadge: () => <div>Centraldata</div> }))
vi.mock('../settings/HooksSection', () => ({ HooksSection: () => <div>Sandboxdata</div> }))
vi.mock('./missioncontrol/PromptManifest', () => ({ PromptManifest: () => <div>Promptdata</div> }))

describe('Systemstatus', () => {
  it('åbner kun det valgte område og bevarer enkel og avanceret visning af Jarvis Mind', () => {
    render(<SystemStatus isOwner />)
    expect(screen.queryByText(/Jarvis indre/)).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Jarvis Mind' }))
    expect(screen.getByText('Jarvis indre menneskelig')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Avanceret' }))
    expect(screen.getByText('Jarvis indre rå')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Matrix-karakterer' }))
    expect(screen.queryByText(/Jarvis indre/)).toBeNull()
    expect(screen.getByText('Karakterernes kørsel')).toBeTruthy()
  })
  it('åbner direkte links til Jarvis Mind', () => {
    render(<SystemStatus isOwner initialSection="jarvisMind" />)
    expect(screen.getByText('Jarvis indre menneskelig')).toBeTruthy()
  })
})
