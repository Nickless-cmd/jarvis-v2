import { useEffect, useRef, useState } from 'react'
import type { ApiConfig } from './types'
import { nativePasteStore } from './nativePasteDisk'
import { largePaste, hasNativeMarker, type NativePaste } from './nativePasteStore'
import { postNativePaste } from './nativePasteApi'

/** No upload until send; a failed write leaves the original insertion in the input. */
export function useNativePastes(config: ApiConfig | null | undefined, draftKey: string, fromDraft?: string) {
  const [rows, setRows] = useState<NativePaste[]>([]), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const [ready, setReady] = useState(!config?.localUserId)
  const [document, setDocument] = useState<string | null>(null)
  const [captureFailed, setCaptureFailed] = useState(false)
  const [uncertain, setUncertain] = useState(false)
  const saved = useRef(Promise.resolve())
  const epoch = useRef(0), locked = useRef(false), edits = useRef(0)
  // Ren tekst (uden paste) gemmes ogsaa som kladde pr. session — men ikke
  // ved hvert tastetryk: det krypterede lager skrives hoejst hvert 400 ms,
  // og den seneste tekst flushes foer send/session-skift.
  const pendingDraft = useRef<{ key: string; text: string; generation: number } | null>(null)
  const draftTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  useEffect(() => {
    const generation = ++epoch.current
    edits.current++
    setReady(!config?.localUserId)
    setRows([]); setError(''); setUncertain(false); setBusy(false); setDocument(null); setCaptureFailed(false); locked.current = false
    if (config?.localUserId) {
      void nativePasteStore(config).then(async s => {
        await saved.current
        if (fromDraft && generation === epoch.current) await s.moveDraft(fromDraft, draftKey)
        return {
        rows: await s.draft(draftKey),
        uncertain: await s.uncertain(draftKey),
        document: await s.text(draftKey),
        }
      }).then(r => {
        if (epoch.current !== generation) return
        setRows(r.rows)
        setUncertain(r.uncertain)
        setDocument(r.document ?? '')
      }).catch(() => {
        // Native errors may contain the entire input and a JS stack.
        if (epoch.current === generation) setError('Kladden kunne ikke åbnes. Prøv at åbne samtalen igen.')
      }).finally(() => { if (epoch.current === generation) setReady(true) })
    }
    return () => { epoch.current++; saved.current = flushDraft() }
  }, [config?.apiBaseUrl, config?.authToken, config?.localUserId, draftKey, fromDraft])
  async function flushDraft() {
    if (draftTimer.current) { clearTimeout(draftTimer.current); draftTimer.current = null }
    const pending = pendingDraft.current
    pendingDraft.current = null
    if (!pending || !config) return
    try {
      const store = await nativePasteStore(config)
      // En paste kan vaere fanget efter den rene tekst blev planlagt;
      // dens dokument (med markoer) maa aldrig overskrives af kladden.
      if ((await store.draft(pending.key)).length) return
      await store.edit(pending.key, pending.text)
    } catch { /* kladden er stadig i feltet; naeste redigering proever igen */ }
  }
  async function capture(text: string, insertion?: { prefix: string; suffix: string }): Promise<boolean> {
    if (!largePaste(text)) return false
    if (locked.current || uncertain) return false
    if (!config) { setCaptureFailed(true); setError('Log ind for at gemme indsat tekst'); return false }
    const generation = epoch.current
    if (draftTimer.current) { clearTimeout(draftTimer.current); draftTimer.current = null }
    pendingDraft.current = null
    locked.current = true; setBusy(true)
    try {
      const store = await nativePasteStore(config)
      await store.add(draftKey, text, insertion)
      const next = await store.draft(draftKey), nextDocument = await store.text(draftKey)
      if (epoch.current !== generation) return false
      setRows(next); setDocument(nextDocument); setCaptureFailed(false); setError(''); return true
    } catch {
      if (epoch.current === generation) {
        setCaptureFailed(true)
        setError('Teksten er kun i skrivefeltet. Prøv at gemme den igen før afsendelse.')
      }
      return false
    }
    finally { if (epoch.current === generation) { locked.current = false; setBusy(false) } }
  }
  async function remove(index: number) {
    if (!config || locked.current || uncertain) return
    const generation = epoch.current; locked.current = true; setBusy(true)
    try {
      const store = await nativePasteStore(config); await store.remove(draftKey, index)
      const next = await store.draft(draftKey), nextDocument = await store.text(draftKey)
      if (generation === epoch.current) { setRows(next); setDocument(nextDocument); setError('') }
    } catch { if (generation === epoch.current) setError('Kunne ikke fjerne indsat tekst') }
    finally { if (generation === epoch.current) { locked.current = false; setBusy(false) } }
  }
  async function send(text: string, onSend: (value: string) => void | Promise<void>) {
    if (locked.current) throw new Error('Paste-lager arbejder')
    if (uncertain) throw new Error('Kontrollér først samtalens afsendelse')
    if (captureFailed) throw new Error(error)
    const generation = epoch.current; locked.current = true; setBusy(true)
    try {
      if (!rows.length) {
        if (hasNativeMarker(text)) throw new Error('Lokal paste-reference mangler indhold')
        if (draftTimer.current) { clearTimeout(draftTimer.current); draftTimer.current = null }
        // pendingDraft fjernes FOERST naar onSend har svaret. Afvises
        // afsendelsen inden 400 ms-debouncen har flushet, er den ventende
        // kladde den eneste kopi: blev den slettet her, havde et efter-
        // foelgende session-skifts cleanup-flush intet at gemme, og den
        // halvskrevne besked var tavst tabt.
        const pendingAtSend = pendingDraft.current
        try { await onSend(text) } catch (e) {
          // Afvist = kladden er stadig brugerens. Genplanlaeg flush, saa
          // den naar lageret uden naeste tastetryk. Er der redigeret (eller
          // skiftet session) under afsendelsen, ejer den nyere tilstand
          // pendingDraft/timer — roer den ikke.
          if (generation === epoch.current && pendingDraft.current === pendingAtSend) {
            pendingDraft.current = { key: draftKey, text, generation }
            draftTimer.current = setTimeout(() => { void flushDraft() }, 400)
          }
          throw e
        }
        if (pendingDraft.current === pendingAtSend) pendingDraft.current = null
        // Sendt = kladden er forbrugt. Ryd den gemte tekst, saa den ikke
        // genopstaar ved naeste session-skift. Fejler rydningen, er beskeden
        // stadig sendt — kladden er saa blot en kopi, ikke et tab.
        if (config) { try { const store = await nativePasteStore(config); await store.edit(draftKey, '') } catch { /* se ovenfor */ } }
        if (generation === epoch.current) setDocument('')
        return
      }
      if (!config) throw new Error('Log ind igen')
      const store = await nativePasteStore(config)
      await store.edit(draftKey, text)
      const result = await store.sync(draftKey, value => postNativePaste(config, value))
      if (generation !== epoch.current) throw new Error('Konto eller samtale blev ændret')
      await store.beginDelivery(draftKey)
      if (generation !== epoch.current) throw new Error('Konto eller samtale blev ændret')
      setUncertain(true)
      await onSend(result.message)
      await store.acknowledge(draftKey, result.ids)
      if (generation === epoch.current) { setRows([]); setDocument(''); setError(''); setUncertain(false) }
    } catch (e) { if (generation === epoch.current) setError('Afsendelsen kunne ikke bekræftes. Kontrollér samtalen først.'); throw e }
    finally { if (generation === epoch.current) { locked.current = false; setBusy(false) } }
  }
  async function review(delivered: boolean) {
    if (!config || locked.current) return
    const generation = epoch.current
    locked.current = true; setBusy(true)
    try {
      const store = await nativePasteStore(config)
      if (delivered) await store.acknowledge(draftKey, (await store.draft(draftKey)).map(r => r.id))
      else await store.allowRetry(draftKey)
      const next = await store.draft(draftKey), nextDocument = await store.text(draftKey)
      if (generation === epoch.current) { setRows(next); setDocument(nextDocument); setUncertain(false); setError('') }
    } catch { if (generation === epoch.current) setError('Kunne ikke gemme beslutningen') }
    finally { if (generation === epoch.current) { locked.current = false; setBusy(false) } }
  }
  async function edit(text: string) {
    if (!config || uncertain) return
    const generation = epoch.current, serial = ++edits.current
    if (!rows.length && !hasNativeMarker(text)) {
      // Ren tekst: kladde pr. session, debounced. Foer blev den ALDRIG gemt
      // (!rows.length-gaten), saa et session-skift tabte den halvskrevne
      // besked tavst. Dokumentet saettes IKKE her — det ville overskrive
      // feltet mens der skrives.
      pendingDraft.current = { key: draftKey, text, generation }
      if (draftTimer.current) clearTimeout(draftTimer.current)
      draftTimer.current = setTimeout(() => { void flushDraft() }, 400)
      return
    }
    try {
      const store = await nativePasteStore(config)
      await store.edit(draftKey, text)
      const next = await store.draft(draftKey)
      if (generation === epoch.current && serial === edits.current) setRows(next)
    }
    catch { if (generation === epoch.current) { setCaptureFailed(true); setError('Kladden kunne ikke gemmes. Prøv lagring igen før send.') } }
  }
  return { rows, error, busy: busy || !ready, uncertain, document, capture, remove, send, review, edit, clearError: () => { setError(''); setCaptureFailed(false) } }
}
