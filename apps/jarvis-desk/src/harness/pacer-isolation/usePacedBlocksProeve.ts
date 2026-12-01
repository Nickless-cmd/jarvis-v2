/**
 * PRØVE-ERSTATNING for `lib/usePacedBlocks` — kun aktiv under `vite.proeve.config.ts`.
 *
 * Produktionen er urørt: konfigurationen erstatter kun modulopløsningen af `lib/usePacedBlocks` i selve
 * prøve-serveren. Varianten vælges ved sideindlæsning (`?pace=h80` eller `code`/`chat`):
 *
 *   code → den rigtige `usePacedBlocks` fra main (33 ms-tick), uændret
 *   ingen → ingen pacing (referencen: runtime-livscyklussen uden pacerens projektion)
 *   h80  → H (fastholdt tempo) ved 80 %: SAMME motor og konfiguration som i `fart-lab` (se `valgt.mjs`)
 *
 * H-varianten har samme skelet som main-hooken (ét samlet mål over alle tekstblokke, cursor, `live`-kanten,
 * en pacing der fortsætter efter `message_stop`), men uret er `advance(holdCfg(0.8), …)` i en rAF-løkke.
 * Intet her kender rundelinjer, runder eller fold: målet er tekststrengen, og uret går uanset hvad der sker i DOM'en.
 * Det er det prøven skal vise.
 *
 * Telemetri til `window.__pace` (én post pr. frame mens der er tekst): { t, shown, target, rate, fade }
 * (fade = `--pace-fade-ms` som MessageRow har skrevet på `.msg-jarvis-wrap`).
 */
import { useEffect, useRef, useState } from 'react'
import type { ContentBlock } from '../../lib/sseProtocol'
import { usePacedBlocks as hovedHook } from '../../lib/usePacedBlocks'
import { codeVisibleBlocks } from '../../lib/codeTurnPresentation'
import { advance, holdCfg, startClock, type Clock } from './candidates.mjs'

const FART = 0.8
const paceParam = new URLSearchParams(location.search).get('pace')
const variant = paceParam === 'h80' ? 'h80' : paceParam === 'ingen' ? 'ingen' : 'main'
const CFG = holdCfg(FART)

function usePacedBlocksH80(blocks: ContentBlock[], live: boolean, rateUd?: { current: number }): ContentBlock[] {
  const textIndices = blocks.flatMap((b, i) => (b?.type === 'text' ? [i] : []))
  const target = textIndices.map((i) => (blocks[i] as Extract<ContentBlock, { type: 'text' }>).text).join('')

  const [cursor, setCursor] = useState<{ key: string; shown: string }>({ key: '', shown: '' })
  const cursorRef = useRef(cursor)
  cursorRef.current = cursor

  const liveRef = useRef(false)
  if (live && textIndices.length > 0) liveRef.current = true
  const harVaeretLive = liveRef.current

  const generation = useRef(0)
  const forrigeLive = useRef(live)
  if (forrigeLive.current !== live) {
    forrigeLive.current = live
    if (live) generation.current += 1
  }
  const key = String(generation.current)
  const active = textIndices.length > 0 && target.length > 0 && (live || harVaeretLive)

  const latest = useRef({ active, target, key })
  latest.current = { active, target, key }

  const clockRef = useRef<Clock>(startClock())
  const klokkeKey = useRef<string | null>(null)
  if (klokkeKey.current !== key) {
    klokkeKey.current = key
    clockRef.current = startClock()
  }
  const loop = useRef(0)

  const shownNu = cursor.key === key && target.startsWith(cursor.shown) ? cursor.shown : ''

  // Starter løkken når der er noget at vise, og igen når mere tekst ankommer efter en stilstand
  // (som `useMotor` i fart-lab: `lastFrame` sættes ved aktivering).
  useEffect(() => {
    if (!active || loop.current || cursorRef.current.shown.length >= target.length) return
    clockRef.current.lastFrame = performance.now()
    const tik = (now: number) => {
      const cur = latest.current
      if (!cur.active) {
        loop.current = 0
        return
      }
      const delvist = cursorRef.current
      const vist = cur.target.startsWith(delvist.shown) && delvist.key === cur.key ? delvist.shown : ''
      const o = advance(CFG, clockRef.current, now, cur.target.length, vist.length)
      clockRef.current = o.clock
      if (rateUd) rateUd.current = o.clock.rate
      if (o.step > 0) {
        let end = Math.min(cur.target.length, vist.length + o.step)
        const kode = cur.target.charCodeAt(end - 1)
        if (end < cur.target.length && kode >= 0xd800 && kode <= 0xdbff) end++
        const next = { key: cur.key, shown: cur.target.slice(0, end) }
        cursorRef.current = next
        setCursor(next)
      }
      loop.current = cursorRef.current.shown.length < cur.target.length ? requestAnimationFrame(tik) : 0
    }
    loop.current = requestAnimationFrame(tik)
  }, [active, target.length, rateUd])
  useEffect(
    () => () => {
      cancelAnimationFrame(loop.current)
      loop.current = 0
    },
    [],
  )

  if (!active) return blocks
  if (shownNu === target) return blocks
  let resterende = shownNu.length
  return blocks.map((block) => {
    if (block?.type !== 'text') return block
    const antal = Math.min(resterende, block.text.length)
    resterende -= antal
    return { ...block, text: block.text.slice(0, antal) } as ContentBlock
  })
}

