import { NativeModules, Platform } from 'react-native'
import type { ApiConfig } from './types'

/** Tickets are created before auth scope is released; old native builds remain unavailable. */
export async function beginProtectedScope(): Promise<number | null> {
  const native = NativeModules.ProtectedMediaTransport
  if (Platform.OS !== 'android' || typeof native?.beginScopeTransition !== 'function') return null
  const ticket: unknown = await native.beginScopeTransition()
  if (typeof ticket !== 'number' || !Number.isSafeInteger(ticket) || ticket <= 0) throw new Error('Beskyttet scope er ikke tilgængeligt')
  return ticket
}

export async function activateProtectedScope(ticket: number | null, config: ApiConfig): Promise<void> {
  if (ticket === null) return
  const native = NativeModules.ProtectedMediaTransport
  if (typeof native?.activateScope !== 'function' || !config.authToken) throw new Error('Beskyttet scope er ikke tilgængeligt')
  await native.activateScope(ticket, config.apiBaseUrl, config.authToken)
}
