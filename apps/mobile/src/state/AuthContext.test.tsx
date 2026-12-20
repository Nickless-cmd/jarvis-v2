import { act, render, waitFor } from '@testing-library/react-native'
import { Text } from 'react-native'
import { AuthProvider, useAuth } from './AuthContext'
import { registerLiveSubscription, activeLiveSubscriptionCount } from '../lib/liveSubscriptions'

const mockLoadAuthConfig = jest.fn()
const mockSaveAuthConfig = jest.fn()
const mockClearAuthConfig = jest.fn()
const mockRydMedier = jest.fn(async (): Promise<void> => undefined)
const mockBeginScope = jest.fn(async () => 1)
const mockActivateScope = jest.fn(async (_ticket: number | null, _config: unknown) => undefined)

jest.mock('../lib/protectedScope', () => ({ beginProtectedScope: () => mockBeginScope(), activateProtectedScope: (ticket: number | null, config: unknown) => mockActivateScope(ticket, config) }))

jest.mock('../lib/protectedMediaCache', () => ({ rydBeskyttedeMedier: () => mockRydMedier() }))
jest.mock('../lib/nativePasteDisk', () => ({ purgeNativePastes: jest.fn(async () => undefined) }))

jest.mock('../lib/authStore', () => ({
  loadAuthConfig: () => mockLoadAuthConfig(),
  saveAuthConfig: (config: unknown) => mockSaveAuthConfig(config),
  clearAuthConfig: () => mockClearAuthConfig(),
  normalizeApiBaseUrl: (value: string) => {
    const trimmed = value.trim() || 'https://api.srvlab.dk/'
    return trimmed.endsWith('/') ? trimmed : `${trimmed}/`
  }
}))

function Probe() {
  const { config, loading, signInWithToken, signOut } = useAuth()

  return (
    <>
      <Text>{loading ? 'loading' : 'ready'}</Text>
      <Text>{config ? `${config.apiBaseUrl}|${config.authToken}` : 'none'}</Text>
      <Text
        onPress={async () => {
          try {
            await signInWithToken('', 'token')
          } catch (error) {
            ;(globalThis as typeof globalThis & { __lastSignInError?: string }).__lastSignInError =
              error instanceof Error ? error.message : String(error)
          }
        }}
      >
        sign-in
      </Text>
      <Text onPress={() => void signOut()}>sign-out</Text>
    </>
  )
}

beforeEach(() => {
  mockLoadAuthConfig.mockReset()
  mockSaveAuthConfig.mockReset()
  mockClearAuthConfig.mockReset()
  mockRydMedier.mockClear()
  mockBeginScope.mockClear()
  mockActivateScope.mockClear()
  delete (globalThis as typeof globalThis & { __lastSignInError?: string }).__lastSignInError
  global.fetch = jest.fn()
})

it('loads stored config on mount', async () => {
  mockLoadAuthConfig.mockResolvedValueOnce({
    apiBaseUrl: 'https://api.srvlab.dk/',
    authToken: 'token'
  })

  const screen = await render(
    <AuthProvider>
      <Probe />
    </AuthProvider>
  )

  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  expect(screen.getByText('https://api.srvlab.dk/|token')).toBeTruthy()
})

it('signs in and signs out through the auth store', async () => {
  mockLoadAuthConfig
    .mockResolvedValueOnce(null)
    .mockResolvedValueOnce({
      apiBaseUrl: 'https://api.srvlab.dk/',
      authToken: 'token'
    })
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: true, json: async () => ({ user_id: 'owner', canonical_user_id: 'canonical-owner' })
  })
  mockSaveAuthConfig.mockResolvedValue(undefined)
  mockClearAuthConfig.mockResolvedValue(undefined)

  const screen = await render(
    <AuthProvider>
      <Probe />
    </AuthProvider>
  )

  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())

  await act(async () => {
    await screen.getByText('sign-in').props.onPress()
  })

  await waitFor(() => expect(screen.getByText('https://api.srvlab.dk/|token')).toBeTruthy())
  expect(mockSaveAuthConfig).toHaveBeenCalledWith({
    apiBaseUrl: 'https://api.srvlab.dk/',
    authToken: 'token',
    localUserId: 'canonical-owner'
  })

  await act(async () => {
    await screen.getByText('sign-out').props.onPress()
  })

  await waitFor(() => expect(screen.getByText('none')).toBeTruthy())
  expect(mockClearAuthConfig).toHaveBeenCalled()
  expect(mockRydMedier).toHaveBeenCalledTimes(1)
})

