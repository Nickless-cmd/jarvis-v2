import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, fireEvent } from '@testing-library/react'
import { readFileSync, readdirSync } from 'node:fs'
import { resolve, join, dirname } from 'node:path'
import ts from 'typescript'
import { RAEKKE_KEY } from '../../lib/visningsPref'

/**
 * Godkendelses-kortet: ÉT sted der tegner det, og hver flade der kan sende
 * skal både kunne SVARE og FINDES SVARET IGEN.
 *
 * 30/11-2026 — VAGTEN FULGTE FILER, IKKE RENDER-KÆDEN.
 *
 * Den målte om `HistoriskGodkendelse` stod i samme fil som `Composer`. Da
 * transskriptet flyttede fra `CodeView` til `CodeMessageRows`, blev svaret
 * flyttet med — men filen `CodeView.tsx` havde det stadig ikke, og vagten
 * meldte rødt på en flade der var helt i orden. Den målte placering, ikke
 * evne. Bjoern: «lad vagten foelge den faktiske render-kaede».
 *
 * Derfor: kaeden foelges gennem imports fra hver flade, og de to evner
 * maales som ADFAERD — kortet kan besvares, og historikken bliver staaende.
 * Den statiske del bevarer den ene egenskab der ER strukturel: `ApprovalCard`
 * maa kun tegnes af `GodkendelsesKort`, ellers kan en flade komme til at
 * mangle det, praecis som chat-fladen gjorde.
 */
const SRC = resolve(__dirname, '../..')
const VIEWS = join(SRC, 'views')

function tsxFiler(mappe: string): string[] {
  return readdirSync(mappe, { withFileTypes: true }).flatMap((d) => {
    const p = join(mappe, d.name)
    if (d.isDirectory()) return tsxFiler(p)
    return d.name.endsWith('.tsx') && !d.name.includes('.test.') ? [p] : []
  })
}

function jsxNavne(fil: string): string[] {
  const kilde = ts.createSourceFile(fil, readFileSync(fil, 'utf-8'),
    ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX)
  const ud: string[] = []
  const gaa = (n: ts.Node) => {
    if (ts.isJsxSelfClosingElement(n) || ts.isJsxOpeningElement(n)) ud.push(n.tagName.getText())
    ts.forEachChild(n, gaa)
  }
  gaa(kilde)
  return ud
}

/** Relative imports fra en fil, som absolutte stier (uden extension). */
function relativeImports(fil: string): string[] {
  const kilde = ts.createSourceFile(fil, readFileSync(fil, 'utf-8'),
    ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX)
  const ud: string[] = []
  const gaa = (n: ts.Node) => {
    if (ts.isImportDeclaration(n) && ts.isStringLiteral(n.moduleSpecifier)) {
      const m = n.moduleSpecifier.text
      if (m.startsWith('.')) ud.push(resolve(dirname(fil), m))
    }
    ts.forEachChild(n, gaa)
  }
  gaa(kilde)
  return ud
}

/** Følger render-kæden fra en flade og svarer på om et JSX-navn nås. */
function naarKomponent(startFil: string, navn: string): boolean {
  const set = new Set<string>()
  const koe = [startFil]
  while (koe.length) {
    const fil = koe.shift()!
    for (const kandidat of [fil, `${fil}.tsx`, join(fil, 'index.tsx')]) {
      if (set.has(kandidat)) continue
      try {
        readFileSync(kandidat, 'utf-8')
      } catch { continue }
      set.add(kandidat)
      if (jsxNavne(kandidat).includes(navn)) return true
      koe.push(...relativeImports(kandidat))
    }
  }
  return false
}

// ── mock: stream + settings ────────────────────────────────────────────────
const stream = vi.hoisted(() => ({
  pending: null as null | Record<string, unknown>,
  approved: [] as string[],
  denied: [] as string[],
}))
vi.mock('../../hooks/useStream', () => ({
  useStream: () => ({
    pendingApproval: stream.pending,
    approve: (id: string) => { stream.approved.push(id) },
    deny: (id: string) => { stream.denied.push(id) },
  }),
}))
vi.mock('../../hooks/useSettings', () => ({
  useSettings: () => ({
    settings: { apiBaseUrl: 'http://x', authToken: 't' },
    auth: { role: 'owner', display_name: 'Bjørn' },
    isConfigured: true,
    update: async () => {},
  }),
}))

import { GodkendelsesKort } from './GodkendelsesKort'
import { CodeMessageRows } from '../code/CodeMessageRows'
import { SettingsProvider } from '../../contexts/SettingsContext'
import type { LocalMessage } from '../../contexts/SessionContext'

