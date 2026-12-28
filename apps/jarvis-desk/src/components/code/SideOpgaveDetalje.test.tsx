import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * Detalje-boksen for en sideopgave — de FEM funktioner Bjørn bad om 6/12-2026:
 *
 *   «side opgave modal som du bygget mangler mulighed for at læse og redigere
 *    eller commentere på opgaven. Eller sætte state på opgaven eller sende en
 *    agenten via tasks på en specifik opgave direkt fra modal og selvfølgelig
 *    slet knappen i modal mangler.»
 *
 * ## Hvorfor vagterne klikker i stedet for at grep'e
 *
 * Aftenens fejlform var en prop der var ERKLÆRET men aldrig KALD'T: menupunktet
 * der aldrig blev vist, dialogen der aldrig kunne åbne. En test der leder efter
 * strengen «opdaterSideTask» i kilden ville være grøn selv om knappen ikke
 * findes. Hver test her klikker den faktiske knap og kræver at det faktiske
 * API-kald skete — og at brugeren ser svaret.
 */

const getKommentarer = vi.fn()
const sendKommentar = vi.fn()
const opdaterSideTask = vi.fn()
const setSideTaskStatus = vi.fn()

vi.mock('../../lib/sideTasksApi', () => ({
  getKommentarer: (...a: unknown[]) => getKommentarer(...a),
  sendKommentar: (...a: unknown[]) => sendKommentar(...a),
  opdaterSideTask: (...a: unknown[]) => opdaterSideTask(...a),
  setSideTaskStatus: (...a: unknown[]) => setSideTaskStatus(...a),
}))

import { SideOpgaveDetalje } from './SideOpgaveDetalje'
import type { SideTask } from '../../lib/sideTasksApi'

const cfg = { apiBaseUrl: 'http://x', authToken: 't' }

function opgave(over: Partial<SideTask> = {}): SideTask {
  return {
    side_task_id: 'side-1',
    title: 'Ret tre datafejl',
    prompt: 'Ret de tre datafejl i Mission Control.',
    tldr: 'tre fejl',
    status: 'pending',
    session_id: 's1',
    created_at: '2026-12-05T22:00:00Z',
    autonomy_mode: 'inspect',
    max_minutes: 20,
    max_tool_calls: 12,
    ...over,
  } as SideTask
}

/** Første kald til en mock, med en tydelig fejl hvis den aldrig blev kaldt. */
function førsteKald<T extends unknown[]>(fn: { mock: { calls: T[] } }): T {
  const kald = fn.mock.calls[0]
  if (!kald) throw new Error('mocken blev aldrig kaldt')
  return kald
}

beforeEach(() => {
  getKommentarer.mockReset().mockResolvedValue([])
  sendKommentar.mockReset().mockResolvedValue({
    comment_id: 'c1', side_task_id: 'side-1', principal_id: 'owner',
    body: 'en kommentar', kind: 'comment', created_at: '2026-12-06T00:00:00Z',
  })
  opdaterSideTask.mockReset().mockResolvedValue(undefined)
  setSideTaskStatus.mockReset().mockResolvedValue(undefined)
})

describe('SideOpgaveDetalje — læsning', () => {
  it('viser opgavens indhold og rammer', async () => {
    render(<SideOpgaveDetalje opgave={opgave()} config={cfg} onClose={() => {}} />)
    expect(await screen.findByTestId('side-opgave-detalje')).toBeInTheDocument()
    expect(screen.getByText('Ret de tre datafejl i Mission Control.')).toBeInTheDocument()
    expect(screen.getByText(/Må læse og undersøge/)).toBeInTheDocument()
  })
})