it('purges protected media before switching accounts', async () => {
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'old-owner' })
    .mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token', localUserId: 'new-owner' })
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => ({ user_id: 'new-owner' }) })
  mockSaveAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  await act(async () => { await screen.getByText('sign-in').props.onPress() })
  expect(mockRydMedier).toHaveBeenCalledTimes(1)
  expect(mockRydMedier.mock.invocationCallOrder[0]).toBeLessThan(mockSaveAuthConfig.mock.invocationCallOrder[0]!)
})

it('boots unauthenticated when stored auth config is malformed', async () => {
  mockLoadAuthConfig.mockResolvedValueOnce(null)

  const screen = await render(
    <AuthProvider>
      <Probe />
    </AuthProvider>
  )

  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  expect(screen.getByText('none')).toBeTruthy()
})

it('rejects invalid tokens without persisting config', async () => {
  mockLoadAuthConfig.mockResolvedValueOnce(null)
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: false,
    status: 401
  })

  const screen = await render(
    <AuthProvider>
      <Probe />
    </AuthProvider>
  )

  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())

  await act(async () => {
    await screen.getByText('sign-in').props.onPress()
  })

  await waitFor(() =>
    expect(
      (globalThis as typeof globalThis & { __lastSignInError?: string }).__lastSignInError
    ).toBeTruthy()
  )
  expect(global.fetch).toHaveBeenCalledWith('https://api.srvlab.dk/api/whoami', {
    method: 'GET',
    headers: {
      Authorization: 'Bearer token'
    }
  })
  expect(mockSaveAuthConfig).not.toHaveBeenCalled()
  expect(
    (globalThis as typeof globalThis & { __lastSignInError?: string }).__lastSignInError
  ).toBe('Token blev afvist af Jarvis API')
  expect(screen.getByText('none')).toBeTruthy()
})

it('invalidates protected media when a credential changes for the same owner', async () => {
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'owner' })
    .mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => ({ user_id: 'owner' }) })
  mockSaveAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  await act(async () => { await screen.getByText('sign-in').props.onPress() })
  expect(mockRydMedier).toHaveBeenCalledTimes(1)
  expect(mockRydMedier.mock.invocationCallOrder[0]).toBeLessThan(mockSaveAuthConfig.mock.invocationCallOrder[0]!)
})

it('invalidates protected media before saving a renewed bearer in the foreground', async () => {
  const { AppState } = require('react-native')
  let notify!: (value: string) => void
  const listener = jest.spyOn(AppState, 'addEventListener').mockImplementation((...args: unknown[]) => {
    notify = args[1] as (v: string) => void
    return { remove: jest.fn() }
  })
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValueOnce({ ok: false }).mockResolvedValueOnce({ ok: true, json: async () => ({ token: 'renewed' }) })  // noqa: literal-credential
  mockSaveAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  await act(async () => { notify('active'); await Promise.resolve(); await Promise.resolve() })
  await waitFor(() => expect(screen.getByText('https://api.srvlab.dk/|renewed')).toBeTruthy())
  expect(mockRydMedier).toHaveBeenCalledTimes(1)
  expect(mockRydMedier.mock.invocationCallOrder[0]).toBeLessThan(mockSaveAuthConfig.mock.invocationCallOrder[0]!)
  listener.mockRestore()
})