/** Samme form som `CodeMessageRows.test.tsx` bruger: en gemt server-raekke
 *  klaedes paa til raekkevisningens props. */
const savedProps = (m: LocalMessage) => ({
  presentation: 'code' as const,
  role: 'assistant' as const,
  blocks: m.content,
  density: 'compact' as const,
  streaming: false,
  beskedId: m.id,
})

const pendingKort = () => ({
  approvalId: 'ap-1',
  tool: 'bash',
  action: 'rm -rf /tmp/x',
  sessionId: 's-1',
  kind: 'tool',
  expiresAt: undefined,
})

beforeEach(() => {
  stream.pending = null
  stream.approved = []
  stream.denied = []
  localStorage.setItem(RAEKKE_KEY, '1')
})

describe('godkendelses-kortet', () => {
  it('tegnes kun af GodkendelsesKort', () => {
    const syndere = tsxFiler(SRC)
      .filter((f) => !f.endsWith('GodkendelsesKort.tsx'))
      .filter((f) => jsxNavne(f).includes('ApprovalCard'))
      .map((f) => f.slice(SRC.length + 1))
    expect(syndere, 'et kort tegnes uden om den faelles komponent — saa kan en '
      + 'flade komme til at mangle det, praecis som chat-fladen gjorde').toEqual([])
  })

  it('hver flade der kan sende naar BAADE det besvarbare kort og historikken gennem sin render-kaede', () => {
    // Kaeden, ikke filen: `CodeView` tegner selv det levende kort og sender
    // transskriptet videre til `CodeMessageRows`, som tegner historikken.
    // Begge dele er i fladen — de staar blot ikke i samme fil.
    const mangler = tsxFiler(VIEWS)
      .filter((f) => jsxNavne(f).includes('Composer'))
      .filter((f) => !naarKomponent(f, 'GodkendelsesKort') || !naarKomponent(f, 'HistoriskGodkendelse'))
      .map((f) => f.slice(VIEWS.length + 1))
    expect(mangler, 'en flade kan sende, men kan ikke baade svare paa en '
      + 'godkendelse og finde svaret igen gennem sin render-kaede').toEqual([])
  })

  it('tegner praecis EET besvarbart kort, og det kan besvares', () => {
    stream.pending = pendingKort()
    const { container } = render(<SettingsProvider><GodkendelsesKort sessionId="s-1" /></SettingsProvider>)
    const kort = container.querySelectorAll('.approvalcard:not(.approvalcard-historik)')
    expect(kort, 'mere end eet levende kort paa fladen — han ved ikke hvilket han svarer paa').toHaveLength(1)

    fireEvent.click(container.querySelector('button[aria-label="Godkend"]')!)
    expect(stream.approved).toEqual(['ap-1'])

    fireEvent.click(container.querySelector('button[aria-label="Afvis"]')!)
    expect(stream.denied).toEqual(['ap-1'])
  })

  it('tegner intet kort naar der ikke venter en godkendelse', () => {
    const { container } = render(<SettingsProvider><GodkendelsesKort sessionId="s-1" /></SettingsProvider>)
    expect(container.querySelector('.approvalcard')).toBeNull()
  })

  it('bevarer den historiske godkendelse efter afslutning og genindlaesning', () => {
    const raekke: LocalMessage = {
      id: 'm-godkendt',
      role: 'approval_request',
      content: [] as never,
      content_json: [{
        approval_id: 'ap-1', tool: 'bash', action: 'rm -rf /tmp/x',
        status: 'approved', risk: 'medium', decided_by: 'bjorn',
      }],
      created_at: '2026-11-30T12:00:00Z',
    } as unknown as LocalMessage

    const foerste = render(<SettingsProvider><CodeMessageRows messages={[raekke]} savedProps={savedProps} /></SettingsProvider>)
    const historik = foerste.container.querySelector('.approvalcard-historik')
    expect(historik, 'godkendelsen kan ikke findes igen i historikken').not.toBeNull()
    expect(historik!.textContent).toContain('Godkendt')
    expect(historik!.textContent).toContain('bash')
    const node = historik
    foerste.unmount()

    // Genindlaesning: samme server-raekke, helt ny mount — som et reload.
    const anden = render(<SettingsProvider><CodeMessageRows messages={[raekke]} savedProps={savedProps} /></SettingsProvider>)
    const igen = anden.container.querySelector('.approvalcard-historik')
    expect(igen, 'godkendelsen forsvandt ved genindlaesning').not.toBeNull()
    expect(igen!.textContent).toContain('Godkendt')
    expect(igen!.isEqualNode(node)).toBe(true)
  })
})
