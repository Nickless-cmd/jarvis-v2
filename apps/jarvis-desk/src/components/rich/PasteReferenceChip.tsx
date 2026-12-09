import { useCallback, useContext, useEffect, useId, useRef, useState } from 'react'
import { AlertCircle, FileText, Loader2 } from 'lucide-react'
import type { LocalPasteStore } from '../../lib/localPasteStore'
import type { ApiConfig } from '../../lib/api'
import { getLocalPasteStore, pastePersistAllowed, pasteScopeFor } from '../../lib/pasteScope'
import { MarkdownRenderer } from './MarkdownRenderer'

/** Markdown-struktur vi genkender: tabel, overskrift, hegn eller liste. */
const MD_STRUKTUR = /(^|\n)\s*(#{1,6}\s|\|.*\||```|[-*+]\s|\d+[.)]\s)/
import { resolvePaste, type PasteResolveErrorKind } from '../../lib/pasteResolution'
import { SettingsContext } from '../../contexts/SettingsContext'

const ERROR_TEXT: Record<PasteResolveErrorKind, string> = {
  missing: 'findes ikke længere',
  unauthorized: 'ingen adgang',
  network: 'kunne ikke hentes',
  corrupt: 'er beskadiget',
}

/**
 * Reference-chip for en eksternaliseret paste i en besked — samme komponent i Chat og Code.
 *
 * Local-first: er teksten kendt på denne maskine (afsendt herfra), vises den STRAKS og uden
 * netværkskald; ellers hentes den én gang med `GET /paste/{id}` (se `pasteResolution`).
 * Teksten indlæses først ved udfoldning — en lang paste belaster ikke den første rendering.
 * Fejl er synlige og kan prøves igen; chippen er tastaturbetjent (`aria-expanded`).
 */
interface PasteReferenceChipProps {
  pasteId: string
  lineCount: number
  config?: ApiConfig
}

export function PasteReferenceChip({ pasteId, lineCount, config }: PasteReferenceChipProps) {
  const auth = useContext(SettingsContext)?.auth ?? null
  const scope = pasteScopeFor(config?.apiBaseUrl, auth?.canonical_user_id || auth?.user_id)
  const desktop = typeof window !== 'undefined' && Boolean((window as unknown as { jarvisDesk?: unknown }).jarvisDesk)
  const store = scope ? getLocalPasteStore(scope, pastePersistAllowed(auth?.role, desktop)) : null

  const [binding, setBinding] = useState({
    store, pasteId, base: config?.apiBaseUrl, token: config?.authToken, revision: 0,
  })
  if (binding.store !== store || binding.pasteId !== pasteId ||
      binding.base !== config?.apiBaseUrl || binding.token !== config?.authToken) {
    // React retries this component before committing its children. Remount all display
    // and request state at the identity boundary, without putting credentials in a key.
    setBinding({ store, pasteId, base: config?.apiBaseUrl, token: config?.authToken, revision: binding.revision + 1 })
    return null
  }
  return <BoundPasteReferenceChip key={binding.revision} pasteId={pasteId} lineCount={lineCount} config={config} store={store} />
}

function BoundPasteReferenceChip({ pasteId, lineCount, config, store }: PasteReferenceChipProps & {
  store: LocalPasteStore | null
}) {
  const [expanded, setExpanded] = useState(false)
  const [text, setText] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<PasteResolveErrorKind | null>(null)
  const alive = useRef(true)
  const bodyId = useId()
  useEffect(() => {
    alive.current = true
    return () => { alive.current = false }
  }, [])

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    resolvePaste({ config, store, pasteId })
      .then((r) => { if (alive.current) { setText(r.text); setExpanded(true) } })
      .catch((e: { kind?: PasteResolveErrorKind }) => { if (alive.current) setError(e.kind ?? 'network') })
      .finally(() => { if (alive.current) setLoading(false) })
  }, [config, store, pasteId])

  const toggle = () => {
    if (expanded) { setExpanded(false); return }
    if (text !== null) { setExpanded(true); return }
    load()
  }

  return (
    <span className="paste-ref">
      <button
        type="button"
        className="paste-ref-chip"
        onClick={toggle}
        title="Indsat tekst"
        aria-expanded={expanded}
        aria-controls={bodyId}
        aria-busy={loading}
      >
        {loading ? <Loader2 size={13} className="spin" /> : error ? <AlertCircle size={13} /> : <FileText size={13} />}
        <span className="paste-ref-label">
          Indsat tekst +{lineCount} linjer{error ? ` (${ERROR_TEXT[error]})` : ''}
        </span>
      </button>
      {error && error !== 'missing' && error !== 'unauthorized' && (
        <button type="button" className="paste-ref-retry" onClick={load}>Prøv igen</button>
      )}
      {expanded && text !== null && (
        // En indsat tekst er ofte Markdown — tabeller, overskrifter, lister. Som rå <pre>
        // stod den som pipe-tegn og var ikke til at læse (målt 9/12-2026: de tre gemte
        // GPT-reviews er alle tabeller). Ren tekst og logs beholder <pre>, så linjeskift
        // og mono-typografi ikke går tabt.
        MD_STRUKTUR.test(text)
          ? <div id={bodyId} className="paste-ref-body paste-ref-markdown"><MarkdownRenderer text={text} streaming={false} /></div>
          : <pre id={bodyId} className="paste-ref-body">{text}</pre>
      )}
    </span>
  )
}