it('does not save or restore a renewed credential after logout', async () => {
  const { AppState } = require('react-native')
  let notify!: (value: string) => void
  const listener = jest.spyOn(AppState, 'addEventListener').mockImplementation((...args: unknown[]) => {
    notify = args[1] as (v: string) => void
    return { remove: jest.fn() }
  })
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'owner' })
  let release!: (value: unknown) => void
  ;(global.fetch as jest.Mock).mockResolvedValueOnce({ ok: false }).mockImplementationOnce(() => new Promise((resolve) => { release = resolve }))
  mockSaveAuthConfig.mockResolvedValue(undefined)
  mockClearAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  await act(async () => { notify('active'); await Promise.resolve() })
  await act(async () => { await screen.getByText('sign-out').props.onPress() })
  await act(async () => { release({ ok: true, json: async () => ({ token: 'late' }) }); await Promise.resolve() })  // noqa: literal-credential
  expect(screen.getByText('none')).toBeTruthy()
  expect(mockSaveAuthConfig).not.toHaveBeenCalled()
  listener.mockRestore()
})

it('does not restore an earlier pending sign-in after logout', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'owner' })
    .mockResolvedValue({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token', localUserId: 'owner' })
  let release!: (v: unknown) => void
  ;(global.fetch as jest.Mock).mockResolvedValueOnce({ ok: false }).mockImplementationOnce(() => new Promise((resolve) => { release = resolve }))
  mockSaveAuthConfig.mockResolvedValue(undefined)
  mockClearAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  let pending!: Promise<void>
  await act(async () => { pending = screen.getByText('sign-in').props.onPress(); await Promise.resolve() })
  await act(async () => { await screen.getByText('sign-out').props.onPress() })
  await act(async () => { release({ ok: true, json: async () => ({ user_id: 'owner' }) }); await pending })
  expect(screen.getByText('none')).toBeTruthy()
  expect(mockSaveAuthConfig).not.toHaveBeenCalled()
  listener.mockRestore()
})

it('serializes a pending credential save before logout clears the store', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  mockLoadAuthConfig.mockResolvedValueOnce(null).mockResolvedValue({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => ({ user_id: 'owner' }) })
  let release!: () => void
  let started!: () => void
  const ready = new Promise<void>((resolve) => { started = resolve })
  mockSaveAuthConfig.mockImplementation(() => new Promise<void>((resolve) => { started(); release = resolve }))
  mockClearAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  let pending!: Promise<void>
  await act(async () => { pending = screen.getByText('sign-in').props.onPress(); await ready })
  let logout!: Promise<void>
  await act(async () => { logout = screen.getByText('sign-out').props.onPress(); await Promise.resolve() })
  expect(mockClearAuthConfig).not.toHaveBeenCalled()
  await act(async () => { release(); await Promise.all([pending, logout]) })
  expect(mockClearAuthConfig).toHaveBeenCalledTimes(1)
  expect(screen.getByText('none')).toBeTruthy()
  listener.mockRestore()
})

it('serializes an in-flight renewal save before logout clears the store', async () => {
  const { AppState } = require('react-native')
  let notify!: (value: string) => void
  const listener = jest.spyOn(AppState, 'addEventListener').mockImplementation((...args: unknown[]) => {
    notify = args[1] as (v: string) => void; return { remove: jest.fn() }
  })
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValueOnce({ ok: false }).mockResolvedValueOnce({ ok: true, json: async () => ({ token: 'renewed' }) })  // noqa: literal-credential
  let release!: () => void
  let started!: () => void
  const ready = new Promise<void>((resolve) => { started = resolve })
  mockSaveAuthConfig.mockImplementation(() => new Promise<void>((resolve) => { started(); release = resolve }))
  mockClearAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  await act(async () => { notify('active'); await ready })
  let logout!: Promise<void>
  await act(async () => { logout = screen.getByText('sign-out').props.onPress(); await Promise.resolve() })
  expect(mockClearAuthConfig).not.toHaveBeenCalled()
  await act(async () => { release(); await logout })
  expect(mockClearAuthConfig).toHaveBeenCalledTimes(1)
  expect(screen.getByText('none')).toBeTruthy()
  listener.mockRestore()
})

it('does not restore a saved account when startup finishes after logout', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  let release!: (value: unknown) => void
  mockLoadAuthConfig.mockImplementationOnce(() => new Promise((resolve) => { release = resolve }))
  mockClearAuthConfig.mockResolvedValue(undefined)
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: false })
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await act(async () => { await screen.getByText('sign-out').props.onPress() })
  await act(async () => { release({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'owner' }); await Promise.resolve(); await Promise.resolve() })
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  expect(screen.getByText('none')).toBeTruthy()
  listener.mockRestore()
})


