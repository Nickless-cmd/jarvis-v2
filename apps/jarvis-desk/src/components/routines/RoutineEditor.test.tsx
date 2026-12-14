import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'

const createRoutine = vi.fn()
const updateRoutine = vi.fn()
vi.mock('../../lib/routinesApi', async (original) => ({
  ...(await original<typeof import('../../lib/routinesApi')>()),
  createRoutine: (...args: unknown[]) => createRoutine(...args),
  updateRoutine: (...args: unknown[]) => updateRoutine(...args),
}))

import { RoutineEditor } from './RoutineEditor'
import type { Routine } from '../../lib/routinesApi'

const config = { apiBaseUrl: 'http://desk.test', authToken: 'token' }
const paused: Routine = {
  routine_id: 'r-1', owner_user_id: 'bjorn', access_scope: 'user_private', name: 'Morgenblik',
  instruction: 'Saml dagen', capability_scope: 'chat', trigger_kind: 'manual', trigger_config: {},
  permission_policy: {}, delivery_policy: {}, inbox_policy: {}, retention_policy: {}, failure_policy: {},
  jarvis_restart_allowed: false, status: 'paused', version: 4,
  created_at: '2026-10-12T08:00:00Z', updated_at: '2026-10-12T08:00:00Z',
}

describe('RoutineEditor', () => {
  beforeEach(() => {
    createRoutine.mockReset().mockResolvedValue({ ...paused, status: 'active' })
    updateRoutine.mockReset().mockResolvedValue(paused)
  })

  it('is a dedicated selected tab and creation says that save activates', () => {
    render(<RoutineEditor config={config} onSaved={() => {}} onClose={() => {}} />)
    expect(screen.getByRole('tab', { name: 'Opret rutine' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('button', { name: 'Gem og aktivér' })).toBeEnabled()
  })

  it.each(['paused', 'stopped'] as const)('preserves %s state when editing', async (status) => {
    render(<RoutineEditor config={config} routine={{ ...paused, status }} onSaved={() => {}} onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Navn'), { target: { value: 'Opdateret' } })
    fireEvent.click(screen.getByRole('button', { name: 'Gem ændringer' }))
    await waitFor(() => expect(updateRoutine).toHaveBeenCalled())
    expect(updateRoutine.mock.calls[0]![2]).toBe(4)
    expect(updateRoutine.mock.calls[0]![3]).not.toHaveProperty('reactivate')
    expect(screen.getByText(new RegExp(`forbliver ${status === 'paused' ? 'pauset' : 'stoppet'}`, 'i'))).toBeVisible()
  })

  it('lets the user choose which routine events reach their inbox', async () => {
    render(<RoutineEditor config={config} routine={paused} onSaved={() => {}} onClose={() => {}} />)
    fireEvent.click(screen.getByLabelText('Kørsel fejlede'))
    fireEvent.click(screen.getByRole('button', { name: 'Gem ændringer' }))
    await waitFor(() => expect(updateRoutine).toHaveBeenCalled())
    expect(updateRoutine.mock.calls[0]![3].inbox_policy.failed).toBe(false)
    expect(updateRoutine.mock.calls[0]![3].inbox_policy.created).toBe(true)
  })

  it('gemmer interval som interval_minutes i schedulerens sprog', async () => {
    render(<RoutineEditor config={config} onSaved={() => {}} onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Navn'), { target: { value: 'Tjek hvert kvarter' } })
    fireEvent.change(screen.getByLabelText('Instruktion'), { target: { value: 'Tjek status' } })
    fireEvent.change(screen.getByLabelText('Udløser'), { target: { value: 'interval' } })
    fireEvent.change(screen.getByLabelText('Udløserværdi'), { target: { value: '15' } })
    fireEvent.click(screen.getByRole('button', { name: 'Gem og aktivér' }))
    await waitFor(() => expect(createRoutine).toHaveBeenCalled())
    expect(createRoutine.mock.calls[0]![1].trigger_config).toEqual({ interval_minutes: 15 })
  })

  it('gemmer tidsplan som time ved HH:MM og cron ved 5-felters plan', async () => {
    const { unmount } = render(<RoutineEditor config={config} onSaved={() => {}} onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Navn'), { target: { value: 'Morgen' } })
    fireEvent.change(screen.getByLabelText('Instruktion'), { target: { value: 'Brief' } })
    fireEvent.change(screen.getByLabelText('Udløser'), { target: { value: 'schedule' } })
    fireEvent.change(screen.getByLabelText('Udløserværdi'), { target: { value: '07:00' } })
    fireEvent.click(screen.getByRole('button', { name: 'Gem og aktivér' }))
    await waitFor(() => expect(createRoutine).toHaveBeenCalledTimes(1))
    expect(createRoutine.mock.calls[0]![1].trigger_config).toEqual({ time: '07:00' })
    unmount()

    render(<RoutineEditor config={config} onSaved={() => {}} onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Navn'), { target: { value: 'Mandag' } })
    fireEvent.change(screen.getByLabelText('Instruktion'), { target: { value: 'Opskrifter' } })
    fireEvent.change(screen.getByLabelText('Udløser'), { target: { value: 'schedule' } })
    fireEvent.change(screen.getByLabelText('Udløserværdi'), { target: { value: '0 7 * * 1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Gem og aktivér' }))
    await waitFor(() => expect(createRoutine).toHaveBeenCalledTimes(2))
    expect(createRoutine.mock.calls[1]![1].trigger_config).toEqual({ cron: '0 7 * * 1' })
  })

  it('indlæser eksisterende interval_minutes og ugentlig time+weekday uden at tømme dem', async () => {
    const intervalRoutine: Routine = {
      ...paused, trigger_kind: 'interval', trigger_config: { interval_minutes: 1440 },
    }
    const { unmount } = render(<RoutineEditor config={config} routine={intervalRoutine} onSaved={() => {}} onClose={() => {}} />)
    expect(screen.getByLabelText('Udløserværdi')).toHaveValue('1440')
    fireEvent.click(screen.getByRole('button', { name: 'Gem ændringer' }))
    await waitFor(() => expect(updateRoutine).toHaveBeenCalledTimes(1))
    expect(updateRoutine.mock.calls[0]![3].trigger_config).toEqual({ interval_minutes: 1440 })
    unmount()

    const weeklyRoutine: Routine = {
      ...paused, trigger_kind: 'schedule', trigger_config: { time: '07:00', weekday: 'monday' },
    }
    render(<RoutineEditor config={config} routine={weeklyRoutine} onSaved={() => {}} onClose={() => {}} />)
    expect(screen.getByLabelText('Udløserværdi')).toHaveValue('0 7 * * 1')
    fireEvent.click(screen.getByRole('button', { name: 'Gem ændringer' }))
    await waitFor(() => expect(updateRoutine).toHaveBeenCalledTimes(2))
    expect(updateRoutine.mock.calls[1]![3].trigger_config).toEqual({ cron: '0 7 * * 1' })
  })

  it('afviser ugyldig tidsplan før gem', async () => {
    render(<RoutineEditor config={config} onSaved={() => {}} onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Navn'), { target: { value: 'Fejl' } })
    fireEvent.change(screen.getByLabelText('Instruktion'), { target: { value: 'Test' } })
    fireEvent.change(screen.getByLabelText('Udløser'), { target: { value: 'schedule' } })
    fireEvent.change(screen.getByLabelText('Udløserværdi'), { target: { value: 'snart' } })
    fireEvent.click(screen.getByRole('button', { name: 'Gem og aktivér' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/Ugyldig tidsplan/i)
    expect(createRoutine).not.toHaveBeenCalled()
  })
})
