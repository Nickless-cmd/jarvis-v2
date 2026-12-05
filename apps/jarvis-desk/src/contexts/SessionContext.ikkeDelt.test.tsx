import { describe, it, expect, vi, beforeEach } from 'vitest'
import { useContext } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { SessionContext, SessionProvider } from './SessionContext'
import * as api from '../lib/api'

// Remote control (5/12-2026): slaas delingen fra mens en enhed har samtalen
// aaben, svarer serveren 404 paa hentningen. Det er et ENDELIGT svar — som
// 403 — men uden en egen gren faldt det i «forbigaaende fejl» og blev pollet i
// det uendelige, mens samtalen stod paa skaermen som om den stadig var
// tilgaengelig. Denne test holder paa selve reglen; fladen der viser den
// («Ikke laengere delt») bygger paa `ikkeDelt` herfra.
vi.mock('../lib/api', () => ({
  listSessions: vi.fn(),
  getSession: vi.fn(),
}))

const cfg = { apiBaseUrl: 'http://t', authToken: 't' }

function Probe() {
  const ctx = useContext(SessionContext)
  if (!ctx) throw new Error('mangler provider')
  return <span data-testid="probe">{ctx.ikkeDelt ? 'ikke-delt' : 'ok'}</span>
}

const kodeSession = {
  id: 's1', title: 'Kode', workspace_kind: 'code', updated_at: '2026-12-05T20:00:00Z',
}

const vis = () => render(
  <SessionProvider config={cfg}><Probe /></SessionProvider>,
)

describe('SessionContext — delingen trukket tilbage', () => {
  beforeEach(() => {
    localStorage.clear()
    delete (window as unknown as { jarvisDesk?: unknown }).jarvisDesk
    vi.mocked(api.listSessions).mockResolvedValue([kodeSession] as never)
  })

  it('404 på hentning sætter ikkeDelt — ikke «samtalen er i stykker»', async () => {
    vi.mocked(api.getSession).mockRejectedValue({ statusCode: 404 })
    localStorage.setItem('jarvis-desk:activeSession', 's1')
    vis()
    await waitFor(() => expect(screen.getByTestId('probe').textContent).toBe('ikke-delt'))
  })

  it('en hentning der lykkes lader ikkeDelt stå falsk', async () => {
    vi.mocked(api.getSession).mockResolvedValue({
      session: { id: 's1', title: 'Kode', updated_at: '2026-12-05T20:00:00Z' },
      messages: [],
      etag: null,
    } as never)
    localStorage.setItem('jarvis-desk:activeSession', 's1')
    vis()
    await waitFor(() => expect(api.getSession).toHaveBeenCalled())
    expect(screen.getByTestId('probe').textContent).toBe('ok')
  })
})
