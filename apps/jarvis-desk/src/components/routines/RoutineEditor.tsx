import { useState, type FormEvent } from 'react'
import { X } from 'lucide-react'
import type { ApiConfig } from '../../lib/api'
import {
  createRoutine, updateRoutine, type Routine, type RoutineBooking, type RoutineBookingCreate,
  type RoutineBookingMode, type RoutineCapabilityScope, type RoutineHomeChoice,
  type RoutinePatch, type RoutineTriggerKind,
} from '../../lib/routinesApi'

const inboxEvents = [
  ['created', 'Oprettet og aktiveret'], ['edited', 'Redigeret'], ['paused', 'Pauset eller genoptaget'],
  ['stopped', 'Stoppet eller startet igen'], ['archived', 'Arkiveret eller gendannet'], ['deleted', 'Slettet'],
  ['failed', 'Kørsel fejlede'], ['cancelled', 'Kørsel blev uventet afbrudt'],
  ['action_required', 'Kræver din handling'], ['delivery_failed', 'Levering fejlede permanent'],
  ['retention', 'Automatisk oprydning'],
] as const

const WEEKDAY_TO_CRON: Record<string, number> = {
  sunday: 0, søndag: 0,
  monday: 1, mandag: 1,
  tuesday: 2, tirsdag: 2,
  wednesday: 3, onsdag: 3,
  thursday: 4, torsdag: 4,
  friday: 5, fredag: 5,
  saturday: 6, lørdag: 6,
}

function initialTriggerValue(routine?: Routine | null): string {
  const cfg = routine?.trigger_config ?? {}
  if (routine?.trigger_kind === 'interval') {
    if (cfg.interval_minutes != null && String(cfg.interval_minutes).trim() !== '') {
      return String(cfg.interval_minutes)
    }
    const sec = Number(cfg.seconds)
    if (Number.isFinite(sec) && sec > 0) return String(Math.max(1, Math.round(sec / 60)))
    return ''
  }
  if (routine?.trigger_kind === 'schedule') {
    if (typeof cfg.cron === 'string' && cfg.cron.trim()) return cfg.cron.trim()
    if (typeof cfg.time === 'string' && cfg.time.trim()) {
      const timeStr = cfg.time.trim()
      const weekday = typeof cfg.weekday === 'string' ? cfg.weekday.trim().toLowerCase() : ''
      const cronDow = weekday ? WEEKDAY_TO_CRON[weekday] : undefined
      const match = /^(\d{1,2}):(\d{2})$/.exec(timeStr)
      if (cronDow !== undefined && match) {
        return `${Number(match[2])} ${Number(match[1])} * * ${cronDow}`
      }
      return timeStr
    }
    if (typeof cfg.run_at === 'string' && cfg.run_at.trim()) return cfg.run_at.trim()
    return ''
  }
  return String(cfg.event ?? cfg.cron ?? cfg.interval_minutes ?? cfg.seconds ?? '')
}

function buildTriggerConfig(
  trigger: RoutineTriggerKind,
  rawValue: string,
): { config: Record<string, unknown>; error?: string } {
  const trimmed = rawValue.trim()
  if (trigger === 'manual' || !trimmed) return { config: {} }
  if (trigger === 'interval') {
    const minutes = Number(trimmed)
    if (!Number.isFinite(minutes) || minutes <= 0) {
      return { config: {}, error: 'Interval skal være et positivt antal minutter.' }
    }
    return { config: { interval_minutes: minutes } }
  }
  if (trigger === 'schedule') {
    const hm = /^(\d{1,2}):(\d{2})$/.exec(trimmed)
    if (hm) {
      const h = Number(hm[1])
      const m = Number(hm[2])
      if (h > 23 || m > 59) {
        return { config: {}, error: 'Klokkeslæt skal være mellem 00:00 og 23:59.' }
      }
      return { config: { time: `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}` } }
    }
    if (trimmed.split(/\s+/).length === 5) {
      return { config: { cron: trimmed } }
    }
    if (/^\d{4}-\d{2}-\d{2}T/.test(trimmed) && Number.isFinite(Date.parse(trimmed))) {
      return { config: { run_at: trimmed } }
    }
    return {
      config: {},
      error: 'Ugyldig tidsplan — brug 5-felters cron (fx "0 8 * * *") eller klokkeslæt (fx "07:00").',
    }
  }
  if (trigger === 'event') return { config: { event: trimmed } }
  return { config: {} }
}

