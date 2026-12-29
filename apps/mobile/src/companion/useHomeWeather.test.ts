import * as Store from 'expo-secure-store'
jest.mock('expo-secure-store', () => ({ getItemAsync: jest.fn(), setItemAsync: jest.fn(async () => {}), deleteItemAsync: jest.fn(async () => {}) }))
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

it('viser lokalt dagslys, vind og nedbørsrisiko på tværs af midnat', () => {
  const reading = readForecast({ city: 'Svendborg', temp_c: 6, wind_ms: 0, humidity_pct: 91,
    time: '2026-12-29T21:40', sunrise: '2026-12-29T08:42', sunset: '2026-12-29T15:52',
    hourly: [{time: '2026-12-30T00:00', temp_c: 6, chance_pct: 0}, {time: '2026-12-30T09:00', temp_c: 5, chance_pct: 80}],
  }, 0)
  expect(reading).toMatchObject({ night: true, wind: 0, humidity: 91,
    hours: [{night: true, chance: 0}, {night: false, chance: 80}] })
})

it('viser kun en frisk måling fra den valgte by og sletter den ved fravalg', async () => {
  const config = { apiBaseUrl: 'https://example.org', authToken: 'test', localUserId: 'owner' }
  const sample = (age: number) => JSON.stringify({
    city: 'Svendborg', at: Date.now() - age, result: { city: 'Svendborg', temp_c: 6 },
  })
  jest.mocked(Store.getItemAsync).mockResolvedValueOnce(sample(120000)).mockResolvedValueOnce(sample(120000)).mockResolvedValueOnce(sample(3600000))
  const hook = await renderHook((city: string) => useHomeWeather(config, city, false, 'test.user'), { initialProps: 'Svendborg' })
  await waitFor(() => expect(hook.result.current.data?.now).toBe(6))
  await hook.rerender('Aalborg')
  expect(hook.result.current.data).toBeUndefined()
  await hook.rerender('')
  expect(Store.deleteItemAsync).toHaveBeenCalledWith('test.user.weather')
  await hook.rerender('Svendborg')
  expect(hook.result.current.data).toBeUndefined()
  await hook.unmount()
})
