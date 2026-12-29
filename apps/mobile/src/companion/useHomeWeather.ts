import * as Store from 'expo-secure-store'
import { useEffect, useRef, useState } from 'react'
import { AppState } from 'react-native'
import { apiFetch } from '../lib/apiClient'
import type { ApiConfig } from '../lib/types'
import type { Forecast } from './weather'

type Reading = { temp_c?: number; description?: string; time?: string; chance_pct?: number }
type Response = Reading & { sunrise?: string; sunset?: string; humidity_pct?: number; wind_ms?: number; city?: string; feels_like_c?: number; hourly?: Reading[] }

export function readForecast(data: Response, at: number): Forecast {
  const city = typeof data?.city === 'string' && data.city.split(',')[0]?.trim()
  if (!city || typeof data.temp_c !== 'number' || !Number.isFinite(data.temp_c)) {
    throw new Error('Ugyldig vejrudsigt')
  }
  // The provider returns local clock times for the requested city, which
  // can be several time zones away from this phone.
  const clock = (s?: string) => typeof s === 'string' ? s.match(/[T ]((?:[01]\d|2[0-3]):[0-5]\d)/)?.[1] : undefined
  const sunrise = clock(data.sunrise)
  const sunset = clock(data.sunset)
  const night = (at?: string) => {
    const time = clock(at)
    return time && sunrise && sunset ? time < sunrise || time >= sunset : undefined
  }
  return {
    night: night(data.time),
    humidity: Number.isFinite(data.humidity_pct) ? data.humidity_pct : undefined,
    wind: Number.isFinite(data.wind_ms) ? data.wind_ms : undefined,
    at, city, now: data.temp_c,
    description: typeof data.description === 'string' ? data.description : '',
    feels: Number.isFinite(data.feels_like_c) ? data.feels_like_c : undefined,
    hours: (Array.isArray(data.hourly) ? data.hourly : []).slice(0, 4).flatMap(row => {
      const hour = typeof row?.time === 'string' && row.time.match(/[T ]([01]\d|2[0-3]):/)
      if (!hour || !Number.isFinite(row.temp_c)) return []
      return [{ night: night(row.time), chance: Number.isFinite(row.chance_pct) ? row.chance_pct : undefined,
        time: hour[1]!, value: row.temp_c!, description: String(row.description ?? '') }]
    }),
  }
}

// Only refresh a city explicitly enabled for the home screen. Never use GPS,
// a city inferred from a message, or the previous login's response.
export function useHomeWeather(config: ApiConfig | null, city: string, visible: boolean, storage = '') {
  const [reading, set] = useState<{ config: ApiConfig; city: string; data?: Forecast; failed?: boolean }>()
  const lastSuccess = useRef<{ config: ApiConfig; city: string; at: number } | null>(null)
  const [retry, refresh] = useState(0)
  const [now, tick] = useState(Date.now)
  const key = storage && config?.localUserId ? storage + '.weather' : ''
  useEffect(() => {
    if (!key || !config) return
    if (!city) { void Store.deleteItemAsync(key).catch(() => undefined); return }
    let alive = true
    void Store.getItemAsync(key).then(raw => {
      if (!raw || !alive) return
      const cached = JSON.parse(raw)
      const age = Date.now() - cached.at
      if (cached.city !== city || !Number.isFinite(cached.at) || age < 0 || age >= 3600000) return
      const data = readForecast(cached.result, cached.at)
      set(prev => prev?.config === config && prev.city === city && prev.data ? prev : { config, city, data })
    }).catch(() => undefined)
    return () => { alive = false }
  }, [key, config, city])
  useEffect(() => {
    if (!config || !city) { set(undefined); lastSuccess.current = null; return }
    if (!visible) return
    let alive = true
    let pending = false
    const previous = lastSuccess.current
    let last = previous?.config === config && previous.city === city ? previous.at : 0
    const update = () => {
      const time = Date.now()
      tick(time)
      if (pending || time - last < 900000 || AppState.currentState !== 'active') return
      last = time
      pending = true
      void apiFetch<Response>(config, '/companion/weather', { method: 'POST', body: { city } })
        .then(result => {
          if (!alive) return
          const data = readForecast(result, Date.now())
          lastSuccess.current = { config, city, at: data.at }
          set({ config, city, data })
          if (key) void Store.setItemAsync(key, JSON.stringify({ city, at: data.at, result })).catch(() => undefined)
        })
        .catch(() => {
          last = Date.now() - 780000 // retry after two minutes on a transient error
          if (alive) set(prev => ({ config, city, failed: true,
            data: prev?.config === config && prev.city === city ? prev.data : undefined }))
        })
        .finally(() => { pending = false })
    }
    update()
    const timer = setInterval(update, 60000)
    const sub = AppState.addEventListener('change', state => { if (state === 'active') update() })
    return () => { alive = false; clearInterval(timer); sub.remove() }
  }, [config, city, visible, retry, key])
  const current = reading && reading.config === config && reading.city === city ? reading : undefined
  return {
    data: current?.data && now - current.data.at < 3600000 ? current.data : undefined,
    failed: current?.failed,
    retry: () => { lastSuccess.current = null; refresh(n => n + 1) },
  }
}
