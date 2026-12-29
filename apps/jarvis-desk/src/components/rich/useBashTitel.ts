import { scriptStart } from './bashScript'
import { useCallback, useState } from 'react'
import type { ContentBlock } from '../../lib/sseProtocol'
import { egenBeskrivelse } from '../../lib/toolRound'
import { bashInput, kommandoUdfald, visKommando } from './KommandoDetalje'
import { bashHandling } from './KaldFold'
import { titelTegn } from './titelTegn'

type Kald = Extract<ContentBlock, { type: 'tool_use' }>
type Trin = { id: string; aktiv: boolean; kommando: string; beskrivelse?: string }
type Position = { runde: string; vist: Set<string>; id?: string; kommando?: boolean }

export function kortKommando(raw: string, plads: number) {
  const sikker = visKommando(raw).trim().replace(/\s*\n\s*/g, ' ↵ ')
  return forkort(sikker, plads)
}

function forkort(sikker: string, plads: number) {
  const tegn = titelTegn(sikker)
  if (tegn.length <= plads) return sikker
  const hale = Math.floor(plads * 0.4)
  return tegn.slice(0, plads - hale - 1).join('') + '…' + tegn.slice(-hale).join('')
}

// Kun observerede kald. En kommandotekst dokumenterer ikke ekstra trin.
// Hold aldrig et tidligere program i live efter afslutning eller overdragelse.
function observerede(kald: Kald[], runde: string) {
  const trin: Trin[] = []
  for (const b of kald) {
    if (b.roundKey !== runde || !b.id || b.registeredPresentation || b.anomali || b.roundComplete) continue
    if (b.name === 'bash' || b.name === 'operator_bash') {
      // working_step annoncerer allerede før godkendelse. Vent på output
      // bundet til kald og run, eller et faktisk resultat for stille kald.
      if (b.status === 'error') return null
      const aktiv = b.status === 'running' && b.result == null && (b.liveOutputSeq ?? 0) > 0
      if (!aktiv && (b.status !== 'done' || b.result == null)) continue
      if (!aktiv && kommandoUdfald(b, false).failed) return null
      const input = bashInput(b)
      if (!input.command.trim()) continue
      trin.push({ id: JSON.stringify([b.id]), aktiv, kommando: input.command,
        beskrivelse: egenBeskrivelse(b.name, input) })
      continue
    }
    if (!['run_code', 'operator_run_code'].includes(b.name) || b.status !== 'running') continue
    for (const c of b.ptcChildren ?? []) {
      if (c.status === 'error' || c.failureReason || (c.exitCode != null && c.exitCode !== 0)) return null
      if (c.tool !== 'bash' || !c.commandPreview?.trim() || !c.id) {
        if (c.status === 'running') return null
        continue
      }
      if (c.status === 'running' || c.status === 'done') {
        trin.push({ id: JSON.stringify([b.id, c.id]), aktiv: c.status === 'running', kommando: c.commandPreview,
          beskrivelse: egenBeskrivelse(b.name, b.input, b.partialJson) })
      }
    }
  }
  return trin
}

export function useBashTitel(kald: Kald[], aktiv: boolean, plads: number, forklaring: string) {
  const key = aktiv ? kald.at(-1)?.roundKey ?? '' : ''
  const data = key ? observerede(kald, key) : null
  const runde = data ? key : ''
  const trin = data ?? []
  const [pos, setPos] = useState<Position>({ runde: '', vist: new Set() })
  const ny = pos.runde !== runde
  // Ved genåbning er allerede færdige trin historik. Ved live opdateringer
  // får aktive trin førsteret, også hvis et tidligere trin stadig skrives.
  const vist = ny ? new Set(trin.filter(t => !t.aktiv).map(t => t.id)) : pos.vist
  const valgt = trin.find(t => t.aktiv && !vist.has(t.id))
    ?? trin.find(t => t.aktiv && t.id === pos.id) ?? trin.find(t => t.aktiv) ?? trin.find(t => !vist.has(t.id))
  const id = valgt?.id
  const kommando = !ny && id === pos.id && (pos.kommando || (!!id && vist.has(id)))
  if (ny || id !== pos.id) {
    const afbrudt = !ny && pos.id && !vist.has(pos.id) ? pos.id : undefined
    setPos({ runde, vist: afbrudt ? new Set(vist).add(afbrudt) : vist, id })
  }
  const videre = useCallback(() => {
    if (!id) return
    setPos(p => {
      if (p.runde !== runde || p.id !== id || p.vist.has(id)) return p
      if (!p.kommando) return { ...p, kommando: true }
      return { ...p, vist: new Set(p.vist).add(id) }
    })
  }, [runde, id])
  if (!valgt) return
  const hel = visKommando(valgt.kommando).trim()
  // Python -u ligner et brugerflag for maskeringen. Udled kun den
  // tilladte scriptoverskrift før maskering af almindelige kommandoer.
  const script = scriptStart(valgt.kommando)
  const handling = bashHandling(hel)
  const beskrivelse = visKommando(valgt.beskrivelse || (kald.length === 1 ? forklaring : ''))
  return {
    tekst: kommando ? (script ? forkort(script, plads) : kortKommando(valgt.kommando, plads))
      : script ? (visKommando(valgt.beskrivelse ?? '') || 'Kør script')
      : handling || beskrivelse || 'Bash-kommando',
    kommando,
    videre: vist.has(valgt.id) ? undefined : videre,
  }
}
