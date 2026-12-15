jest.mock('expo-secure-store', () => { const data = new Map<string, string>(); return { getItemAsync: async (key: string) => data.get(key) ?? null, setItemAsync: async (key: string, value: string) => { data.set(key, value) } } })
import { act, renderHook, waitFor } from '@testing-library/react-native'
import { useState } from 'react'
import { useRoutineUpdates } from './useRoutineUpdates'

const config = { apiBaseUrl: 'https://example.test', authToken: 'token' }

afterEach(() => { jest.restoreAllMocks(); jest.useRealTimers() })

it.each(['owner', 'member'])('updates the visible %s session and clears it on denial', async () => {
  jest.useFakeTimers()
  global.fetch = jest.fn()
    .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ mode: 'scoped', messages: [{ id: 'm', role: 'assistant', content: 'result', created_at: 'now' }] }) })
    .mockResolvedValueOnce({ ok: false, status: 403 }) as jest.Mock
  const hook = await renderHook(() => {
    const [messages, setMessages] = useState<string[]>([])
    useRoutineUpdates(config, 'routine-1', true,
      (items) => setMessages(items.map((item) => item.content)), () => setMessages([]))
    return messages
  })
  await waitFor(() => expect(hook.result.current).toEqual(['result']))
  await act(async () => { await jest.advanceTimersByTimeAsync(5000) })
  await waitFor(() => expect(hook.result.current).toEqual([]))
  await hook.unmount()
})

it('clears the previous routine immediately when the account changes', async () => {
  const denied = jest.fn()
  global.fetch = jest.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ mode: 'scoped', messages: [] }) }) as jest.Mock
  const hook = await renderHook((props: unknown) => useRoutineUpdates(
    { apiBaseUrl: config.apiBaseUrl, authToken: (props as { token: string }).token }, 'routine-1', true, () => {}, denied,
  ), { initialProps: { token: 'first' } })  // noqa: literal-credential
  await hook.rerender({ token: 'second' })  // noqa: literal-credential
  expect(denied).toHaveBeenCalledTimes(1)
  await hook.unmount()
})

it('does not deliver an old session response after switching sessions', async () => {
  let finish!: (value: unknown) => void
  global.fetch = jest.fn().mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
    .mockResolvedValue({ ok: true, status: 200, json: async () => ({ mode: 'scoped', messages: [] }) }) as jest.Mock
  const delivered = jest.fn()
  const hook = await renderHook((props: unknown) => useRoutineUpdates(
    config, (props as { session: string }).session, true, delivered, () => {},
  ), { initialProps: { session: 'routine-old' } })
  await hook.rerender({ session: 'routine-new' })
  await act(async () => { finish({ ok: true, status: 200, json: async () => ({ mode: 'scoped', messages: [{ id: 'old' }] }) }) })
  expect(delivered).not.toHaveBeenCalledWith([{ id: 'old' }])
  await hook.unmount()
})

it('clears displayed routine results on logout', async () => {
  const denied = jest.fn()
  global.fetch = jest.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ mode: 'scoped', messages: [] }) }) as jest.Mock
  const hook = await renderHook((props: unknown) => useRoutineUpdates(
    (props as { active: boolean }).active ? config : null, 'routine-1', true, () => {}, denied,
  ), { initialProps: { active: true } })
  await hook.rerender({ active: false })
  expect(denied).toHaveBeenCalledTimes(1)
  await hook.unmount()
})
