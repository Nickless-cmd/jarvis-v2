import { useState } from 'react'
import { Copy, Pin, PinOff, Volume2, Check, RotateCw, History, ThumbsUp, ThumbsDown } from 'lucide-react'
import { formatRelativeTime } from '../../lib/formatTime'
import { skrivTilUdklipsholder } from '../../lib/udklipsholder'
import { MessageReaction } from './MessageReaction'
import type { MessageVote } from '../../lib/feedbackApi'

/** Action-række under en besked (opacity 0, fader ind ved hover): tid + kopiér +
 *  fastgør + læs op (+ tommel op/ned for assistent-svar, + gensend for bruger-beskeder).
 *
 *  Kopiér tager RÅ tekst og kvitterer FØRST når udklipsholderen har taget
 *  imod. Læs op bruger Web Speech Synthesis (da-DK) og siger til hvis der
 *  ingen stemmer er. Fastgør gemmer i sessionens egen liste og bliver til et
 *  anker på besked-skinnen — se `lib/fastgjorteBeskeder.ts`.
 *
 *  `onResend`, `onTogglePin` og `onVote` vises kun når de gives. */
export function MessageActions({
  text, createdAt, onResend, pinned = false, onTogglePin, onRewind, vote = null, onVote, reaction, onReaction,
}: {
  text: string
  reaction?: string
  onReaction?: (reaction: string) => Promise<boolean> | boolean | void
  createdAt?: string
  onResend?: () => void
  /**
   * Om DENNE besked er fastgjort. Kommer udefra, fordi sandheden ligger i
   * sessionens gemte liste — ikke i knappen.
   *
   * Før var det ren `useState` her: knappen farvede sig selv og glemte det ved
   * næste tegning (Bjørn 18/9-2026: «pin skal kobles til noget rigtigt»).
   */
  pinned?: boolean
  /** Udeladt = ingen pin-knap. En knap uden et sted at gemme er pynt. */
  onTogglePin?: () => void
  /**
   * Kun bruger-beskeder: spol samtalen tilbage hertil (Claude Desktop §8).
   * Beskeden og alt efter den fjernes, teksten lægges i skrivefeltet, og det
   * kan fortrydes indtil næste besked.
   */
  onRewind?: () => void
  /** Kun assistent-svar: brugerens aktuelle stemme fra serveren (`up` | `down` | null). */
  vote?: MessageVote | null
  /** Udeladt = ingen op/ned-knapper. Returnerer `false` ved netværksfejl. */
  onVote?: (vote: MessageVote) => Promise<boolean> | boolean | void
}) {
  const [copied, setCopied] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [fejl, setFejl] = useState('')

  const copy = async () => {
    setFejl('')
    // Fluebenet satte sig FØR uden at se på svaret. `writeText` returnerer et
    // løfte, og i den pakkede app blev det afvist af Electrons
    // permission-handler — så knappen kvitterede for en kopiering der aldrig
    // skete (Bjørn 18/9-2026). Nu er kvitteringen bundet til resultatet.
    if (await skrivTilUdklipsholder(text)) {
      setCopied(true)
      setTimeout(() => setCopied(false), 1400)
    } else {
      setFejl('Kunne ikke kopiere')
      setTimeout(() => setFejl(''), 2200)
    }
  }

  const readAloud = () => {
    setFejl('')
    const synth = window.speechSynthesis
    if (!synth) { setFejl('Oplæsning findes ikke her'); setTimeout(() => setFejl(''), 2200); return }
    if (speaking) { synth.cancel(); setSpeaking(false); return }
    // Ingen stemmer = ingen lyd, tavst. Det er præcis sådan «læs op» så ud da
    // Chromium manglede broen til speech-dispatcher: knappen lyste op og der
    // skete intet. Sig det i stedet.
    // Web (Chrome/Safari) henter stemmelisten asynkront: første klik ser ofte 0
    // stemmer. Uden hensyn hertil var oplæsning aldrig mulig i web-build.
    // speak() sker stadig synkront i klikket (iOS kræver det) — vi afviser kun
    // når listen er tom OG browseren ikke kan levere stemmer senere.
    if (synth.getVoices().length === 0 && !('onvoiceschanged' in synth)) {
      setFejl('Ingen stemmer installeret')
      setTimeout(() => setFejl(''), 2600)
      return
    }
    const u = new SpeechSynthesisUtterance(text)
    u.lang = 'da-DK'
    u.onend = () => setSpeaking(false)
    u.onerror = () => { setSpeaking(false); setFejl('Oplæsningen fejlede'); setTimeout(() => setFejl(''), 2200) }
    synth.cancel()
    synth.speak(u)
    setSpeaking(true)
  }

  const stem = async (ny: MessageVote) => {
    if (!onVote) return
    setFejl('')
    const ok = await onVote(ny)
    if (ok === false) {
      setFejl('Kunne ikke gemme stemme')
      setTimeout(() => setFejl(''), 2200)
    }
  }

  return (
    <div className="msg-actions">
      {onResend && (
        <button type="button" className="msg-action-btn" title="Send igen" onClick={onResend}>
          <RotateCw size={13} />
        </button>
      )}
      {onRewind && (
        <button type="button" className="msg-action-btn" title="Spol tilbage hertil" aria-label="Spol tilbage hertil" onClick={onRewind}>
          <History size={13} />
        </button>
      )}
      <button type="button" className="msg-action-btn" title="Kopiér" onClick={() => void copy()}>
        {copied ? <Check size={13} /> : <Copy size={13} />}
      </button>
      {onTogglePin && (
        <button
          type="button"
          className={`msg-action-btn ${pinned ? 'active' : ''}`}
          title={pinned ? 'Fjern fastgørelse' : 'Fastgør besked'}
          aria-pressed={pinned}
          onClick={onTogglePin}
        >
          {pinned ? <PinOff size={13} /> : <Pin size={13} />}
        </button>
      )}
      <button
        type="button"
        className={`msg-action-btn ${speaking ? 'active' : ''}`}
        title="Læs op"
        onClick={readAloud}
      >
        <Volume2 size={13} />
      </button>
      {onVote && (
        <>
          <button
            type="button"
            className={`msg-action-btn ${vote === 'up' ? 'active' : ''}`}
            title={vote === 'up' ? 'Fortryd tommel op' : 'Godt svar'}
            aria-label={vote === 'up' ? 'Fortryd tommel op' : 'Godt svar'}
            aria-pressed={vote === 'up'}
            data-feedback-vote="up"
            onClick={() => void stem('up')}
          >
            <ThumbsUp size={13} />
          </button>
          <button
            type="button"
            className={`msg-action-btn ${vote === 'down' ? 'active' : ''}`}
            title={vote === 'down' ? 'Fortryd tommel ned' : 'Dårligt svar'}
            aria-label={vote === 'down' ? 'Fortryd tommel ned' : 'Dårligt svar'}
            aria-pressed={vote === 'down'}
            data-feedback-vote="down"
            onClick={() => void stem('down')}
          >
            <ThumbsDown size={13} />
          </button>
        </>
      )}
      {onReaction && <MessageReaction placement="action" reaction={reaction} onChange={onReaction} />}
      {/* En handling der ikke lykkedes skal SIGE det. Rækken stod før og lod
          som ingenting, og så er en død knap ikke til at skelne fra en man
          ramte ved siden af. */}
      {fejl && <span className="msg-action-fejl" role="status">{fejl}</span>}
      {createdAt && <span className="msg-time">{formatRelativeTime(createdAt)}</span>}
    </div>
  )
}
