import { describe, expect, it } from 'vitest'
import { clearRejectedNativeAuth, mayMigrateLegacyToken, mergeNativeConfig } from './configRecovery'

const current = {
  apiBaseUrl: 'https://api.srvlab.dk', authToken: 'old-token',
  appId: 'installation-1', channelPlugins: [{ id: 'local' }],
}

describe('native login recovery config', () => {
  it('persists an explicit null across restart without importing a legacy token', () => {
    const loggedOut = mergeNativeConfig(current, { authToken: null })
    const reloaded = JSON.parse(JSON.stringify(loggedOut))
    expect(reloaded.authToken).toBeNull()
    expect(mayMigrateLegacyToken(reloaded)).toBe(false)
    expect(mayMigrateLegacyToken({ apiBaseUrl: current.apiBaseUrl })).toBe(true)
    expect(reloaded.appId).toBe(current.appId)
    expect(reloaded.channelPlugins).toEqual(current.channelPlugins)
  })

  it('clears only the rejected credentials and preserves other config', () => {
    const cleared = clearRejectedNativeAuth(current, {
      apiBaseUrl: current.apiBaseUrl, authToken: 'old-token',
    })
    expect(cleared).toEqual({ ...current, authToken: null })
    expect(mergeNativeConfig(current, { authToken: undefined }).authToken).toBe('old-token')
  })

  it('refuses a stale 401 after another login or server switch', () => {
    const newer = { ...current, authToken: 'new-token' }
    expect(clearRejectedNativeAuth(newer, {
      apiBaseUrl: current.apiBaseUrl, authToken: 'old-token',
    })).toBeNull()
    expect(clearRejectedNativeAuth({ ...current, apiBaseUrl: 'https://other.invalid' }, {
      apiBaseUrl: current.apiBaseUrl, authToken: 'old-token',
    })).toBeNull()
  })
})
