import { useLayoutEffect, useMemo } from 'react'
import { takeSpeakable } from '../lib/speechQueue'
import { stripForSpeech } from '../lib/speechText'
import { voiceText } from '../state/StreamContext'
import { useVoiceSender, voiceBusy, voiceDraft, voiceNeedsAttention, type Options } from './useVoiceSender'

type Reply = (delta: string, final: boolean) => void
type Turn = {
  text: string
  reply: Reply
  config: Options['config']
  session: string
  mode: Options['mode']
  waitFor: string | null
  phase: 'queued' | 'posting' | 'accepted' | 'streaming'
  abort: AbortController
  runId?: string
  timer?: ReturnType<typeof setTimeout>
  taken: string
  spoken: number
  waiting?: {text:string;reply:Reply}
  talking?: Promise<void>
  finished?: string
}

function mayWait(o: Options) {
  return o.mode === 'chat' && o.settings.vaerktoejer !== 'fuldt' && o.settings.spoergFoerst
    && o.config && o.sessions.activeId && o.stream.ejerSession === o.sessions.activeId
    && !o.offline && !o.blocked && !o.sessions.loading && !o.sessions.sessionLoadError
    && !voiceNeedsAttention(o)
}

// Ingen tekst fra historikken. Kun en kvitteret tur i denne session kan tale.
// Motorens callback skal også lukkes, hvis sidste sætning allerede er sagt.
function engineTurns({ latest, sendMessage, followup }: ReturnType<typeof useVoiceSender>) {
  let current: Turn | null = null
  let mounted = false

  function reset() {
    const turn = current
    current = null
    if (!turn) return
    clearTimeout(turn.timer)
    turn.abort.abort()
  }

  function publish(turn: Turn, delta: string, final: boolean) {
    if (turn !== current) return
    if (!delta && !final) return
    if (turn.spoken && delta) delta = ' ' + delta
    // Broen tillader 32 KiB pr. ramme og 64.000 tegn for et helt svar.
    // Giv også plads til JSON-escaping og en evt. ventebesked fra broen.
    if (turn.spoken + delta.length > 63000) {
      delta = delta.slice(0, 63000 - turn.spoken).replace(/[\uD800-\uDBFF]$/, '') + ' Resten kan du læse i samtalen.'
      final = true
    }
    turn.spoken += delta.length
    while (delta.length > 4096) {
      const cut = /[\uD800-\uDBFF]/.test(delta[4095]!) ? 4095 : 4096
      turn.reply(delta.slice(0, cut), false)
      if (turn !== current) return
      delta = delta.slice(cut)
    }
    if (final) reset()
    turn.reply(delta, final)
  }

  function draft(turn: Turn) {
    if (turn !== current) return
    voiceDraft(latest.current, turn.text, 'Tjek samtalen, inden du sender beskeden.')
    publish(turn, 'Din besked ligger i skrivefeltet.', true)
  }

  function post(turn: Turn) {
    clearTimeout(turn.timer)
    turn.phase = 'posting'
    void sendMessage(turn.text, turn.abort.signal, answer => {
      const o = latest.current
      if (turn !== current || o.config !== turn.config || o.mode !== turn.mode ||
          o.sessions.activeId !== turn.session || turn.abort.signal.aborted) return
      speak(turn,answer,true)
    }).then(receipt => {
      if (turn !== current) return
      if ('draft' in receipt) return publish(turn, 'Din besked ligger i skrivefeltet.', true)
      turn.runId = receipt.runId
      turn.phase = 'accepted'
      if (turn.waiting) {
        const {text,reply} = turn.waiting
        turn.waiting = undefined
        receive(text,reply)
      }
      // A receipt can contain the outer id. Only the bound POST or a
      // matching run can deliver its answer, even after long tool calls.
      update() // message_stop kan være set i samme frame som kvitteringen.
    }, () => publish(turn, 'Tjek i samtalen, om beskeden kom frem.', true))
  }

  function update() {
    const turn = current
    if (!turn) return
    const o = latest.current
    const { state, completed, ejerSession } = o.stream
    if (o.config !== turn.config || o.mode !== turn.mode ||
        o.sessions.activeId !== turn.session) return reset()
    if (turn.phase === 'queued') {
      if (!mayWait(o) || (turn.waitFor && state.activeRunId && turn.waitFor !== state.activeRunId)
        || state.status === 'error' || state.status === 'interrupted' || state.status === 'hung') return draft(turn)
      if (!voiceBusy(o)) post(turn)
      return
    }
    if (turn.phase === 'posting') return
    if (ejerSession !== turn.session) return
    if (state.activeRunId !== turn.runId) {
      if (state.status === 'error' || state.status === 'interrupted') publish(turn,'',true)
      return
    }

    if (state.status === 'hung' || (state.status === 'idle' && turn.phase === 'accepted')) return
    clearTimeout(turn.timer)
    turn.phase = 'streaming'
    if (state.status !== 'working' && state.status !== 'done') return publish(turn, '', true)
    const final = state.status === 'done'
    const raw = final && completed && completed.runId === turn.runId ? completed.text : voiceText(state.blocks)
    speak(turn,raw,final)
  }

  function speak(turn:Turn, raw:string, final:boolean) {
    if (turn.talking || turn.waiting) {
      if (final) turn.finished = raw
      return
    }
    const full = raw.replace(/<(think|thinking|reasoning)>[\s\S]*?(?:<\/\1>|$)/gi, '')
    // Et kortere genspil læses ikke op igen. En ny værktøjsrunde med et
    // andet svar skal derimod begynde forfra, selv ved samme run-id.
    if (!full.startsWith(turn.taken)) {
      if (turn.taken.startsWith(full)) return publish(turn, '', final)
      turn.taken = ''
    }
    const { taken } = takeSpeakable(full, turn.taken.length, final)
    if (!final && taken === turn.taken.length) return
    const piece = full.slice(turn.taken.length, taken).replace(/(`{3}|~~~)[\s\S]*?(?:\1|$)/g, ' ')
    // Undgå at klippe midt i et link eller et stykke inline-kode.
    if (!final && (/\[[^\]]*$|\]\([^)]*$/.test(piece) || piece.split('`').length % 2 === 0)) return
    turn.taken = full.slice(0, taken)
    publish(turn, stripForSpeech(piece.replace(/`[^`]*(?:`|$)/g, ' ')), final)
  }

  function receive(text: string, reply: Reply) {
    if (!mounted) return
    text = text.trim()
    if (!text) return reply('', true)
    // Et kort livstegn under ventetiden får sit eget tale-id hos begge
    // leverandører. Flyt svaret med, så opgaven hverken gentages eller glemmes.
    const active = latest.current
    if (current && current.phase !== 'queued' && current.session === active.sessions.activeId &&
        active.config === current.config && current.mode === active.mode && !voiceNeedsAttention(active) &&
        /^(?:jarvis[ ,]+)?(?:er du (?:der(?: stadig)?|stadig (?:der|i gang))|arbejder du stadig|er du færdig|hallo)[?.! ]*$/i.test(text)) {
      current.reply = reply
      reply('Jeg er her. Jeg venter stadig på svaret. ', false)
      return
    }
    if (current?.text === text) {
      // Et nyt tale-id overtager svaret, uden at gentage en mulig handling.
      if (current.reply !== reply) {
        current.reply = reply
        current.taken = ''
        current.spoken = 0
        update()
      }
      return
    }
    if (current?.phase === 'posting' && current.session === active.sessions.activeId &&
        current.config === active.config && current.mode === active.mode &&
        !voiceNeedsAttention(active) && !active.blocked && !active.offline) {
      // Keep the POST and its callback during the short acknowledgement gap.
      current.waiting = {text,reply}
      current.reply = reply
      return
    }
    // The speech provider assigns a new audio id on each interruption. Keep
    // ownership of the original POST and route its final answer to that id.
    if (current?.runId && current.session === active.sessions.activeId &&
        current.config === active.config && current.mode === active.mode &&
        active.stream.ejerSession === current.session && active.stream.state.status === 'working' &&
        !voiceNeedsAttention(active) && !active.blocked && !active.offline && !active.sessions.sessionLoadError) {
      const job = current
      const run = current.runId
      job.reply = reply
      job.spoken = 0
      const task: Promise<void> = (job.talking ?? Promise.resolve()).then(async () => {
        if (job !== current || job.abort.signal.aborted) return
        let response = ''
        try { response = stripForSpeech(await followup(text, run, job.abort.signal)) }
        catch { response = 'Jeg fik ikke svaret på det. Tjek samtalen.' }
        if (current !== job || job.talking !== task || job.abort.signal.aborted) return
        job.talking = undefined
        publish(job,response,false)
        if (job.finished !== undefined) speak(job,job.finished,true)
        else update()
      })
      job.talking = task
      return
    }
    reset()
    const o = latest.current
    if (!o.config || !o.sessions.activeId) return reply('Åbn en samtale først.', true)
    const turn: Turn = {
      text, reply, config: o.config, mode: o.mode, session: o.sessions.activeId,
      waitFor: o.stream.state.activeRunId, phase: 'queued', abort: new AbortController(),
      taken: '', spoken: 0,
    }
    current = turn
    if (voiceBusy(o) && mayWait(o)) {
      turn.timer = setTimeout(() => draft(turn), 15000)
    } else post(turn)
  }

  function mount() {
    mounted = true
    return () => { mounted = false; reset() }
  }
  return { mount, update, api: { receive, reset } }
}

export function useEngineTurn(options: Options) {
  const { latest, sendMessage, followup } = useVoiceSender(options)
  const turns = useMemo(() => engineTurns({ latest, sendMessage, followup }), [latest, sendMessage, followup])
  useLayoutEffect(turns.mount, [turns])
  useLayoutEffect(turns.update)
  return turns.api
}
