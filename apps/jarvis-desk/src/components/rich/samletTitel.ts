import { annotationFor } from '../../lib/roundAnnotations'
import { scriptStart } from './bashScript'
import type { ContentBlock, PtcChild } from '../../lib/sseProtocol'
import { bashInput, kommandoUdfald, visKommando } from './KommandoDetalje'

type Kald = Extract<ContentBlock, {type: 'tool_use'}>
type Udfald = 'ok' | 'fejl' | 'afvist' | 'afbrudt' | 'uafklaret'
type Trin = { emne: string; udfald: Udfald; fund?: boolean }

const emner: Record<string, string> = {
  read_file: 'filindhold', list_directory: 'mappe', web_fetch: 'webside',
  web_search: 'websøgning', search_files: 'filsøgning', search_memory: 'hukommelse',
  write_file: 'filskrivning', edit_file: 'filredigering',
}

// Et mønster beskriver højst ét observeret kald. Læs aldrig kildekode,
// filnavne eller rå resultater ind i overskriften.
function emne(tool: string, raw: string) {
  const name = tool.replace(/^operator_/, '')
  if (name !== 'bash') return emner[name] ?? (name === 'run_code' ? 'program' : 'værktøj')
  if (scriptStart(raw)) return 'script'
  const cmd = visKommando(raw).trim()
  const action = cmd.replace(/^cd\s+[\w./-]+\s*&&\s*/, '')
  if (/^nohup\s/.test(action)) return 'processtart'
  if (procesTjek.test(action)) return 'proces'
  // Et sammensat shell-kald beviser ikke, hvilke delkommandoer der kørte.
  if (/[;&|\n\x60]|\$\(/.test(action)) return 'kommando'
  if (/^python3?\s+[\w./-]+\s+--status(?:\s|$)/.test(action)) return 'status'
  if (/^(?:python3?|bash|sh|node)\s+[\w./-]+\.(?:py|sh|bash|m?js|cjs)(?:\s|$)/.test(action)) return 'script'
  if (/^git\s+status\b/.test(action)) return 'Git-status'
  if (/^git\s+log\b/.test(action)) return 'Git-historik'
  if (/^(?:pgrep|ps|pidof)\b/.test(action)) return 'proces'
  if (/^(?:tail|head)\b/.test(action)) return /\.log\b/.test(action) ? 'log' : 'filudsnit'
  if (/^(?:ls|find)\b/.test(action)) return 'mappe'
  return 'kommando'
}

function underkald(c: PtcChild): Trin {
  const cmd = c.commandPreview ?? ''
  const udfald = c.failureReason === 'denied' ? 'afvist' : c.failureReason === 'cancelled' ? 'afbrudt'
    : c.status === 'error' || (c.exitCode != null && c.exitCode !== 0) ? 'fejl'
    : c.status === 'done' ? 'ok' : 'uafklaret'
  const fund = c.tool === 'bash' && udfald === 'ok' && !c.previewTruncated
    && procesFund(cmd, c.exitCode, c.outputPreview)
  return { emne: emne(c.tool, cmd), udfald, fund }
}

// Et startforsøg og et observeret procesmatch er uafhængige beviser.
const procesTjek = /^(?:sleep \d+;\s*)?pgrep -af ('[\w./-]+'|[\w./-]+)(?: \|\| echo NO_PROC)?$/
function procesFund(cmd: string, exit?: number, output?: string) {
  return exit === 0 && procesTjek.test(visKommando(cmd).trim()) && /^[1-9]\d*[ \t]+\S/.test(output?.trim() ?? '')
}

function liste(values: string[]) {
  return values.length < 2 ? values.join('') : values.slice(0, -1).join(', ') + ' og ' + values.at(-1)
}

export function samletTitel(kald: Kald[], labels: Record<string, string>): string | undefined {
  // Bevar almindelige enkeltkald og ældre forløb uden konkrete kommandospor.
  if (!kald.some(b => b.ptcChildren?.some(c => c.tool === 'bash' && c.commandPreview)
      || (kald.length > 1 && b.result != null && /^(operator_)?bash$/.test(b.name) && bashInput(b).command))) return
  const trin = new Map<string, Trin>()
  for (const b of kald) {
    if (b.ptcChildren?.length) {
      for (const c of b.ptcChildren) trin.set(JSON.stringify([b.roundKey,b.id,c.id]), underkald(c))
      if (b.status === 'error' || b.anomali || b.status !== 'done') {
        trin.set(JSON.stringify([b.roundKey,b.id]), { emne: 'program', udfald: b.status === 'error' ? 'fejl' : 'uafklaret' })
      }
      continue
    }
    const shell = /^(operator_)?bash$/.test(b.name)
    const result = shell ? kommandoUdfald(b, false) : undefined
    const cmd = shell ? bashInput(b).command : ''
    const udfald = b.status === 'error' || result?.failed ? 'fejl'
      : b.status !== 'done' || b.anomali || (shell && b.result == null) ? 'uafklaret' : 'ok'
    const fund = udfald === 'ok' && !!result && !b.resultAfkortet && !result.afkortet
      && procesFund(cmd, result.exit, result.ud)
    trin.set(JSON.stringify([b.roundKey,b.id]), {emne: emne(b.name, cmd), udfald, fund})
  }
  const alle = [...trin.values()]
  const emneliste = (status: Udfald) => [...new Set(alle.filter(t => t.udfald === status).map(t => t.emne))]
  const ok = emneliste('ok')
  const label = annotationFor(labels, kald[0]!)
  // En sen etiket skal dække hele gruppen. Godtag kun den neutrale
  // sammenfatning, når samtlige emner og udfald kan efterprøves lokalt.
  if (label && kald.every(b => annotationFor(labels, b) === label) && alle.every(t => t.udfald === 'ok')
      && /^(Tjekkede|Undersøgte) /.test(label) && label.slice(label.indexOf(' ') + 1) === liste(ok)
      && !ok.includes('processtart')) return label

  const dele: string[] = []
  const start = ok.includes('processtart')
  const fund = alle.some(t => t.fund)
  // Gentagne leveringer i samme runde er allerede samlet i trin.
  // Kun gennemførte kald tæller i datidsformen, fejl vises separat.
  const flere = (emne: string) => alle.filter(t => t.emne === emne && t.udfald === 'ok').length > 1
  const other: Record<string, string> = {
    script: flere('script') ? 'Kørte flere scripts' : 'Kørte et script',
    kommando: flere('kommando') ? 'Kørte flere kommandoer' : 'Kørte en kommando',
    program: flere('program') ? 'Kørte flere programmer' : 'Kørte et program',
    værktøj: flere('værktøj') ? 'Brugte flere værktøjer' : 'Brugte et værktøj',
    filskrivning: 'Skrev til en fil', filredigering: 'Redigerede en fil', websøgning: 'Søgte på nettet',
    filsøgning: 'Søgte efter filer',
  }
  const checks = ok.filter(x => !other[x] && x !== 'processtart' && !(fund && x === 'proces'))
  if (checks.length) dele.push('Tjekkede ' + liste(checks))
  for (const x of ok) if (other[x]) dele.push(other[x]!)
  if (start) dele.push('Forsøgte at starte en proces')
  if (fund) dele.push('Fandt en kørende proces')
  const handling = liste(dele.map((s,i) => i ? s[0]!.toLowerCase() + s.slice(1) : s))
  const noter: string[] = []
  for (const status of ['fejl','afvist','afbrudt','uafklaret'] as const) {
    const hvad = liste(emneliste(status))
    if (hvad) noter.push(status === 'fejl' ? 'fejl ved ' + hvad
      : status === 'uafklaret' ? 'uafklaret udfald for ' + hvad : hvad + ' blev ' + status)
  }
  const resultat = [handling,...noter].filter(Boolean).join(' · ')
  return resultat && resultat[0]!.toUpperCase() + resultat.slice(1)
}
