import { createSpeechQueue } from './useSpeechPlayer'
import type { ApiConfig } from './types'

let cancel: (() => void) | undefined

export function stopReading(): void {
  cancel?.()
}

/** Første lydkilde returneres ved start. onProvider følger også et senere
 * skift til dansk enhedsoplæsning, fx ved en dekoderfejl midt i et svar. */
export function readAloud(
  config: ApiConfig | null,
  markdown: string,
  onDone: () => void,
  onProvider?: (provider: string) => void,
): Promise<'jarvis' | 'device' | 'none'> {
  stopReading()
  return new Promise(resolve => {
    let lastProvider = ''
    let ended = false
    const finish = () => {
      if (ended) return
      ended = true
      if (cancel === stop) cancel = undefined
      resolve('none')
      onDone()
    }
    const queue = createSpeechQueue(config, finish, provider => {
      if (!provider || ended || provider === lastProvider) return
      lastProvider = provider
      resolve(provider === 'device' ? 'device' : 'jarvis')
      onProvider?.(provider)
    }, () => {}, finish)
    const stop = () => { queue.stop(); finish() }
    cancel = stop
    queue.enqueue(markdown)
    queue.finish()
  })
}
