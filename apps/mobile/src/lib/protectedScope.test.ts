import { NativeModules, Platform } from 'react-native'
import { activateProtectedScope, beginProtectedScope } from './protectedScope'

it('passes the issued one-shot ticket and scope to the native bridge', async () => {
  jest.replaceProperty(Platform, 'OS', 'android')
  const beginScopeTransition = jest.fn().mockResolvedValue(17)
  const activateScope = jest.fn().mockResolvedValue(undefined)
  NativeModules.ProtectedMediaTransport = { beginScopeTransition, activateScope }
  const ticket = await beginProtectedScope()
  await activateProtectedScope(ticket, { apiBaseUrl: 'https://api.example/', authToken: 'fixture' })  // noqa: literal-credential
  expect(activateScope).toHaveBeenCalledWith(17, 'https://api.example/', 'fixture')
})

it('rejects invalid tickets and leaves old native builds unavailable', async () => {
  jest.replaceProperty(Platform, 'OS', 'android')
  const beginScopeTransition = jest.fn().mockResolvedValue(0)
  NativeModules.ProtectedMediaTransport = { beginScopeTransition }
  await expect(beginProtectedScope()).rejects.toThrow()
  NativeModules.ProtectedMediaTransport = undefined
  await expect(beginProtectedScope()).resolves.toBeNull()
})