it('activates native scope only after validated sign-in is persisted', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  mockLoadAuthConfig.mockResolvedValueOnce(null).mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => ({ user_id: 'owner' }) })
  mockSaveAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  await act(async () => { await screen.getByText('sign-in').props.onPress() })
  expect(mockBeginScope).toHaveBeenCalled()
  expect(mockActivateScope).toHaveBeenCalledWith(1, expect.objectContaining({ authToken: 'token', localUserId: 'owner' }))
  expect(mockActivateScope.mock.invocationCallOrder[0]).toBeGreaterThan(mockSaveAuthConfig.mock.invocationCallOrder[0]!)
  listener.mockRestore()
})

it('does not activate a sign-in ticket delivered after logout', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  mockLoadAuthConfig.mockResolvedValueOnce(null)
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => ({ user_id: 'owner' }) })
  let release!: (ticket: number) => void
  let started!: () => void
  const ready = new Promise<void>((resolve) => { started = resolve })
  mockBeginScope.mockImplementationOnce(() => new Promise<number>((resolve) => { started(); release = resolve }))
  mockClearAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  let pending!: Promise<void>
  await act(async () => { pending = screen.getByText('sign-in').props.onPress(); await ready })
  await act(async () => { await screen.getByText('sign-out').props.onPress() })
  await act(async () => { release(3); await pending })
  expect(mockActivateScope).not.toHaveBeenCalled()
  expect(mockSaveAuthConfig).not.toHaveBeenCalled()
  expect(screen.getByText('none')).toBeTruthy()
  listener.mockRestore()
})

it('binds persisted startup credentials to a native scope before exposing config', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: false })
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  expect(mockBeginScope).toHaveBeenCalledTimes(1)
  expect(mockActivateScope).toHaveBeenCalledWith(1, expect.objectContaining({ authToken: 'old' }))
  expect(screen.getByText('https://api.srvlab.dk/|old')).toBeTruthy()
  listener.mockRestore()
})

it('rebinds native scope to a renewed bearer after persisting it', async () => {
  const { AppState } = require('react-native')
  let notify!: (value: string) => void
  const listener = jest.spyOn(AppState, 'addEventListener').mockImplementation((...args: unknown[]) => {
    notify = args[1] as (v: string) => void; return { remove: jest.fn() }
  })
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValueOnce({ ok: false }).mockResolvedValueOnce({ ok: true, json: async () => ({ token: 'renewed' }) })  // noqa: literal-credential
  mockSaveAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  mockActivateScope.mockClear()
  await act(async () => { notify('active'); await Promise.resolve(); await Promise.resolve() })
  await waitFor(() => expect(screen.getByText('https://api.srvlab.dk/|renewed')).toBeTruthy())
  expect(mockActivateScope).toHaveBeenCalledWith(1, expect.objectContaining({ authToken: 'renewed' }))  // noqa: literal-credential
  expect(mockActivateScope.mock.invocationCallOrder[0]).toBeGreaterThan(mockSaveAuthConfig.mock.invocationCallOrder[0]!)
  listener.mockRestore()
})

it('does not let a slow earlier logout clear a later sign-in', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  mockLoadAuthConfig.mockResolvedValueOnce(null).mockResolvedValue({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => ({ user_id: 'owner' }) })
  let release!: () => void
  let started!: () => void
  const ready = new Promise<void>((resolve) => { started = resolve })
  mockRydMedier.mockImplementationOnce(() => new Promise<void>((resolve) => { started(); release = resolve }))
  mockSaveAuthConfig.mockResolvedValue(undefined)
  mockClearAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  let logout!: Promise<void>
  await act(async () => { logout = screen.getByText('sign-out').props.onPress(); await ready })
  let signIn!: Promise<void>
  await act(async () => { signIn = screen.getByText('sign-in').props.onPress(); await Promise.resolve(); await Promise.resolve() })
  expect(mockSaveAuthConfig).not.toHaveBeenCalled()
  await act(async () => { release(); await Promise.all([logout, signIn]) })
  expect(screen.getByText('https://api.srvlab.dk/|token')).toBeTruthy()
  expect(mockClearAuthConfig.mock.invocationCallOrder[0]).toBeLessThan(mockSaveAuthConfig.mock.invocationCallOrder[0]!)
  listener.mockRestore()
})

