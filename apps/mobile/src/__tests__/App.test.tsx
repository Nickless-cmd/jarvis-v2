import React from 'react'
import { render, waitFor } from '@testing-library/react-native'
import App from '../App'

let mockAuthState: {
  config: { apiBaseUrl: string; authToken: string } | null
  loading: boolean
} = {
  config: null,
  loading: false
}

let mockProviderInstance = 0

jest.mock('react-native-safe-area-context', () => {
  const ReactLib = jest.requireActual('react')
  return {
    SafeAreaProvider: ({ children }: { children: React.ReactNode }) =>
      ReactLib.createElement(ReactLib.Fragment, null, children),
    SafeAreaView: ({ children }: { children: React.ReactNode }) =>
      ReactLib.createElement(ReactLib.Fragment, null, children),
    useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
    initialWindowMetrics: null
  }
})

jest.mock('../screens/LoginScreen', () => ({
  LoginScreen: () => {
    const ReactLib = jest.requireActual('react')
    const { Text } = jest.requireActual('react-native')
    return ReactLib.createElement(Text, null, 'Login screen')
  }
}))

jest.mock('../state/AuthContext', () => {
  const ReactLib = jest.requireActual('react')

  return {
    AuthProvider: ({ children }: { children: React.ReactNode }) =>
      ReactLib.createElement(ReactLib.Fragment, null, children),
    useAuth: () => mockAuthState,
    useAuthOptional: () => ({ config: mockAuthState.config ?? null })
  }
})

jest.mock('../state/SessionContext', () => {
  const ReactLib = jest.requireActual('react')
  const { Text } = jest.requireActual('react-native')

  return {
    SessionProvider: ({ children }: { children: React.ReactNode }) => {
      const [instance] = ReactLib.useState(() => {
        mockProviderInstance += 1
        return mockProviderInstance
      })

      return ReactLib.createElement(
        ReactLib.Fragment,
        null,
        ReactLib.createElement(Text, null, `session-provider-${instance}`),
        children
      )
    },
    useSessions: () => ({
      appendLocalMessage: jest.fn()
    })
  }
})

jest.mock('../state/StreamContext', () => {
  const ReactLib = jest.requireActual('react')
  const { Text } = jest.requireActual('react-native')

  return {
    StreamProvider: ({ children }: { children: React.ReactNode }) =>
      ReactLib.createElement(
        ReactLib.Fragment,
        null,
        ReactLib.createElement(Text, null, 'stream-provider'),
        children
      ),
    useStream: () => ({
      state: {
        status: 'idle',
        blocks: [],
        activeRunId: null,
        workingStep: null,
        workingSince: null
      },
      approval: null,
      lastError: null,
      reconnecting: false,
      send: jest.fn(),
      stop: jest.fn(),
      approve: jest.fn(),
      deny: jest.fn(),
      clearError: jest.fn(),
      follow: jest.fn(),
      stopFollow: jest.fn()
    })
  }
})

jest.mock('../screens/ChatScreen', () => ({
  ChatScreen: () => {
    const ReactLib = jest.requireActual('react')
    const { Text } = jest.requireActual('react-native')
    return ReactLib.createElement(Text, null, 'Chat screen')
  }
}))

beforeEach(() => {
  mockAuthState = {
    config: null,
    loading: false
  }
  mockProviderInstance = 0
})

it('does not mount session state while signed out', async () => {
  const screen = await render(<App />)

  expect(screen.getByText('Login screen')).toBeTruthy()
  expect(screen.queryByText('session-provider-1')).toBeNull()
})

it('remounts session state when the auth token changes', async () => {
  mockAuthState = {
    config: {
      apiBaseUrl: 'https://api.srvlab.dk/',
      authToken: 'token-a'
    },
    loading: false
  }

  const screen = await render(<App />)

  expect(screen.getByText('session-provider-1')).toBeTruthy()

  mockAuthState = {
    config: {
      apiBaseUrl: 'https://api.srvlab.dk/',
      authToken: 'token-b'
    },
    loading: false
  }

  screen.rerender(<App />)

  await waitFor(() => expect(screen.queryByText('session-provider-1')).toBeNull())
  expect(screen.getByText('session-provider-2')).toBeTruthy()
})

it('remounts session state when the api base url changes', async () => {
  mockAuthState = {
    config: {
      apiBaseUrl: 'https://api-a.srvlab.dk/',
      authToken: 'token-a'
    },
    loading: false
  }

  const screen = await render(<App />)

  expect(screen.getByText('session-provider-1')).toBeTruthy()

  mockAuthState = {
    config: {
      apiBaseUrl: 'https://api-b.srvlab.dk/',
      authToken: 'token-a'
    },
    loading: false
  }

  screen.rerender(<App />)

  await waitFor(() => expect(screen.queryByText('session-provider-1')).toBeNull())
  expect(screen.getByText('session-provider-2')).toBeTruthy()
})

it('shows login again when the user signs out', async () => {
  mockAuthState = {
    config: {
      apiBaseUrl: 'https://api.srvlab.dk/',
      authToken: 'token-a'
    },
    loading: false
  }

  const screen = await render(<App />)

  expect(screen.getByText('session-provider-1')).toBeTruthy()

  mockAuthState = {
    config: null,
    loading: false
  }

  screen.rerender(<App />)

  await waitFor(() => expect(screen.queryByText('session-provider-1')).toBeNull())
  expect(screen.getByText('Login screen')).toBeTruthy()
})

// Broen er en NETVÆRKSFORBINDELSE, ikke session-state. Testene her måler
// hvilken session-provider der monteres — ikke om en socket kan åbnes.
// Uden denne mock startede den ægte `startBro`, som falder tilbage på den
// globale `WebSocket`. Den findes i Node 22 men IKKE i Node 20, som CI kører,
// så tre tests var grønne lokalt og røde i CI (målt 25/10-2026).
jest.mock('../lib/broOpstart', () => ({
  startBro: jest.fn(() => () => undefined),
  klientId: jest.fn(async () => 'test-klient'),
}))
