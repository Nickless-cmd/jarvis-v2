import { useEffect, useState } from 'react'
import { AppState } from 'react-native'
import * as FileSystem from 'expo-file-system/legacy'
import type { ApiConfig } from './types'

type Loader = (config: ApiConfig, url: string, name: string, prefix?: string) => Promise<string>
const CHECK_MS = 5000
const CHECK_TIMEOUT_MS = 2000
const MAX_VISIBLE_MS = 30000

/** Bounded active display; hide on denial, slow reauthorization or background. */
export function useProtectedMedia(config: ApiConfig | null, url: string, name: string,
  loader: Loader, prefix?: string): { local: string | null; failed: boolean } {
  const [local, setLocal] = useState<{ scope: string; path: string } | null>(null)
  const [failed, setFailed] = useState(false)
  const scope = `${config?.apiBaseUrl ?? ''}\0${config?.authToken ?? ''}\0${url}`
  useEffect(() => {
    setLocal(null)
    setFailed(false)
    if (!config || !url) return
    let active = true
    let next: ReturnType<typeof setTimeout> | undefined
    let timeout: ReturnType<typeof setTimeout> | undefined
    let currentPath: string | null = null
    const remove = (path: string | null) => {
      if (path) void FileSystem.deleteAsync(path, { idempotent: true }).catch(() => undefined)
    }
    const stop = () => { active = false; if (next) clearTimeout(next); if (timeout) clearTimeout(timeout); setLocal(null); setFailed(true); remove(currentPath); currentPath = null }
    const expiry = setTimeout(stop, MAX_VISIBLE_MS)
    const subscription = AppState.addEventListener('change', (state) => { if (state !== 'active') stop() })
    const check = () => {
      if (!active) return
      timeout = setTimeout(() => { if (active) setLocal(null) }, CHECK_TIMEOUT_MS)
      void loader(config, url, name, prefix).then((path) => {
        if (!active) { remove(path); return }
        if (timeout) clearTimeout(timeout)
        if (currentPath && currentPath !== path) {
          remove(path)
        } else currentPath = path
        setLocal({ scope, path: currentPath })
        setFailed(false)
        next = setTimeout(check, CHECK_MS)
      }).catch(() => { if (active) stop() })
    }
    check()
    return () => { active = false; clearTimeout(expiry); if (next) clearTimeout(next); if (timeout) clearTimeout(timeout); remove(currentPath); subscription.remove() }
  }, [config?.apiBaseUrl, config?.authToken, url, name, loader, prefix])
  return { local: local?.scope === scope ? local.path : null, failed }
}