it('does not activate a startup ticket delivered after logout', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: false })
  let release!: (ticket: number) => void
  let started!: () => void
  const ready = new Promise<void>((resolve) => { started = resolve })
  mockBeginScope.mockImplementationOnce(() => new Promise<number>((resolve) => { started(); release = resolve }))
  mockClearAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await act(async () => { await ready })
  await act(async () => { await screen.getByText('sign-out').props.onPress() })
  await act(async () => { release(3); await Promise.resolve(); await Promise.resolve() })
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  expect(mockActivateScope).not.toHaveBeenCalled()
  expect(screen.getByText('none')).toBeTruthy()
  listener.mockRestore()
})

it('keeps renewed login usable if native scope activation fails after persistence', async () => {
  const { AppState } = require('react-native')
  let notify!: (value: string) => void
  const listener = jest.spyOn(AppState, 'addEventListener').mockImplementation((...args: unknown[]) => {
    notify = args[1] as (v: string) => void; return { remove: jest.fn() }
  })
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'old', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValueOnce({ ok: false }).mockResolvedValueOnce({ ok: true, json: async () => ({ token: 'renewed' }) })  // noqa: literal-credential
  mockSaveAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  mockActivateScope.mockRejectedValueOnce(new Error('native unavailable'))
  await act(async () => { notify('active'); await Promise.resolve(); await Promise.resolve() })
  await waitFor(() => expect(screen.getByText('https://api.srvlab.dk/|renewed')).toBeTruthy())
  listener.mockRestore()
})

it('keeps a validated login usable if native scope activation fails', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  mockLoadAuthConfig.mockResolvedValueOnce(null).mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token', localUserId: 'owner' })
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => ({ user_id: 'owner' }) })
  mockSaveAuthConfig.mockResolvedValue(undefined)
  mockActivateScope.mockRejectedValueOnce(new Error('native unavailable'))
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('ready')).toBeTruthy())
  await act(async () => { await screen.getByText('sign-in').props.onPress() })
  expect(screen.getByText('https://api.srvlab.dk/|token')).toBeTruthy()
  listener.mockRestore()
})

it('signOut aborts every active live subscription (acceptraekke 49)', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  mockLoadAuthConfig.mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token' })
  mockClearAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('https://api.srvlab.dk/|token')).toBeTruthy())
  const abortA = jest.fn()
  const abortB = jest.fn()
  registerLiveSubscription(abortA)
  registerLiveSubscription(abortB)
  await act(async () => { await screen.getByText('sign-out').props.onPress() })
  expect(abortA).toHaveBeenCalledTimes(1)
  expect(abortB).toHaveBeenCalledTimes(1)
  expect(activeLiveSubscriptionCount()).toBe(0)
  listener.mockRestore()
})

it('signInWithToken for a different user aborts active live subscriptions (acceptraekke 49)', async () => {
  const listener = jest.spyOn(require('react-native').AppState, 'addEventListener').mockReturnValue({ remove: jest.fn() })
  mockLoadAuthConfig
    .mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token-a', localUserId: 'user-a' })
    .mockResolvedValueOnce({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token', localUserId: 'user-b' })
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => ({ user_id: 'user-b' }) })
  mockSaveAuthConfig.mockResolvedValue(undefined)
  const screen = await render(<AuthProvider><Probe /></AuthProvider>)
  await waitFor(() => expect(screen.getByText('https://api.srvlab.dk/|token-a')).toBeTruthy())
  const abort = jest.fn()
  registerLiveSubscription(abort)
  await act(async () => { await screen.getByText('sign-in').props.onPress() })
  expect(abort).toHaveBeenCalledTimes(1)
  expect(activeLiveSubscriptionCount()).toBe(0)
  listener.mockRestore()
})
