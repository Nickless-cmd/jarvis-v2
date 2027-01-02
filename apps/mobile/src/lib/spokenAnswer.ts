import { takeSpeakable } from './speechQueue'
import { stripForSpeech } from './speechText'

// Keep only the public text prefix already consumed by this acknowledged run.
// The final callback is required even if every complete sentence was sent.
export function spokenAnswer(turn:{taken:string},raw:string,final:boolean):string | undefined {
  const full = raw.replace(/<(think|thinking|reasoning)>[\s\S]*?(?:<\/\1>|$)/gi, '')
  // Et kortere genspil læses ikke op igen. En ny værktøjsrunde med et
  // andet svar skal derimod begynde forfra, selv ved samme run-id.
  if (!full.startsWith(turn.taken)) {
    if (turn.taken.startsWith(full)) return final ? '' : undefined
    turn.taken = ''
  }
  const { taken } = takeSpeakable(full, turn.taken.length, final)
  if (!final && taken === turn.taken.length) return
  const piece = full.slice(turn.taken.length, taken).replace(/(`{3}|~~~)[\s\S]*?(?:\1|$)/g, ' ')
  // Undgå at klippe midt i et link eller et stykke inline-kode.
  if (!final && (/\[[^\]]*$|\]\([^)]*$/.test(piece) || piece.split('`').length % 2 === 0)) return
  turn.taken = full.slice(0, taken)
  return stripForSpeech(piece.replace(/`[^`]*(?:`|$)/g, ' '))
}
