import { useEffect, useState } from 'react'
import { Text } from 'react-native'
import { WidgetFlade, MAX_WIDGET_BYTES } from './WidgetFlade'
import { blokUrl } from '../lib/aabnFil'
import { useAuth } from '../state/AuthContext'
import { downloadProtected } from '../lib/protectedTransport'
import * as FileSystem from 'expo-file-system/legacy'

/**
 * Henter en widget og giver dens dokument til `WidgetFlade`.
 *
 * Hentningen ligger HER og ikke i `WidgetFlade`, saa fladen kan testes uden
 * et netvaerk — og saa tokenet kun findes ét sted. `WidgetFlade` faar ren
 * tekst og har ingen adgang til `config`.
 *
 * `blokUrl` giver `/attachments/media/{id}`, som slaar op i DB'en og er
 * user-scopet. `/attachments/{id}` kender kun denne sessions registry og
 * ville doe ved en genindlaesning.
 */
function WidgetVedhaeftningUnverified({ blok }: {
  blok: { attachment_id?: string; url?: string; type?: string; filename?: string }
}) {
  const { config } = useAuth()
  const [html, setHtml] = useState<string | null>(null)
  const [htmlToken, setHtmlToken] = useState<string | null>(null)
  const [htmlScope, setHtmlScope] = useState('')
  const [fejl, setFejl] = useState<string | null>(null)

  const url = config?.apiBaseUrl ? blokUrl(blok, config.apiBaseUrl) : ''
  const scope = JSON.stringify([config?.apiBaseUrl ?? '', config?.authToken ?? '', url, blok.attachment_id ?? ''])

  useEffect(() => {
    if (!url || !config?.authToken) { setFejl('widget uden adgang'); return }
    let levende = true
    downloadProtected(config, url, MAX_WIDGET_BYTES)
      .then(async (path) => {
        try {
          const t = await FileSystem.readAsStringAsync(path)
          if (t.length > MAX_WIDGET_BYTES) throw new Error('for stor')
          if (levende) { setHtml(t); setHtmlToken(config.authToken ?? null); setHtmlScope(scope); setFejl(null) }
        } finally {
          await FileSystem.deleteAsync(path, { idempotent: true }).catch(() => undefined)
        }
      })
      .catch((e) => { if (levende) setFejl(String(e?.message || e)) })
    return () => { levende = false }
  }, [url, config?.authToken, scope])

  if (!config?.authToken || htmlToken !== config.authToken || (html !== null && htmlScope !== scope)) return <Text style={{ fontSize: 13, opacity: 0.8, padding: 8 }}>Widget uden adgang.</Text>
  if (fejl) return <Text style={{ fontSize: 13, opacity: 0.8, padding: 8 }}>Widget kunne ikke vises: {fejl}</Text>
  if (html == null) return <Text style={{ fontSize: 13, opacity: 0.7, padding: 8 }}>Widget hentes…</Text>
  return <WidgetFlade key={scope} html={html} titel={blok.filename} config={config ?? undefined} attachmentId={blok.attachment_id} />
}

export function WidgetVedhaeftning(_props: Parameters<typeof WidgetVedhaeftningUnverified>[0]) {
  return <Text accessibilityRole="alert">Widget er midlertidigt utilgængelig.</Text>
}

/** En GENERERET `text/html` er en widget, ikke en fil man henter.
 *  `kilde: 'generated'` udelukker en UDGIVET html-fil, som Bjoern selv har
 *  bedt om at faa som fil — den skal stadig vaere et kort. */
export function erWidget(b: {
  mime_type?: string; kilde?: string; attachment_id?: string
}): boolean {
  return String(b.mime_type || '').toLowerCase().startsWith('text/html')
    && String(b.kilde || '') === 'generated'
    && !!String(b.attachment_id || '').trim()
}


/** En GENERERET PRÆSENTATION — samme slags leverance som `erWidget`, men
 *  uanset medietype.
 *
 *  Målt 8/12-2026 (GPT): fasen blev kun håndhævet for `text/html`, så et
 *  genereret billede, en video eller en PDF faldt igennem gaten og blev tegnet
 *  midt i arbejdsrunden — praecis den adfaerd gaten findes for at forhindre.
 *  `erWidget` bliver hvor HTML-beslutningen hører (om fladen skal renderes som
 *  sandkasse-dokument); dette er spørgsmålet om HVORNÅR den må vises. */
export function erPraesentation(b: {
  type?: string; mime_type?: string; kilde?: string; attachment_id?: string
}): boolean {
  const type = String(b.type || 'file')
  return (type === 'file' || type === 'image' || type === 'video')
    && String(b.kilde || '') === 'generated'
    && !!String(b.attachment_id || '').trim()
}
