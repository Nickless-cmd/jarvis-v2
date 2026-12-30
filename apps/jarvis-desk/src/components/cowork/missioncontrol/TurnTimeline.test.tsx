import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import { TimelinePanel, TurnTimeline } from './TurnTimeline'
import type { TurnReport } from '../../../lib/turnTimeline'

const report: TurnReport = {
  trace_id: 'tt_test', client: { type: 'pwa', build: '1203b28bf', mode: 'code' },
  marks_ms: { c1: 40, c2: 1160, processed: 1164, commit: 1240, c3: 1264 },
  flags: { hidden: false, late: false, replay: false, out_of_view: false, reconnect: false },
  matched: { attempt: 1, block: 3, seq: 2 },
  attempts: [
    { round: 0, attempt: 0, s1: 13, build_start: 16, s2: 72, s3: 80, s4t: 100, s4f: 115, post_tool_ms: 226 },
    { round: 'INTERNAL:round:1', attempt: 1, s3: 490, s4h: 580, s4x: 900, s5: 1000, s5_end: 1007, block: 3, seq: 2 },
  ],
}
const data = { version: 1, enabled: true, reports: [report], lost: 3 }
const row = (label: string) => within(screen.getByText(label).parentElement!)
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('reads the owner projection through the actual API adapter and removes it immediately at account change', async () => {
  const request = vi.fn().mockResolvedValueOnce(Response.json({ status: 'not_started', ttft: data }))
    .mockImplementationOnce(() => new Promise(() => {}))
  vi.stubGlobal('fetch', request)
  const cfg = { apiBaseUrl: 'https://test.invalid', authToken: crypto.randomUUID() }
  const ui = render(<TimelinePanel config={cfg} />)
  expect(await screen.findByText('Code · PWA · 1203b28bf')).toBeVisible()
  expect(String(request.mock.calls[0]![0])).toBe(cfg.apiBaseUrl + '/central/continuity-v1')
  expect(screen.getByText('1 tur · 3 tabte målinger')).toBeVisible()
  expect(screen.queryByText(/INTERNAL/)).toBeNull()
  expect(screen.getByText('Runde 1 · forsøg 1 · matchet svar')).toBeVisible()
  expect(row('Resttid begge veje inkl. proxy').getByText('120 ms')).toBeVisible()
  expect(row('Modtagelse til anslået visning').getByText('104 ms')).toBeVisible()
  expect(row('Send til synlig svartekst (estimat)').getByText('1.264 ms')).toBeVisible()
  expect(screen.getAllByText('Til første svartekst inkl. netværk').map(el => el.nextSibling?.textContent)).toEqual(['umålt', '410 ms'])
  ui.rerender(<TimelinePanel config={{ ...cfg, authToken: crypto.randomUUID() }} />)
  expect(screen.queryByText(/1203b28bf/)).toBeNull()
})

it('preserves negative residuals and unknown measurements instead of clamping', () => {
  render(<TurnTimeline data={{ ...data, reports: [{ ...report, marks_ms: { ...report.marks_ms!, c2: 980, c3: null } }] }} />)
  expect(row('Resttid begge veje inkl. proxy').getByText('ugyldig (negativ)')).toBeVisible()
  expect(row('Send til synlig svartekst (estimat)').getByText('umålt')).toBeVisible()
})

it.each([
  { client_linked: false }, { matched: null }, { matched: { attempt: 1, block: 3, seq: 9 } },
  { attempts: [...report.attempts!, report.attempts![1]!] },
  { flags: { ...report.flags!, hidden: true } }, { flags: { ...report.flags!, replay: true } },
  { flags: { ...report.flags!, reconnect: true } }, { flags: { ...report.flags!, out_of_view: true } },
  { flags: { ...report.flags!, late: true } }, { flags: undefined },
])('suppresses client total and transport residual without a unique eligible frame %j', change => {
  render(<TurnTimeline data={{ ...data, reports: [{ ...report, ...change }] }} />)
  for (const label of ['Resttid begge veje inkl. proxy', 'Send til synlig svartekst (estimat)']) {
    expect(row(label).getByText('umålt')).toBeVisible()
  }
})

it('opens the latest selected submission even if a server-only turn arrived later', () => {
  render(<TurnTimeline data={{ ...data, reports: [
    { trace_id: 'srv', client_linked: false }, { ...report, client_linked: true },
  ] }} />)
  expect(screen.getByText('Seneste valgte tur').parentElement).toHaveAttribute('open')
  expect(screen.getByText('Seneste tur').parentElement).not.toHaveAttribute('open')
})
