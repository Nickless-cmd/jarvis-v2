import { usePersistedState } from '../../hooks/usePersistedState'

const defaults = {
  plan: true, context: false, files: false, sources: false, agents: false, tasks: true,
  outputs: true, omitted: false, jobs: true, routines: false,
}

// The host keys the panel by account and mode. Never persist URLs, task IDs,
// access tokens, queries or the contents of a session in this preference.
export function useEnvironmentFolds(scope?: string) {
  const [stored, set] = usePersistedState('jarvis:env:folds:1:' + scope, defaults, Boolean(scope))
  function read(key: keyof typeof defaults) {
    return typeof stored?.[key] === 'boolean' ? stored[key] : defaults[key]
  }
  function toggle(key: keyof typeof defaults) {
    set(prev => ({ ...prev, [key]: !(typeof prev?.[key] === 'boolean' ? prev[key] : defaults[key]) }))
  }
  return { read, toggle }
}

export function environmentScope(host: string, user: string | undefined, mode: 'chat' | 'code') {
  if (!user || !host) return undefined
  try {
    const url = new URL(host, location.origin)
    return JSON.stringify([url.origin, url.pathname, user, mode])
  } catch { return undefined }
}
