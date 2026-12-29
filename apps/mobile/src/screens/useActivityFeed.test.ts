import { AppState } from 'react-native'
import { act, renderHook } from '@testing-library/react-native'
import { hentNotifikationer, type Notifikation } from '../lib/apiClient'
import { useActivityFeed } from './useActivityFeed'

jest.mock('../lib/apiClient', () => ({ hentNotifikationer: jest.fn() }))
jest.mock('../lib/companionClient', () => ({ fetchPresence: async () => ({ state: 'unknown' }) }))

const first = { apiBaseUrl: 'https://example.test', localUserId: 'one', authToken: '' }
const second = { ...first, localUserId: 'two' }
const data = (id: string) => ({ antal: 1, poster: [{ id } as Notifikation] })
const feed = jest.mocked(hentNotifikationer)

it('hides the previous headline immediately and ignores late replies after changing profile', async () => {
  let late!: (value: ReturnType<typeof data>) => void
  feed
    .mockResolvedValueOnce(data('one'))
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          late = resolve
        }),
    )
    .mockImplementationOnce(() => new Promise(() => {}))
  const hook = await renderHook((config: typeof first) => useActivityFeed(config), { initialProps: first })
  expect(hook.result.current.notifikationer?.[0]?.id).toBe('one')
  const refresh = hook.result.current.hentNotifikationerNu
  refresh()
  await hook.rerender(second)
  expect(hook.result.current.notifikationer).toBeNull()
  await act(async () => late(data('late')))
  expect(hook.result.current.notifikationer).toBeNull()
  refresh()
  expect(feed).toHaveBeenCalledTimes(3)
  await hook.unmount()
})

it('preserves the latest successful headline when a slower poll finishes', async () => {
  let late!: (value: ReturnType<typeof data>) => void
  feed
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          late = resolve
        }),
    )
    .mockResolvedValueOnce(data('latest'))
  const hook = await renderHook(() => useActivityFeed(first))
  await act(async () => hook.result.current.hentNotifikationerNu())
  await act(async () => late(data('old')))
  expect(hook.result.current.notifikationer?.[0]?.id).toBe('latest')
  await hook.unmount()
})

it('does not queue timer requests while a feed is pending', async () => {
  const before = AppState.currentState
  AppState.currentState = 'active'
  jest.useFakeTimers()
  try {
    feed.mockReset().mockImplementation(() => new Promise(() => {}))
    const hook = await renderHook(() => useActivityFeed(first))
    await act(async () => { jest.advanceTimersByTime(24000) })
    expect(feed).toHaveBeenCalledTimes(1)
    await hook.unmount()
  } finally {
    jest.useRealTimers()
    AppState.currentState = before
  }
})