type W = Window & { __pace?: unknown[] }

/** Samme telemetri for begge varianter: en frame-sampler der kun læser, aldrig styrer. */
function useTelemetri(blocks: ContentBlock[], vist: ContentBlock[], rateUd?: { current: number }) {
  const laengde = (bs: ContentBlock[]) => bs.flatMap((b) => (b?.type === 'text' ? [b.text] : [])).join('').length
  const seneste = useRef({ shown: 0, target: 0, kilde: '', synlig: '' })
  // Hvad RaekkeTranskript faktisk får at se: samme `codeVisibleBlocks` som MessageRow bruger. Pr. blok: t=tool_use, k=tænkning, s=tekst;
  // store bogstaver = kilden, `D` = tool_use med roundComplete. Bruges til at måle hvor længe livscyklussen holdes tilbage.
  const kode = (bs: ContentBlock[]) => bs.map((b) => (b?.type === 'tool_use' ? (b.roundComplete ? 'D' : b.status === 'running' || b.status == null ? 'r' : 'd') : b?.type === 'thinking' ? 'k' : b?.type === 'text' ? 's' : '?')).join('')
  seneste.current = { shown: laengde(vist), target: laengde(blocks), kilde: kode(blocks), synlig: kode(codeVisibleBlocks(blocks, vist)) }
  useEffect(() => {
    const w = window as W
    w.__pace ??= []
    let raf = 0
    const tik = () => {
      const s = seneste.current
      if (s.target > 0) {
        w.__pace!.push({
          t: performance.now(),
          shown: s.shown,
          target: s.target,
          rate: rateUd?.current ?? 0,
          kilde: s.kilde,
          synlig: s.synlig,
          fade: parseFloat(document.querySelector<HTMLElement>('.msg-jarvis-wrap')?.style.getPropertyValue('--pace-fade-ms') || '0'),
        })
      }
      raf = requestAnimationFrame(tik)
    }
    raf = requestAnimationFrame(tik)
    return () => cancelAnimationFrame(raf)
  }, [rateUd])
}

// Valgt ÉN gang ved modulindlæsning (siden genindlæses ved variantskifte), så hook-rækkefølgen aldrig ændres mellem renders.
// `ingen` = ingen pacing: den uforstyrrede livscyklus som reference (kun måling, aldrig en løsning).
const ingenPacing = (blocks: ContentBlock[]) => blocks
const brugHook = variant === 'h80' ? usePacedBlocksH80 : variant === 'ingen' ? ingenPacing : hovedHook

export function usePacedBlocks(blocks: ContentBlock[], live: boolean, rateUd?: { current: number }): ContentBlock[] {
  const vist = brugHook(blocks, live, rateUd)
  useTelemetri(blocks, vist, rateUd)
  return vist
}
