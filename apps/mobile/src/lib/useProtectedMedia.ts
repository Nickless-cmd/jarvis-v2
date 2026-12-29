import { useCallback, useEffect, useRef, useState } from 'react'
import { AppState } from 'react-native'
import * as FileSystem from 'expo-file-system/legacy'
import type { ApiConfig } from './types'

type Loader = (config: ApiConfig, url: string, name: string, prefix?: string) => Promise<string>
const CHECK_MS = 5000
const CHECK_TIMEOUT_MS = 2000
const MAX_VISIBLE_MS = 30000

function remove(path: string | null) {
  if (path) void FileSystem.deleteAsync(path, { idempotent: true }).catch(() => undefined)
}

/** A foreground visit or an explicit retry starts a new, bounded authorization window. */
export function useProtectedMedia(config: ApiConfig | null, url: string, name: string,
  loader: Loader, prefix?: string) {
  const scope = JSON.stringify([config?.apiBaseUrl, config?.authToken, config?.localUserId, url, name, prefix])
  const [media, setMedia] = useState<{scope: string; path: string | null; failed: boolean} | null>(null)
  const [attempt, setAttempt] = useState(0)
  const retry = useCallback(() => setAttempt(n => n + 1), [])
  const reject = useRef<(file: string) => void>(() => {})

  useEffect(() => {
    setMedia(null)
    if (!config || !url) return
    let cancel = () => {}
    let foreground = AppState.currentState !== 'background' && AppState.currentState !== 'inactive'
    const start = () => {
      let active = true
      let next: ReturnType<typeof setTimeout> | undefined
      let timeout: ReturnType<typeof setTimeout> | undefined
      let current: string | null = null
      cancel = () => {
        active = false
        clearTimeout(expiry)
        if (next) clearTimeout(next)
        if (timeout) clearTimeout(timeout)
        remove(current)
        current = null
      }
      const stop = () => {
        if (!active) return
        cancel()
        setMedia({scope, path: null, failed:true})
      }
      const expiry = setTimeout(stop, MAX_VISIBLE_MS)
      reject.current = file => { if (file === current) stop() }
      const check = () => {
        if (!active) return
        if (current) timeout = setTimeout(stop, CHECK_TIMEOUT_MS)
        void loader(config, url, name, prefix).then(path => {
          if (!active) {remove(path); return}
          if (timeout) clearTimeout(timeout)
          if (current && current !== path) remove(path)
          else current = path
          setMedia({scope, path:current, failed:false})
          next = setTimeout(check, CHECK_MS)
        }).catch(stop)
      }
      check()
    }
    const listener = AppState.addEventListener('change', state => {
      if ((state === 'active') === foreground) return
      foreground = state === 'active'
      cancel()
      setMedia(foreground ? null : {scope,path:null,failed:true})
      if (foreground) start()
    })
    if (foreground) start()
    return () => { listener.remove(); cancel() }
  }, [scope, attempt, loader])
  const local = media?.scope === scope ? media.path : null
  return { local, failed: !config || !url || (media?.scope === scope && media.failed), retry,
    onDecodeError: () => { if (local) reject.current(local) } }
}
