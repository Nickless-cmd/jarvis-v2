import { act, renderHook, waitFor } from '@testing-library/react-native'
import { AppState } from 'react-native'
import { readForecast, useHomeWeather } from './useHomeWeather'
import { apiFetch } from '../lib/apiClient'

jest.mock('../lib/apiClient', () => ({ apiFetch: jest.fn() }))

it('bevarer nul grader og accepterer kun gyldige prognosepunkter', () => {
  const reading = readForecast({ city: 'Århus, DK', temp_c: 0, hourly: [
    { time: '2026-12-29T21:00', temp_c: -1 }, { time: 'ukendt', temp_c: 3 },
  ] }, 10)
  expect(reading).toMatchObject({ now: 0, city: 'Århus', hours: [{ time: '21', value: -1 }] })
  expect(() => readForecast({city: 'Århus'}, 10)).toThrow()
})

it('henter kun valgt by og afviser et forsinket svar efter byskift', async () => {
  const before = AppState.currentState
  AppState.currentState = 'active'
  const config = { apiBaseUrl: 'https://example.org', authToken: 'test' }
  const fetch = jest.mocked(apiFetch)
  let finish!: (x: unknown) => void
  fetch.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  fetch.mockResolvedValueOnce({ city: 'Odense', temp_c: 6 })
  const hook = await renderHook((city: string) => useHomeWeather(config, city, true), { initialProps: '' })
  try {
    expect(fetch).not.toHaveBeenCalled()
    await hook.rerender('Aalborg')
    expect(fetch).toHaveBeenCalledWith(config, '/companion/weather', {method: 'POST', body: { city: 'Aalborg' }})
    await hook.rerender('Odense')
    await waitFor(() => expect(hook.result.current.data?.city).toBe('Odense'))
    await act(async () => finish({ city: 'Aalborg', temp_c: 4 }))
    expect(hook.result.current.data?.city).toBe('Odense')
    await hook.rerender('')
    expect(hook.result.current.data).toBeUndefined()
  } finally {
    await hook.unmount()
    AppState.currentState = before
  }
})
