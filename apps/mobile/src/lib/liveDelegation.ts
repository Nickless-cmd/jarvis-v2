// Shared by the native and browser WebRTC transports. No platform imports.
type Phase = 'connecting' | 'listening' | 'thinking' | 'speaking'
type EngineHandler = (text:string, reply:(delta:string, final:boolean)=>void)=>void

type Handlers = {
  send: (packet: object) => void
  receive: EngineHandler
  state: (phase: Phase) => void
  caption: (role: 'user' | 'agent', text: string) => void
  failed: (reason: string) => void
}

type Span = { text: string; end: number }
type Request = { id: string; offset: number; extended:boolean }
type Job = { id: string; quiet: boolean; answered: boolean }
type Update = 'thinking' | 'commentary'
const span = (): Span => ({ text: '', end: -1 })
const ms = (n: unknown): n is number => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0
const validId = (id: unknown): id is string => typeof id === 'string' && !!id.trim() && id.length <= 512

// Live has no transcript-done or playback-done event. Use audio timestamps to
// group fragments, and a short grace period for late delivery around a request.
// https://developers.openai.com/api/docs/guides/live-conversations
const GAP_MS = 1800
const SETTLE_MS = 240
const MISSING_MS = 1400
const STALE_MS = 4500

// Each Live context append permits 500 tokens. A conservative UTF-8 byte
// bound also works for emoji and unbroken text without a tokenizer on device.
function byteLength(char: string) {
  const n = char.codePointAt(0)!
  return n < 128 ? 1 : n < 2048 ? 2 : n < 65536 ? 3 : 4
}

export function* pieces(text: string) {
  let part = ''
  let bytes = 0
  for (const char of text) {
    const size = byteLength(char)
    if (bytes + size > 480) {
      const cut = part.lastIndexOf(' ')
      if (cut > part.length / 2) {
        yield part.slice(0, cut)
        part = part.slice(cut)
        bytes = 0
        for (const c of part) bytes += byteLength(c)
      } else {
        yield part
        part = ''
        bytes = 0
      }
    }
    part += char
    bytes += size
  }
  if (part) yield part
}

export function resumedCommentary(send:(packet:object)=>void, text:string) {
  for (const content of pieces(text)) send({type:'session.commentary.append', delegation_id:null, content})
}

