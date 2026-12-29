/**
 * Hvornår er en ytring slut, og hvornår bliver han afbrudt?
 *
 * Begge dele afgøres af ét tal: mikrofonens niveau i dB. Regnestykket ligger
 * her — uden timere, uden optager, uden React — så det kan afprøves med tal i
 * stedet for med en stemme i et rum.
 *
 * Niveauet SKAL hentes med `recorder.getStatus()`. Status-tilbagekaldet på
 * `useAudioRecorder` bærer ikke metering; det fyrer først når optagelsen
 * SLUTTER. Hænderfri var bygget på det tilbagekald, og derfor stoppede den
 * aldrig af sig selv: hverken stilheds-grænsen eller maks-længden lå et sted
 * der nogensinde blev kaldt.
 */

/** Måleren kommer i dB (-160..0). Tale ligger typisk mellem -45 og -10, så det
 *  er DET spænd der skal fylde skalaen — ikke hele registret, hvor almindelig
 *  tale ville se ud som næsten ingenting. */
export function levelFromDb(db: number): number {
  if (!Number.isFinite(db)) return 0
  return Math.max(0, Math.min(1, (db + 48) / 38))
}

export interface SpeechWatch {
  /** Har der overhovedet været tale endnu? */
  sawSpeech: boolean
  onset?: number
  /** Tidspunkt hvor stilheden begyndte. null = ikke stille.
   *  Sentinel'en er null og ikke 0, fordi 0 også er et gyldigt tidspunkt — en
   *  test der begyndte ved tiden 0 opførte sig som om intet var begyndt. */
  quietSince: number | null
}

export const freshWatch = (): SpeechWatch => ({ sawSpeech: false, quietSince: null })

export interface UtteranceOpts {
  /** Over dette regnes lyden som tale. */
  speechDb: number
  /** Kræv sammenhængende tale før et enkelt klik kan udløse et svar. */
  onsetMs?: number
  /** Så lang en pause afslutter ytringen. */
  silenceMs: number
}

/**
 * Er ytringen slut? Kræver at der HAR været tale først — ellers ville en
 * tavshed inden man overhovedet er begyndt at tale afslutte turen med det
 * samme, og man ville aldrig nå at sige noget.
 */
export function utteranceStep(
  w: SpeechWatch, db: number, now: number, o: UtteranceOpts,
): { watch: SpeechWatch; ended: boolean } {
  if (Number.isFinite(db) && db > o.speechDb) {
    const onset = w.onset ?? now
    if (!w.sawSpeech && now - onset < (o.onsetMs ?? 0)) {
      return { watch: { ...w, onset }, ended: false }
    }
    return { watch: { sawSpeech: true, quietSince: null }, ended: false }
  }
  if (!w.sawSpeech) return { watch: w.onset === undefined ? w : freshWatch(), ended: false }
  const since = w.quietSince ?? now
  return { watch: { sawSpeech: true, quietSince: since }, ended: now - since >= o.silenceMs }
}

export interface LoudWatch {
  /** Tidspunkt hvor den vedvarende lyd begyndte. null = ikke i gang. */
  loudSince: number | null
}

export const freshLoud = (): LoudWatch => ({ loudSince: null })

export interface BargeOpts {
  /** Skal ligge HØJERE end tale-grænsen: mikrofonen hører også Jarvis' egen
   *  stemme fra højttaleren, og et enkelt smæld må ikke afbryde ham. */
  bargeDb: number
  /** Hvor længe der skal tales i træk. Et host eller en dør er kortere. */
  holdMs: number
}

/** Bliver han talt hen over? Kræver vedvarende lyd, ikke et enkelt udbrud. */
export function bargeStep(
  w: LoudWatch, db: number, now: number, o: BargeOpts,
): { watch: LoudWatch; hit: boolean } {
  if (!Number.isFinite(db) || db < o.bargeDb) return { watch: { loudSince: null }, hit: false }
  const since = w.loudSince ?? now
  return { watch: { loudSince: since }, hit: now - since >= o.holdMs }
}

/** En mulig afbrydelse skal overleve, at den aktuelle afspiller dæmpes.
 * Androids VOICE_COMMUNICATION kan have ekkoannullering, men det er ikke
 * garanteret på alle telefoner og lydruter. Et dB-tal alene er ikke bevis. */
export const BARGE_POLL_MS = 60

export function createBargeDetector(duck: (quiet: boolean) => boolean) {
  let watch = freshLoud()
  let probe: { onset: number; at: number; before: number; strong: number } | null = null
  let echo = -70
  let retryAfter = 0
  let initialized = false
  let stopped = false

  const restore = () => {
    if (probe) duck(false)
    probe = null
    watch = freshLoud()
  }
  return {
    stop() {
      stopped = true
      restore()
    },
    /** Returnér begyndelsen af ytringen, ikke tidspunktet for bekræftelsen. */
    sample(db: number, now: number): number | null {
      if (stopped) return null
      if (!Number.isFinite(db)) { restore(); return null }
      if (!initialized) {
        initialized = true
        // Et vedvarende støjgulv når mikrofonen åbnes er ikke en afbrydelse.
        echo = Math.max(-70, db)
        return null
      }
      if (probe) {
        // maxAmplitude rummer hele perioden siden sidste aflæsning.
        // Kassér første periode med højttalerens hale.
        const ms = now - probe.at
        if (ms < 2 * BARGE_POLL_MS - 10) return null
        if (db >= Math.max(-40, probe.before - 11)) probe.strong++
        if (probe.strong >= 2 && ms <= 400) {
          const onset = probe.onset
          stopped = true
          // Hold afspilleren dæmpet indtil ejeren har stoppet den.
          return onset
        }
        if (ms >= 3 * BARGE_POLL_MS - 10) {
          // Faldt niveauet med afspilningen? Lær ekkoets niveau, så vi
          // ikke dæmper den samme stemme igen og igen.
          echo = Math.max(echo, probe.before)
          retryAfter = now + 360
          restore()
        }
        return null
      }
      const gate = Math.max(-35, echo + 7)
      if (now < retryAfter || db < gate) {
        // Lad ekkoestimatet falde efter pauser, også ved skift til headset.
        const target = Math.max(-70, db)
        echo += (target - echo) * (target < echo ? 0.08 : 0.18)
        watch = freshLoud()
        return null
      }
      const step = bargeStep(watch, db, now, { bargeDb: gate, holdMs: BARGE_POLL_MS - 8 })
      watch = step.watch
      if (step.hit && watch.loudSince !== null) {
        if (duck(true)) probe = { onset: watch.loudSince, at: now, before: db, strong: 0 }
        else watch = freshLoud() // systemstemme uden volumenstyring: tryk for at afbryde
      }
      return null
    },
  }
}

/** En ren gentagelse af Jarvis' ord efter en afbrydelse må ikke starte
 * et nyt svar. Enkeltord som "stop" skal fortsat kunne stå alene. */
export function isPlaybackEcho(transcript: string, spoken: string): boolean {
  const words = (value: string) => value.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []
  const heard = words(transcript)
  return heard.length >= 2 && (' ' + words(spoken).join(' ') + ' ').includes(' ' + heard.join(' ') + ' ')
}
