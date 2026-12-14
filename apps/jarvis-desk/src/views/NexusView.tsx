import { useEffect, useRef, useState } from 'react'
import type { ApiConfig } from '../lib/api'
import { nexusPreferenceKey, readNexusPreference, writeNexusPreference } from '../plugins/nexus/preference'
import { nexusManifest } from '../plugins/nexus/manifest'

/** Host credentials are passed in memory; no token cache, background subscription or private peer auth. */
export function NexusView({ config, currentUserId = '' }: { config: ApiConfig | undefined; currentUserId?: string }) {
  const root = useRef<HTMLDivElement>(null)
  const preferenceKey = nexusPreferenceKey(config?.apiBaseUrl, currentUserId)
  const identityKey = preferenceKey || config?.authToken || '' // memory only; never used as a storage key
  const [selection, setSelection] = useState(() => ({ key: identityKey, enabled: readNexusPreference(preferenceKey) }))
  const enabled = selection.key === identityKey && selection.enabled
  const [preferenceError, setPreferenceError] = useState('')
  useEffect(() => {
    setSelection({ key: identityKey, enabled: readNexusPreference(preferenceKey) })
    setPreferenceError('')
  }, [identityKey, preferenceKey])
  function setEnabled(value: boolean) {
    setSelection({ key: identityKey, enabled: value })
    const saved = writeNexusPreference(preferenceKey, value)
    setPreferenceError(saved ? '' : 'Valget kunne ikke gemmes på denne enhed. Det gælder kun denne åbning.')
  }
  const [status, setStatus] = useState('')
  useEffect(() => {
    if (!enabled || !config?.authToken || !config.apiBaseUrl || !root.current) return
    let cancelled = false
    let client: import('../../../../packages/nexus-client/client.js').NexusReadClient | undefined
    let dispose: (() => void) | undefined
    const target = root.current
    setStatus('Forbinder til Nexus…')
    void Promise.all([
      import('../../../../packages/nexus-client/client.js'),
      import('../../../../packages/nexus-client/view.js'),
      import('../../../../packages/nexus-client/style.css'),
    ]).then(async ([transport, view]) => {
      if (cancelled) return
      client = new transport.NexusReadClient({ baseUrl: config.apiBaseUrl, token: config.authToken! })
      const identity = await client.connect()
      if (cancelled) { client.close(); return }
      dispose = view.mountNexusWorkspace(target, { client, identity, onDisconnect: reason => { setEnabled(false); setStatus(reason || '') }, disconnectLabel: 'Afbryd Nexus' })
      setStatus('')
    }).catch(() => {
      client?.close()
      if (!cancelled) setStatus('Nexus kunne ikke åbnes med din konto. Kontrollér forbindelsen og dit mandat.')
    })
    return () => { cancelled = true; dispose?.(); client?.close(); target.replaceChildren() }
  }, [enabled, config?.apiBaseUrl, config?.authToken, identityKey])

  return <section aria-label="Nexus plugin" style={{ overflow: 'auto', height: '100%', width: '100%' }}>
    <div style={{ padding: '1rem' }}>
      <h1>Nexus</h1>
      <p>Valgfri samarbejdsvisning · {nexusManifest.version} · kun læsning</p>
      <p>Bruger din aktuelle konto. Serveren afgør adgang til hvert rum, hver opgave og fil.</p>
      {!config?.authToken && <p role="status">Log ind på Jarvis for at bruge Nexus.</p>}
      <button type="button" disabled={!config?.authToken} onClick={() => { setEnabled(!enabled); setStatus('') }}>
        {enabled ? 'Deaktivér Nexus' : 'Aktivér Nexus'}
      </button>
      {!enabled && <p>Ingen Nexus-forbindelse er aktiv. Aktivér for at huske valget for din konto på denne enhed.</p>}
      {preferenceError && <p role="status">{preferenceError}</p>}
      {status && <p role="status">{status}</p>}
    </div>
    <div ref={root} />
  </section>
}