export function createLiveDelegation(handlers: Handlers) {
  const events = new Set<string>()
  const delegations = new Set<string>()
  let input = span()
  let output = span()
  let consumed = -1
  let lastFrameStart = -1
  let pending: Request | null = null
  let job: Job | null = null
  let settleTimer: ReturnType<typeof setTimeout> | undefined
  let speechTimer: ReturnType<typeof setTimeout> | undefined
  let serial = 0
  let stopped = false
  let silent = false
  let phase: Phase = 'connecting'

  function state(next: Phase) {
    if (stopped || phase === next) return
    phase = next
    handlers.state(next)
  }

  function rest() {
    state(pending || (job && !job.quiet) ? 'thinking' : 'listening')
  }

  function stop() {
    stopped = true
    clearTimeout(settleTimer)
    clearTimeout(speechTimer)
    pending = job = null
    input = output = span()
    events.clear()
    delegations.clear()
  }

  function fail() {
    if (stopped) return
    stop()
    handlers.failed('Liveforbindelsen blev afbrudt. Tjek samtalen, før du prøver igen.')
  }

  function append(type: Update, delegation_id: string, content: string) {
    if (stopped) return
    try {
      handlers.send({ type: 'session.' + type + '.append', event_id: 'jarvis_live_' + ++serial, delegation_id, content })
    } catch { fail() }
  }

  function interrupt() {
    if (stopped) return
    clearTimeout(speechTimer)
    clearTimeout(settleTimer)
    consumed = Math.max(consumed, input.end, pending?.offset ?? -1)
    pending = null
    input = output = span()
    silent = true
    if (job) job.quiet = true
    // RTC mutes playback and owns the single stop-speaking instruction.
    state('listening')
  }

  function delegate() {
    if (stopped || !pending) return
    const { id, offset } = pending
    pending = null
    const text = input.text.trim()
    const fresh = input.text.length <= 12000 && input.end > consumed && offset >= input.end && offset - input.end <= STALE_MS
    consumed = offset
    input = span()
    if (!fresh || !text || /^[.,?!…\s]+$/.test(text)) {
      // Neither the delegation metadata nor the assistant transcript is an
      // instruction from the user. Never retry a previous action as fallback.
      if (!job) append('commentary', id, 'Bed brugeren gentage sit spørgsmål. Der mangler en tydelig ny besked.')
      rest()
      return
    }

    const own: Job = { id, quiet: false, answered: false }
    job = own
    state('thinking')
    try {
      handlers.receive(text, (delta, final) => {
        if (stopped || job !== own) return
        if (delta.trim()) {
          own.answered = true
          for (const part of pieces(delta)) {
            if (stopped || job !== own) return
            append(own.quiet ? 'thinking' : 'commentary', id, part)
          }
        }
        if (!final || job !== own) return
        if (!own.answered) append('thinking', id, 'Der kom ingen ny svartekst. Bekræft ingen handling.')
        job = null
        if (phase !== 'speaking') rest()
      })
    } catch { fail() }
  }

  function schedule() {
    clearTimeout(settleTimer)
    settleTimer = setTimeout(delegate, input.text.trim() ? SETTLE_MS : MISSING_MS)
  }

  function request(packet: any) {
    const { delegation, offset_ms: offset } = packet
    if (delegation?.target !== 'client' || !validId(delegation.id) || !ms(offset) || delegations.has(delegation.id)) return
    delegations.add(delegation.id)
    // Live may stamp the request at the *start* of the last 200 ms
    // audio frame. Only accept that exact boundary, never a stale offset.
    const end = offset === lastFrameStart && input.end-offset===200 ? input.end : offset
    if (offset <= consumed || end < input.end || (pending && end <= pending.offset)) return
    pending = { id: delegation.id, offset:end, extended:end!==offset }
    state('thinking')
    schedule()
  }

  function transcript(packet: any, user: boolean) {
    const { start_ms: start, end_ms: end, delta } = packet
    if (!ms(start) || !ms(end) || end <= start || typeof delta !== 'string' || !delta) return
    if (!user) {
      if (silent) return
      if (start - output.end > GAP_MS) output = span()
      output = { text: (output.text + delta).slice(-2000), end }
      handlers.caption('agent', output.text)
      state('speaking')
      clearTimeout(speechTimer)
      speechTimer = setTimeout(rest, 1000)
      return
    }

    // The WebRTC microphone is the only source allowed to trigger a send.
    // Ignore app-provided context and already consumed audio, even on replay.
    if (packet.client_event_id != null || start < consumed) return
    // A standalone space can be timestamped *after* the delegation.
    // Keep word separation without advancing the last spoken timestamp.
    if (!delta.trim()) {
      if (input.text && !input.text.endsWith(' ')) input.text += ' '
      return
    }
    if (/^[.,?!…\s]+$/.test(delta) && input.text && start-input.end<=GAP_MS) {
      input.text = (input.text.trimEnd()+delta.trim()).slice(0,12001)
      return
    }
    if (pending && !pending.extended && start===pending.offset && end-start===200 && input.end===start) {
      pending.offset=end
      pending.extended=true
    } else if (pending && end > pending.offset) {
      // The speaker continued or corrected the request. Don't send a prefix.
      clearTimeout(settleTimer)
      pending = null
    }
    lastFrameStart = input.end>=0 && start-input.end<=GAP_MS ? start : -1
    if (start - input.end > GAP_MS) input = span()
    input = { text: (input.text + delta).slice(0, 12001), end: Math.max(input.end, end) }
    handlers.caption('user', input.text)
    silent = false
    // A check-in while Jarvis works is not a request to discard his answer.
    clearTimeout(speechTimer)
    if (pending) schedule()
    rest()
  }

  function event(packet: any) {
    if (stopped || !packet) return
    if (packet.type === 'error' || packet.type === 'session.closed') return fail()
    if (packet.type === 'session.started') return rest()
    if (!validId(packet.event_id) || events.has(packet.event_id)) return
    switch (packet.type) {
      case 'session.delegation.created':
        events.add(packet.event_id)
        return request(packet)
      case 'session.input_transcript.delta':
      case 'session.output_transcript.delta':
        events.add(packet.event_id)
        return transcript(packet, packet.type === 'session.input_transcript.delta')
    }
  }

  return { event, interrupt, stop }
}
