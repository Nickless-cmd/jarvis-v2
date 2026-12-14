/**
 * Paces Code Modes tekst med H (fastholdt tempo) ved 80 % — standardpacingen i Code Mode (godkendt visuelt 1/12-2026).
 *
 * Samme skelet som `usePacedBlocks` (ét samlet mål over alle tekstblokke, cursor, `live`-kanten, pacing der fortsætter efter `message_stop`, en
 * persisteret besked vises straks), men uret er motoren i `paceHoldMotor` (`holdCfg(0.8)`) i en rAF-løkke. Tempoet er fast og reagerer ikke på
 * pakkestørrelser; ordanimationen følger `rateUd` som før (`clock.rate`, uden ekstra faktor). Ingen kunstige pauser eller indhentning.
 * Chat Mode bruger fortsat `useChatPacedBlocks`; `usePacedBlocks` bevares som reference for harnessen.
 */
import { useEffect, useRef, useState } from 'react'
import type { ContentBlock } from './sseProtocol'
import { advance, holdCfg, startClock, type Clock } from './paceHoldMotor.mjs'

const CFG = holdCfg(0.8)

export function usePacedBlocksH80(blocks: ContentBlock[], live: boolean, rateUd?: { current: number }): ContentBlock[] {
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
    const tik = (frameTid: number) => {
      // rAF-tidsstemplet og `performance.now()` deler uret i en browser. I miljøer hvor de ikke gør (fx jsdom) falder vi tilbage på
      // `performance.now()`, så uret aldrig står stille på grund af en forskudt tidsakse.
      const now = Math.abs(frameTid - (clockRef.current.lastFrame ?? frameTid)) > 1000 ? performance.now() : frameTid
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