describe('SideOpgaveDetalje — redigering', () => {
  it('Redigér skifter boksen til formular og gemmer gennem API', async () => {
    render(<SideOpgaveDetalje opgave={opgave()} config={cfg} onClose={() => {}} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Redigér' }))

    const titel = await screen.findByDisplayValue('Ret tre datafejl')
    await userEvent.clear(titel)
    await userEvent.type(titel, 'Ret fire datafejl')
    await userEvent.click(screen.getByRole('button', { name: 'Gem' }))

    await waitFor(() => expect(opdaterSideTask).toHaveBeenCalledTimes(1))
    const [, id, aendringer] = førsteKald(opdaterSideTask)
    expect(id).toBe('side-1')
    expect(aendringer.title).toBe('Ret fire datafejl')
    // Boksen går tilbage til læsning og viser den nye titel — ikke kun at
    // kaldet skete.
    expect(await screen.findByText('Opgaven er opdateret')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Ret fire datafejl' })).toBeInTheDocument()
  })
})

describe('SideOpgaveDetalje — kommentarer', () => {
  it('henter tråden og sender en ny kommentar', async () => {
    getKommentarer.mockResolvedValue([{
      comment_id: 'c0', side_task_id: 'side-1', principal_id: 'partner',
      body: 'vi har set på det', kind: 'comment', created_at: '2026-12-05T23:00:00Z',
    }])
    render(<SideOpgaveDetalje opgave={opgave()} config={cfg} onClose={() => {}} />)

    expect(await screen.findByText('vi har set på det')).toBeInTheDocument()

    const felt = screen.getByLabelText('Ny kommentar')
    await userEvent.type(felt, 'en kommentar')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))

    await waitFor(() => expect(sendKommentar).toHaveBeenCalledTimes(1))
    expect(førsteKald(sendKommentar)[2]).toBe('en kommentar')
    // Den nye kommentar står i tråden bagefter.
    expect(await screen.findByText('en kommentar')).toBeInTheDocument()
  })
})

describe('SideOpgaveDetalje — status', () => {
  it('Sæt på pause kalder status-ruten med paused', async () => {
    render(<SideOpgaveDetalje opgave={opgave()} config={cfg} onClose={() => {}} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Sæt på pause' }))

    await waitFor(() => expect(setSideTaskStatus).toHaveBeenCalledTimes(1))
    expect(førsteKald(setSideTaskStatus)[2]).toBe('paused')
    expect(await screen.findByText('Opgaven er sat på pause')).toBeInTheDocument()
  })
})

describe('SideOpgaveDetalje — tildel en agent', () => {
  it('knappen findes og kalder onTildel med opgaven', async () => {
    const onTildel = vi.fn()
    const onClose = vi.fn()
    render(<SideOpgaveDetalje opgave={opgave()} config={cfg} onClose={onClose} onTildel={onTildel} />)

    await userEvent.click(await screen.findByRole('button', { name: /Tildel en agent/ }))
    expect(onTildel).toHaveBeenCalledTimes(1)
    expect((førsteKald(onTildel)[0] as { side_task_id: string }).side_task_id).toBe('side-1')
  })
})

describe('SideOpgaveDetalje — afvis (den gamle «slet»)', () => {
  it('kræver en grund og sender dismissed med reason', async () => {
    render(<SideOpgaveDetalje opgave={opgave()} config={cfg} onClose={() => {}} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Afvis opgaven' }))

    // Uden tekst er knappen spærret — en lukning uden sin grund er den tavse
    // sletning der blev fjernet 8/10.
    const bekræft = screen.getByRole('button', { name: 'Afvis' })
    expect(bekræft).toBeDisabled()

    await userEvent.type(screen.getByLabelText('Grund'), 'ikke relevant længere')
    await userEvent.click(bekræft)

    await waitFor(() => expect(setSideTaskStatus).toHaveBeenCalledTimes(1))
    const [, , status, opts] = førsteKald(setSideTaskStatus)
    expect(status).toBe('dismissed')
    expect(opts.reason).toBe('ikke relevant længere')
    expect(await screen.findByText('ikke relevant længere')).toBeVisible()
    expect(await screen.findByText('Opgaven er afvist')).toBeInTheDocument()
  })

  it('«Luk som færdig» kræver et bevis', async () => {
    render(<SideOpgaveDetalje opgave={opgave()} config={cfg} onClose={() => {}} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Luk som færdig…' }))

    await userEvent.type(screen.getByLabelText('Bevis'), 'tre fejl rettet i commit abc')
    await userEvent.click(screen.getByRole('button', { name: 'Bekræft lukning' }))

    await waitFor(() => expect(setSideTaskStatus).toHaveBeenCalledTimes(1))
    const [, , status, opts] = førsteKald(setSideTaskStatus)
    expect(status).toBe('completed')
    expect(opts.bevis).toBe('tre fejl rettet i commit abc')
    expect(await screen.findByText('tre fejl rettet i commit abc')).toBeVisible()
  })
})