function bookingSignature(payload: Omit<RoutineBookingCreate, 'booking_key' | 'execution_mode'>): string {
  const sortedInbox = Object.fromEntries(
    Object.entries(payload.inbox_policy ?? {}).sort(([a], [b]) => a.localeCompare(b)),
  )
  return JSON.stringify({
    name: payload.name,
    instruction: payload.instruction,
    capability_scope: payload.capability_scope,
    trigger_kind: payload.trigger_kind,
    trigger_config: payload.trigger_config ?? {},
    inbox_policy: sortedInbox,
    home_choice: payload.home_choice,
    origin_session_id: payload.origin_session_id,
    wake_allowed: payload.wake_allowed,
  })
}

export function RoutineEditor({ config, routine, originSessionId, originMode, onSaved, onClose }: {
  config: ApiConfig
  routine?: Routine | null
  originSessionId?: string | null
  originMode?: string | null
  onSaved: (routine: Routine) => void
  onClose: () => void
}) {
  const [frozenOrigin] = useState<{ sessionId: string; mode: RoutineBookingMode | null }>(() => {
    const sid = typeof originSessionId === 'string' ? originSessionId.trim() : ''
    const validSid = sid && !sid.startsWith('auto-') ? sid : ''
    const validMode = originMode === 'chat' || originMode === 'code' ? originMode : null
    return { sessionId: validSid, mode: validMode }
  })
  const persistedBooking = (routine?.delivery_policy?.booking ?? null) as RoutineBooking | null
  const boundScope = persistedBooking?.scope ?? (routine?.home?.session_id ? routine.home : null)
  const isBound = Boolean(routine && (persistedBooking || boundScope?.session_id))
  const boundMode = boundScope?.domain ?? (routine?.capability_scope === 'code' ? 'code' : routine?.capability_scope === 'chat' ? 'chat' : null)

  const [name, setName] = useState(routine?.name ?? '')
  const [instruction, setInstruction] = useState(routine?.instruction ?? '')
  const [capability, setCapability] = useState<RoutineCapabilityScope>(routine?.capability_scope ?? 'chat')
  const [trigger, setTrigger] = useState<RoutineTriggerKind>(routine?.trigger_kind ?? 'manual')
  const [triggerValue, setTriggerValue] = useState(() => initialTriggerValue(routine))
  const [homeChoice, setHomeChoice] = useState<RoutineHomeChoice | null>(null)
  const [wakeAllowed, setWakeAllowed] = useState<boolean | null>(null)
  const [bookingKey, setBookingKey] = useState('')
  const [uncertainAttempt, setUncertainAttempt] = useState<{ key: string; signature: string } | null>(null)
  const [inboxPolicy, setInboxPolicy] = useState<Record<string, boolean>>(() => Object.fromEntries(
    inboxEvents.map(([key]) => [key, routine ? routine.inbox_policy[key] !== false : true]),
  ))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const currentSignature = (() => {
    if (routine || !uncertainAttempt || !frozenOrigin.sessionId || !frozenOrigin.mode || !homeChoice || wakeAllowed === null || trigger === 'system') {
      return null
    }
    const built = buildTriggerConfig(trigger, triggerValue)
    if (built.error) return null
    return bookingSignature({
      name: name.trim(), instruction: instruction.trim(), capability_scope: frozenOrigin.mode,
      trigger_kind: trigger, trigger_config: built.config, inbox_policy: { ...inboxPolicy },
      home_choice: homeChoice, origin_session_id: frozenOrigin.sessionId, wake_allowed: wakeAllowed,
    })
  })()
  const changedAfterUncertain = Boolean(uncertainAttempt && currentSignature !== uncertainAttempt.signature)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!name.trim() || !instruction.trim() || busy) return
    const built = buildTriggerConfig(trigger, triggerValue)
    if (built.error) {
      setError(built.error)
      return
    }
    if (routine) {
      setBusy(true); setError('')
      const patch: RoutinePatch = {
        name: name.trim(), instruction: instruction.trim(),
        trigger_kind: trigger, trigger_config: built.config,
        inbox_policy: { ...(routine.inbox_policy ?? {}), ...inboxPolicy },
      }
      if (!isBound) patch.capability_scope = capability
      try {
        const saved = await updateRoutine(config, routine.routine_id, routine.version, patch)
        onSaved(saved)
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : 'Rutinen kunne ikke gemmes')
      } finally { setBusy(false) }
      return
    }
    if (!frozenOrigin.sessionId || !frozenOrigin.mode) {
      setError('Kan ikke oprette rutine uden en aktiv Chat- eller Code-samtale.')
      return
    }
    if (trigger === 'system') {
      setError('System-udløser kan ikke bruges til en ny rutine.')
      return
    }
    if (homeChoice !== 'CURRENT_SESSION' && homeChoice !== 'NEW_DEDICATED_SESSION') {
      setError('Vælg om rutinen skal bo i denne samtale eller i en ny dedikeret samtale.')
      return
    }
    if (wakeAllowed === null) {
      setError('Vælg om rutinen kun må give besked eller må starte arbejde.')
      return
    }
    const basePayload = {
      name: name.trim(), instruction: instruction.trim(), capability_scope: frozenOrigin.mode,
      trigger_kind: trigger, trigger_config: built.config, inbox_policy: { ...inboxPolicy },
      home_choice: homeChoice, origin_session_id: frozenOrigin.sessionId, wake_allowed: wakeAllowed,
    }
    const signature = bookingSignature(basePayload)
    if (uncertainAttempt && uncertainAttempt.signature !== signature) {
      setError('Felterne er ændret efter et usikkert svar. Den tidligere booking kan allerede være oprettet — kontrollér rutinelisten, gendan felterne for at prøve samme booking igen, eller start en ny booking eksplicit.')
      return
    }
    const activeKey = uncertainAttempt?.key || bookingKey || crypto.randomUUID()
    if (activeKey !== bookingKey) setBookingKey(activeKey)
    setBusy(true); setError('')
    try {
      const saved = await createRoutine(config, { ...basePayload, execution_mode: 'session', booking_key: activeKey })
      setUncertainAttempt(null)
      onSaved(saved)
    } catch (reason) {
      setUncertainAttempt({ key: activeKey, signature })
      const detail = reason instanceof Error && reason.message ? ` (${reason.message})` : ''
      setError(`Svaret på bookingen var usikkert${detail} — rutinen kan allerede være oprettet. Prøv igen med uændrede felter for at genoptage samme booking, eller kontrollér rutinelisten.`)
    } finally { setBusy(false) }
  }

  const preserved = routine?.status === 'paused' ? 'Rutinen forbliver pauset efter redigering.'
    : routine?.status === 'stopped' ? 'Rutinen forbliver stoppet efter redigering.' : ''
  const modeLabel = (m: string | null | undefined) => m === 'code' ? 'Code' : m === 'chat' ? 'Chat' : m === 'system' ? 'System' : 'Ingen valgt samtale'

  return (
    <section className="routine-editor" aria-label={routine ? 'Redigér rutine' : 'Opret rutine'}>
      <header className="routine-editor-head">
        <div role="tablist" aria-label="Rutineeditor">
          <div role="tab" aria-selected="true" className="routine-editor-tab">
            {routine ? 'Redigér rutine' : 'Opret rutine'}
          </div>
        </div>
        <button type="button" className="routine-icon-button" aria-label="Luk editor" onClick={onClose}><X size={17} /></button>
      </header>
      <form className="routine-form" onSubmit={(event) => void submit(event)}>
        <div className="routine-form-intro">
          <h1>{routine ? routine.name : 'Ny rutine'}</h1>
          <p>Rutinen arbejder selvstændigt efter denne definition og skriver relevante hændelser i din inbox.</p>
        </div>
        <label>Navn<input aria-label="Navn" value={name} onChange={(e) => setName(e.target.value)} required /></label>
        <label>Instruktion<textarea aria-label="Instruktion" value={instruction} onChange={(e) => setInstruction(e.target.value)} rows={8} required /></label>
        <div className="routine-form-grid">
          {!routine || isBound || routine.capability_scope === 'system' ? (
            <label>Arbejdsområde
              <input
                aria-label="Arbejdsområde"
                value={modeLabel(routine ? (boundMode ?? routine.capability_scope) : frozenOrigin.mode)}
                readOnly
              />
            </label>
          ) : (
            <label>Arbejdsområde<select aria-label="Arbejdsområde" value={capability} onChange={(e) => setCapability(e.target.value as RoutineCapabilityScope)}>
              <option value="chat">Chat</option><option value="code">Code</option>
            </select></label>
          )}
          <label>Udløser<select aria-label="Udløser" value={trigger} onChange={(e) => setTrigger(e.target.value as RoutineTriggerKind)}>
            <option value="manual">Manuel</option><option value="schedule">Tidsplan</option>
            <option value="interval">Interval</option><option value="event">Hændelse</option>
          </select></label>
        </div>
        {trigger !== 'manual' && <label>{trigger === 'schedule' ? 'Tidsplan (cron eller HH:MM)' : trigger === 'interval' ? 'Interval (minutter)' : 'Hændelsesnavn'}
          <input
            aria-label="Udløserværdi"
            placeholder={trigger === 'schedule' ? '0 8 * * * eller 07:00' : trigger === 'interval' ? '60' : ''}
            value={triggerValue}
            onChange={(e) => setTriggerValue(e.target.value)}
          />
        </label>}
        {!routine && (
          <>
            <fieldset className="routine-inbox-options">
              <legend>Hvor skal rutinen bo?</legend>
              <p>{frozenOrigin.sessionId && frozenOrigin.mode
                ? `Fastlåst fra din aktuelle ${modeLabel(frozenOrigin.mode)}-samtale ved åbning.`
                : 'Åbn rutineoprettelse fra en aktiv Chat- eller Code-samtale.'}</p>
              <div>
                <label className="routine-check">
                  <input type="radio" name="routine-home-choice" value="CURRENT_SESSION"
                    checked={homeChoice === 'CURRENT_SESSION'} onChange={() => setHomeChoice('CURRENT_SESSION')} /> Denne samtale
                </label>
                <label className="routine-check">
                  <input type="radio" name="routine-home-choice" value="NEW_DEDICATED_SESSION"
                    checked={homeChoice === 'NEW_DEDICATED_SESSION'} onChange={() => setHomeChoice('NEW_DEDICATED_SESSION')} /> Ny dedikeret samtale
                </label>
              </div>
            </fieldset>
            <fieldset className="routine-inbox-options">
              <legend>Når rutinen udløses</legend>
              <p>Vælg eksplicit om rutinen kun må give besked, eller om den må starte arbejde.</p>
              <div>
                <label className="routine-check">
                  <input type="radio" name="routine-wake-allowed" value="notify-only"
                    checked={wakeAllowed === false} onChange={() => setWakeAllowed(false)} /> Kun besked (start ikke arbejde)
                </label>
                <label className="routine-check">
                  <input type="radio" name="routine-wake-allowed" value="start-work"
                    checked={wakeAllowed === true} onChange={() => setWakeAllowed(true)} /> Må starte arbejde
                </label>
              </div>
            </fieldset>
          </>
        )}
        {isBound && (
          <p className="routine-state-note">Rutinen er bundet til sin {modeLabel(boundMode)}-samtale. Arbejdsområde og hjem ændres ikke ved redigering.</p>
        )}
        <fieldset className="routine-inbox-options">
          <legend>Din inbox</legend>
          <p>Vælg selv hvilke hændelser der skal give en besked. Indholdet leveres aldrig til en anden samtale.</p>
          <div>
            {inboxEvents.map(([key, label]) => <label className="routine-check" key={key}>
              <input type="checkbox" checked={inboxPolicy[key] ?? false}
                onChange={(e) => setInboxPolicy((current) => ({ ...current, [key]: e.target.checked }))} /> {label}
            </label>)}
          </div>
        </fieldset>
        {preserved && <p className="routine-state-note">{preserved}</p>}
        {error && <p className="routine-error" role="alert">{error}</p>}
        <div className="routine-form-actions">
          <button type="button" className="routine-button secondary" onClick={onClose}>Annullér</button>
          {!routine && changedAfterUncertain && (
            <button type="button" className="routine-button secondary" onClick={() => {
              setBookingKey(crypto.randomUUID())
              setUncertainAttempt(null)
              setError('')
            }}>Start ny booking</button>
          )}
          <button type="submit" className="routine-button primary" disabled={busy}>
            {routine ? 'Gem ændringer' : 'Gem og aktivér'}
          </button>
        </div>
      </form>
    </section>
  )
}
