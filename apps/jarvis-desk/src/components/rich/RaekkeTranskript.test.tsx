import { describe, it, expect, vi } from 'vitest'
import { render as rtlRender, screen, fireEvent, waitFor } from '@testing-library/react'
import type { ReactElement } from 'react'
import { FoldScenarie } from '../../test-support/FoldScenarie'
import { SettingsProvider } from '../../contexts/SettingsContext'
import type { ContentBlock } from '../../lib/sseProtocol'
import { initialStreamState, liveBlokke, streamReducer } from '../../lib/streamReducer'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))

/**
 * Rækkevisningens form.
 *
 * Testene måler dét Bjørn faktisk pegede på undervejs, så de fejl ikke kan
 * komme igen: arbejdet skal folde sig SAMMEN når streamingen slutter, de
 * korte synteser skal ligge INDE i arbejdet, og svaret skal blive stående.
 */

const tekst = (t: string): ContentBlock => ({ type: 'text', text: t })
const tanke = (t: string, s?: number): ContentBlock =>
  s == null ? { type: 'thinking', thinking: t } : { type: 'thinking', thinking: t, seconds: s }
const kald = (navn: string, input: Record<string, unknown> = {}, result?: string, id = `${navn}-1`): ContentBlock => ({
  type: 'tool_use', id, name: navn, input, ...(result ? { result } : {}),
})
const statusKald = (navn: string, input: Record<string, unknown>, status: 'running' | 'done'): ContentBlock => ({
  type: 'tool_use', id: `${navn}-1`, name: navn, input, status,
})

/** En hel tur: tanke → kald → kort syntese → kald → svar. */
const TUR: ContentBlock[] = [
  tanke('Nøglen starter med xpl_ — det mønster kender jeg ikke.', 41),
  kald('web_search', { query: 'experiential labs api key' }),
  tekst('Den svarer 200. Nu finder jeg ud af hvad nøglen reelt giver.'),
  kald('bash', { command: 'curl -s /v1/models' }, '{"result":{"stdout":"http=200 bytes=96185","exit_code":0}}'),
  tekst('Nøglen er gyldig — men ikke betalingsklar.'),
]
const TUR_UNDER_ARBEJDE = TUR.slice(0, -1)

// Ældre tests undersøger indholdet af arbejdsrækkerne. Åbn dem eksplicit,
// når den levende svartekst nu har foldet turen sammen som standard.
function render(ui: ReactElement) {
  const view = rtlRender(ui)
  if (ui.type === FoldScenarie && (ui.props as { streaming?: boolean }).streaming) {
    const header = view.container.querySelector('.rv-tur')
    if (header?.getAttribute('aria-expanded') === 'false') fireEvent.click(header)
  }
  return view
}

it('tegner mellem-syntesen mens deltas ankommer og uden spring ved bekræftelse', () => {
  let state = streamReducer(initialStreamState(), {
    type: 'message_start', message: { id: 'r1', model: 'm', provider: 'p', lane: 'primary', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } },
  })
  state = streamReducer(state, { type: 'content_block_start', index: 0,
    content_block: { type: 'tool_use', id: 't1', name: 'bash', input: {} } })
  const view = render(<FoldScenarie blocks={liveBlokke(state)} streaming />)
  const push = (delta: string) => {
    state = streamReducer(state, { type: 'system_event', kind: 'provisional_text_delta', payload: { run_id: 'r1', delta } })
    view.rerender(<FoldScenarie blocks={liveBlokke(state)} streaming />)
  }
  push('Jeg fandt ')
  expect(view.container.querySelector('.rv-mellem')).toHaveTextContent('Jeg fandt')
  push('årsagen.')
  expect(view.container.querySelectorAll('.rv-mellem')).toHaveLength(1)
  expect(view.container.querySelector('.rv-mellem')).toHaveTextContent('Jeg fandt årsagen.')
  state = streamReducer(state, { type: 'content_block_start', index: 1, content_block: { type: 'text', text: '' } })
  state = streamReducer(state, { type: 'content_block_delta', index: 1, delta: { type: 'text_delta', text: 'Jeg fandt årsagen.' } })
  state = streamReducer(state, { type: 'system_event', kind: 'provisional_text_commit', payload: { run_id: 'r1' } })
  view.rerender(<FoldScenarie blocks={liveBlokke(state)} streaming />)
  expect(view.container.querySelectorAll('.rv-mellem')).toHaveLength(1)
  expect(view.container.querySelector('.rv-mellem')).toHaveTextContent('Jeg fandt årsagen.')
})

describe('underagent-rækken', () => {
  const SCOUT: ContentBlock[] = [{
    type: 'tool_use', id: 's1', name: 'scout_agent', input: { goal: 'find kaldere' },
    result: '[scout_agent]: [UTROET kilde=subagent] { "agent_id": "agent-35aa724fd0454660bc7150d7bbc86403" }',
  }, tekst('Fundet.')]

  it('mærker rækken som subagent', () => {
    const { container } = render(<FoldScenarie blocks={SCOUT} streaming />)
    expect(container.querySelector('.rv-mrkat')?.textContent).toBe('subagent')
  })

  it('henter FØRST agentens kald når rækken foldes ud', async () => {
    // Det er hele pointen. Hentede vi ved render, ville hver scout_agent-raekke
    // i en lang traad fyre et kald af ved indlaesning — samme fejl som
    // poll-stormen. Kroppen monteres foerst ved udfoldning, saa `useEffect`
    // er dovent af sig selv; testen pinner at det BLIVER saadan.
    const hent = vi.fn(async () => ({ tool_calls: [{ tool_name: 'search', status: 'ok' }] }))
    vi.doMock('../../lib/api', async (rigtig) => ({
      ...(await rigtig<Record<string, unknown>>()), apiFetch: hent,
    }))
    const cfg = { apiBaseUrl: 'http://t', authToken: 'tok' }
    const { container } = render(<FoldScenarie blocks={SCOUT} streaming config={cfg} />)
    expect(hent).not.toHaveBeenCalled()

    const raekke = [...container.querySelectorAll('.rv-r')]
      .find((r) => r.querySelector('.rv-mrkat'))!
    fireEvent.click(raekke)
    // Kroppen er nu monteret — og dermed er opslaget i gang.
    expect(container.querySelector('.rv-underagent')).not.toBeNull()
    vi.doUnmock('../../lib/api')
  })

  it('siger det når der ikke er nogen forbindelse', () => {
    // Uden config kan vi ikke spoerge. En tom liste ville ligne «agenten
    // gjorde ingenting», og det er en anden besked.
    const { container } = render(<FoldScenarie blocks={SCOUT} streaming />)
    fireEvent.click([...container.querySelectorAll('.rv-r')].find((r) => r.querySelector('.rv-mrkat'))!)
    expect(container.querySelector('.rv-uaTom')?.textContent).toMatch(/[Ii]ngen forbindelse/)
  })
})

describe('RaekkeTranskript', () => {
  it('viser ikke hovedet mens turen kører — det er turens resultat', () => {
    // VENDT 15/11-2026 (Bjørn): «turhoved forsætte som det er nu men gøres
    // usynligt indtil hoved folder». Hovedet er et RESULTAT, ikke en status:
    // mens arbejdet kører er rundelinjen turens ansigt, og hovedet lander
    // først når folden lukker. Samme regel som chat mode fik 14/11.
    const { container, rerender } = rtlRender(
      <FoldScenarie blocks={[kald('read_file')]} streaming tokens={0} />,
    )
    expect(container.querySelector('.rv-tur')).not.toBeVisible()
    expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')

    rerender(<FoldScenarie blocks={[kald('read_file')]} streaming tokens={17} />)
    expect(container.querySelector('.rv-tur')).not.toBeVisible()

    // Første synlige svar folder arbejdet og viser hovedet med turens tal.
    rerender(<FoldScenarie blocks={[kald('read_file'), { type: 'text', text: 'Svar', phase: 'final_answer' }]} streaming tokens={17} />)
    const hoved = container.querySelector('.rv-tur')!
    expect(hoved).toHaveAttribute('aria-expanded', 'false')
    expect(container.querySelector('.rv-turMeta .rullende')).toHaveAttribute('aria-label', '17')
  })

  it('holder arbejdet synligt gennem synteser og folder først ved bekræftet afslutning', () => {
    const arbejde: ContentBlock[] = [tanke('Finder årsagen.'), kald('read_file')]
    const { container, rerender } = rtlRender(<FoldScenarie blocks={arbejde} streaming />)
    // Hovedet er skjult mens arbejdet kører — gruppen er turens ansigt.
    expect(container.querySelector('.rv-tur')).not.toBeVisible()
    expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')

    rerender(<FoldScenarie blocks={[...arbejde, tekst('Her er svaret')]} streaming />)
    expect(container.querySelector('.rv-tur')).not.toBeVisible()
    expect(container).toHaveTextContent('Her er svaret')

    rerender(<FoldScenarie blocks={[...arbejde, tekst('Jeg tjekker mere.'), kald('grep')]} streaming />)
    expect(container.querySelector('.rv-tur')).not.toBeVisible()
    expect(container).toHaveTextContent('Jeg tjekker mere.')

    rerender(<FoldScenarie blocks={[...arbejde, tekst('Jeg tjekker mere.'), kald('grep'), tekst('Færdig.')]} streaming={false} />)
    expect(container.querySelector('.rv-tur')).toHaveAttribute('aria-expanded', 'false')
    expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
    expect(screen.getByText('Færdig.')).toBeInTheDocument()
  })

  it('har læsbare foldpile og flytter pulsen og det rullende ur til den aktive runde', async () => {
    const { container, rerender } = render(<FoldScenarie blocks={[
      statusKald('read_file', { path: 'app.ts' }, 'running'),
    ]} streaming elapsedMs={65_000} tokens={123} />)
    const runde = container.querySelector('.rv-arbejdsknap')!
    expect(runde).toHaveAttribute('data-koerer')
    expect(runde.querySelector('.rv-arbejdsikon')).toBeInTheDocument()
    expect(runde.querySelector('.rv-arbejdsikon .jarvis-ring')).toBeInTheDocument()
    expect(runde.querySelector('.rv-rundeur [role="timer"]')).toHaveAttribute('aria-label', '1m 5s')
    expect(runde.querySelector('.rv-arbejdsindhold')).toHaveClass('shimmer')
    expect(runde.querySelector('.rv-arbejdsfortaelling')).not.toHaveClass('shimmer')
    expect(runde.querySelector('.rv-turC .rv-ikon-glimt')).toBeInTheDocument()
    expect(runde.querySelector('.rv-turC svg')).toHaveAttribute('width', '14')
    // Hovedet findes ikke mens turen kører (15/11-2026), så det er rundelinjen
    // — ikke hovedet — der bærer puls, ur og token-tal gennem arbejdet.
    expect(container.querySelector('.rv-tur')).not.toBeVisible()
    rerender(<FoldScenarie blocks={[
      statusKald('read_file', { path: 'app.ts' }, 'running'),
    ]} streaming elapsedMs={66_000} tokens={124} />)
    expect(container.querySelector('.rv-rundeur [role="timer"]')).toHaveAttribute('aria-label', '1m 6s')
    // En række-overlay tegnede en stor grå firkant efter "Working…".
    const css = readFileSync(resolve(__dirname, '../../styles/raekkevisning.css'), 'utf8')
    expect(css).not.toMatch(/\.rv-(?:r|tur|arbejdsknap)\[data-koerer\]::after/)
    expect(css).not.toContain('rv-ikon-lys')
    expect(css).toContain('rv-glimt-venstre 1.8s linear infinite 300ms')
    expect(css).toContain('rv-glimt-hoejre 1.8s linear infinite 300ms')
    expect(css).toContain('rv-glimt-tekst 1.8s linear infinite 300ms')
    rerender(<FoldScenarie blocks={[
      statusKald('read_file', { path: 'app.ts' }, 'done'), tekst('Svar.'),
    ]} streaming={false} />)
    expect(container.querySelector('.rv-tur')).not.toHaveAttribute('data-koerer')
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.rv-arbejdsknap')).not.toHaveAttribute('data-koerer')
    // Bjørn 15/11-2026: «fjern iconerne foran de færdige rundelinjer men ikk
    // den aktive». Den færdige runde er ren tekst — kun den kørende bærer
    // Jarvis-ringen. Vagten er nødvendig fordi ikonet var betinget af
    // `aktivRunde` og derfor nemt kunne snige sig tilbage via en fælles gren.
    await waitFor(() => expect(container.querySelector('.rv-arbejdsikon')).toBeNull())
    expect(container.querySelector('.rv-arbejdsknap .jarvis-ring')).toBeNull()
    expect(container.querySelector('.rv-r .rv-chev svg')).toHaveAttribute('width', '14')
  })

  it('holder billedrækken åben og viser lightbox uden for rækken ved klik', async () => {
    const fetchMock = vi.fn(async (_url: string) => new Response(new Blob([new Uint8Array([1])]), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    ;(URL as unknown as { createObjectURL: unknown }).createObjectURL = vi.fn(() => 'blob:preview')
    ;(URL as unknown as { revokeObjectURL: unknown }).revokeObjectURL = vi.fn()
    try {
      const { container } = render(<FoldScenarie
        blocks={[kald('analyze_image', { image_path: '/tmp/crop-nederst.png' }, '{"analysis":"udsnit"}'), tekst('Færdig.') ]}
        streaming={false} beskedId="message-1"
        config={{ apiBaseUrl: 'http://server', authToken: 'tok' }} />)
      fireEvent.click(container.querySelector('.rv-tur')!)
      fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
      const raekke = container.querySelector('.rv-r')!
      fireEvent.click(raekke.querySelector('.rv-hoved')!)
      await waitFor(() => expect(raekke.querySelector('.billed-knap')).toBeInTheDocument())
      expect(String(fetchMock.mock.calls[0]?.[0])).toContain('besked_id=message-1')
      expect(String(fetchMock.mock.calls[0]?.[0])).toContain('tool_use_id=analyze_image-1')

      fireEvent.click(raekke.querySelector('.billed-knap')!)
      expect(raekke).toHaveAttribute('data-aaben')
      expect(screen.getByRole('dialog', { name: 'crop-nederst.png' })).toBeInTheDocument()
      expect(raekke.querySelector('.billed-lightbox')).toBeNull()
      fireEvent.keyDown(window, { key: 'Escape' })
      expect(screen.queryByRole('dialog')).toBeNull()
    } finally {
      vi.unstubAllGlobals()
      vi.restoreAllMocks()
    }
  })
  it('bevarer Arbejder øverst og samler rækker mellem synlige synteser mens arbejdet kører', () => {
    const { container } = render(<FoldScenarie blocks={[
      tekst('Jeg finder filen.'), kald('read_file'), kald('grep'),
      tekst('Jeg retter den nu.'), kald('edit_file'),
    ]} streaming />)
    const gruppe = container.querySelector('.chat-flow-work-details')!
    expect([...gruppe.children].map((e) => e.className)).toEqual([
      'rv-mellem', 'rv-arbejdsrunde', 'rv-mellem', 'rv-arbejdsrunde',
    ])
    expect(gruppe.querySelectorAll('.rv-arbejdsrunde')).toHaveLength(2)
  })

  it('tegner rundelinjen på sin egen plads — syntesen efter den må ikke overhale', async () => {
    const første = [
      tekst('Jeg undersøger først.'),
      statusKald('read_file', { path: 'a.ts' }, 'running'),
    ]
    const { container, rerender } = render(<FoldScenarie blocks={første} streaming />)
    const aktivRunde = container.querySelector('.rv-arbejdsrunde')
    const aktivKnap = aktivRunde?.querySelector('.rv-arbejdsknap')
    expect(aktivKnap).toBeInTheDocument()
    fireEvent.click(aktivKnap!)
    expect(aktivKnap).toHaveAttribute('aria-expanded', 'true')

    rerender(<FoldScenarie blocks={[
      tekst('Jeg undersøger først.'),
      statusKald('read_file', { path: 'a.ts' }, 'done'),
      tekst('Jeg fandt næste spor.'),
    ]} streaming />)
    const efterSyntese = container.querySelector('.chat-flow-work-details')!
    expect([...efterSyntese.children].map((e) => e.className)).toEqual([
      'rv-mellem', 'rv-arbejdsrunde', 'rv-mellem',
    ])
    expect(efterSyntese.children[1]).toBe(aktivRunde)
    expect(aktivKnap).toHaveAttribute('aria-expanded', 'true')

    rerender(<FoldScenarie blocks={[
      tekst('Jeg undersøger først.'),
      statusKald('read_file', { path: 'a.ts' }, 'done'),
      tekst('Jeg fandt næste spor.'),
      statusKald('edit_file', { path: 'a.ts' }, 'running'),
    ]} streaming />)
    const efterNæsteRunde = container.querySelector('.chat-flow-work-details')!
    expect([...efterNæsteRunde.children].map((e) => e.className)).toEqual([
      'rv-mellem', 'rv-arbejdsrunde', 'rv-mellem', 'rv-arbejdsrunde',
    ])
    const runder = efterNæsteRunde.querySelectorAll('.rv-arbejdsrunde')
    expect(runder[0]).toBe(aktivRunde)
    expect(runder[0]?.querySelector('.rv-arbejdsknap')).toBe(aktivKnap)
    expect(runder[1]).toHaveAttribute('data-aktiv-runde')
    await waitFor(() => expect(runder[1]?.querySelector('.rv-arbejdsknap')).toHaveTextContent('Redigerer a.ts'))
  })

  it('lader rundens livscyklus være uafhængig af pacerens skjul-signal', () => {
    const arbejde = [statusKald('read_file', { path: 'a.ts' }, 'running')]
    const { container, rerender } = render(
      <FoldScenarie blocks={arbejde} streaming elapsedMs={3100} />,
    )
    const runde = container.querySelector('[data-aktiv-runde]')
    const ur = runde?.querySelector('.rv-rundeur')
    expect(runde).not.toHaveAttribute('data-pacing-skjult')
    expect(ur).toBeInTheDocument()

    rerender(<FoldScenarie blocks={arbejde} streaming elapsedMs={4200} skjulAktivRunde />)
    expect(container.querySelector('[data-aktiv-runde]')).toBe(runde)
    expect(runde).not.toHaveAttribute('data-pacing-skjult')
    expect(runde).not.toHaveAttribute('aria-hidden')
    expect(runde?.querySelector('.rv-rundeur')).toBe(ur)
  })

  it('folder værktøjsrækkerne ud fra deres egen arbejdsrække', () => {
    const { container } = render(<FoldScenarie blocks={TUR} streaming />)
    const arbejdsrunde = container.querySelectorAll('.rv-arbejdsrunde')[1]!
    const knap = arbejdsrunde.querySelector('button')!
    expect(knap).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByText('Bash')).not.toBeVisible()
    fireEvent.click(knap)
    expect(knap).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Bash')).toBeVisible()
    expect(screen.getByText('Search')).not.toBeVisible()
  })

  it('opdaterer skjulte detaljer når et værktøj faktisk ændrer sig', () => {
    const intro = tekst('Jeg læser kommandoen.')
    const gammel = kald('bash', { command: 'echo gammel' })
    const { container, rerender } = render(<FoldScenarie blocks={[intro, gammel]} streaming />)
    const detaljer = container.querySelector('.rv-arbejdsdetaljer')!
    expect(detaljer).toHaveAttribute('hidden')
    expect(detaljer.textContent).toContain('gammel')

    const ny = { ...gammel, input: { command: 'echo ny' } }
    rerender(<FoldScenarie blocks={[intro, ny]} streaming />)
    expect(detaljer.textContent).toContain('ny')
  })

  it('bruger Jarvis’ egen kommandobeskrivelse og en levende værktøjsfallback', () => {
    const medTekst = render(<FoldScenarie blocks={[
      tekst('Jeg undersøger filen.'),
      kald('bash', { command: 'cat app.ts', description: 'Læs koden i app.ts' }),
      tekst('Færdig.'),
    ]} streaming />)
    expect(medTekst.container.querySelector('.rv-arbejdsrunde > button')?.textContent)
      .toContain('Læs koden i app.ts')
    expect(medTekst.container.querySelector('.rv-mellem')?.textContent).toBe('Jeg undersøger filen.')
    medTekst.unmount()
    const uden = render(<FoldScenarie blocks={[kald('read_file'), tekst('Svar.')]} streaming />)
    expect(uden.container.querySelector('.rv-arbejdsrunde > button')?.textContent)
      .toContain('Læser')
  })

  it('skifter tekst mens den aktive runde beholder liveness-pulsen', async () => {
    const start = [tekst('Jeg undersøger problemet.'),
      statusKald('read_file', { path: 'app.ts' }, 'running')]
    const { container, rerender } = render(<FoldScenarie blocks={start} streaming />)
    expect(container.querySelectorAll('.rv-arbejdsrunde')).toHaveLength(1)
    await waitFor(() => expect(container.querySelector('.rv-arbejdsknap')?.textContent).toContain('Læser app.ts'))
    expect(container.querySelector('.rv-arbejdsknap .jarvis-ring')).toBeInTheDocument()
    expect(container.querySelector('.rv-arbejdsknap')).toHaveAttribute('data-koerer')
    expect(container.querySelector('.rv-arbejdsindhold')).toHaveClass('shimmer')
    expect(container.querySelector('.rv-arbejdsknap')?.textContent).not.toContain('Jarvis arbejder')
    rerender(<FoldScenarie blocks={[
      tekst('Jeg undersøger problemet.'),
      statusKald('read_file', { path: 'app.ts' }, 'done'),
      statusKald('edit_file', { path: 'app.ts' }, 'running'),
    ]} streaming />)
    expect(container.querySelectorAll('.rv-arbejdsrunde')).toHaveLength(1)
    await waitFor(() => expect(container.querySelector('.rv-arbejdsknap')?.textContent).toContain('Redigerer app.ts'))
    expect(container.querySelector('.rv-arbejdsknap .jarvis-ring')).toBeInTheDocument()
  })

  it('opdaterer teksten mens argumenterne til samme kald strømmer ind', async () => {
    const start: ContentBlock[] = [{ type: 'tool_use', id: 'r1', name: 'read_file', input: {}, status: 'running' }]
    const { container, rerender } = render(<FoldScenarie blocks={start} streaming />)
    await waitFor(() => expect(container.querySelector('.rv-arbejdsknap')?.textContent).toContain('Læser'))
    rerender(<FoldScenarie blocks={[
      { ...start[0], partialJson: '{"path":"src/app.ts"' } as ContentBlock,
    ]} streaming />)
    await waitFor(() => expect(container.querySelector('.rv-arbejdsknap')?.textContent).toContain('Læser app.ts'))
    rerender(<FoldScenarie blocks={[
      { type: 'tool_use', id: 'r1', name: 'read_file', input: { path: 'src/app.ts' }, status: 'done' },
    ]} streaming />)
    // ── KONTRAKTEN ER ÆNDRET (Bjørn 1/12-2026) ──────────────────────────
    // Her stod `toContain('Læste app.ts')`. Det var den gamle kontrakt:
    // beskrivelsen faldt til datid i samme øjeblik `koerer` blev falsk —
    // altså mens runden stadig var aktiv og ventede på sin syntese.
    // Bjørn: «Når runden afventer sin syntese, må beskrivelsen ikke falde
    // tilbage til datid før den visuelle overdragelse.» Intet kald kører nu,
    // så linjen er stadig aktiv — og 2/12-2026 står den på det SENESTE step («Læser app.ts…»), ikke «Tænker» og ikke en datid om et afsluttet kald.
    expect(container.querySelector('.rv-arbejdsknap')?.textContent).not.toContain('Læste')
    expect(container.querySelector('.rv-arbejdsknap')?.textContent).not.toContain('Tænker')
    await waitFor(() => expect(container.querySelector('.rv-arbejdsknap')?.textContent).toContain('Læser app.ts'))
    // Værktøjet er færdigt, men Jarvis er stadig i samme runde.
    expect(container.querySelector('.rv-arbejdsknap')).toHaveAttribute('data-koerer')
    rerender(<FoldScenarie blocks={[
      { type: 'tool_use', id: 'r1', name: 'read_file', input: { path: 'src/app.ts' }, status: 'done' },
    ]} streaming={false} />)
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.rv-arbejdsknap')).not.toHaveAttribute('data-koerer')
  })

  it('flytter shimmeren til den nye arbejdsrunde', () => {
    const { container } = render(<FoldScenarie blocks={[
      statusKald('read_file', { path: 'første.ts' }, 'done'),
      tekst('Nu retter jeg filen.'),
      statusKald('edit_file', { path: 'første.ts' }, 'running'),
    ]} streaming />)
    const runder = container.querySelectorAll('.rv-arbejdsrunde')
    expect(runder).toHaveLength(2)
    expect(runder[0]?.querySelector('.rv-arbejdsknap')).not.toHaveAttribute('data-koerer')
    expect(runder[1]?.querySelector('.rv-arbejdsknap')).toHaveAttribute('data-koerer')
  })

  it('skifter fra løbende handling til modelens rundeopsummering', () => {
    const aktivt: ContentBlock[] = [
      statusKald('read_file', { path: 'app.ts' }, 'running'), tekst('Svar.'),
    ]
    const { container, rerender } = render(<FoldScenarie blocks={aktivt} streaming />)
    expect(container.querySelector('.rv-arbejdsknap')?.textContent).toContain('Læser app.ts')
    // ── OVERDRAGELSEN ER SIGNALET, IKKE `finalAnswerStarted` (1/12-2026) ──
    //
    // Testen hed oprindeligt «svaret er begyndt → arbejdet folder sammen» og
    // satte kun `finalAnswerStarted`. Det holder ikke længere: i code mode
    // hænger overdragelsen på pacerens skjul-signal (`skjulAktivRunde`), som
    // `MessageRow` giver videre fra `usePacingWorkLine`. Uden det signal står
    // runden korrekt som AKTIV — og så må beskrivelsen ikke være i datid.
    rerender(<FoldScenarie blocks={[
      statusKald('read_file', { path: 'app.ts' }, 'done'), { type: 'text', text: 'Svar.', phase: 'final_answer' },
    ]} streaming rundeEtiketter={{ 'read_file-1': 'Fandt fejlen i filen' }} />)
    // Det synlige svar har overdraget runden; dens opsummering ligger i folden.
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.rv-arbejdsknap')?.textContent).toContain('Fandt fejlen i filen')
    expect(container.querySelector('.rv-arbejdsknap')?.textContent).not.toContain('Læser app.ts')
  })

  it('holder en tidlig syntese i den levende fold og klapper først ved slutsvaret', () => {
    const arbejde: ContentBlock[] = [
      { type: 'text', text: 'God idé — jeg undersøger det.', phase: 'commentary' },
      statusKald('read_file', { path: 'app.ts' }, 'done'),
    ]
    const { container, rerender } = render(
      <FoldScenarie blocks={arbejde} streaming />,
    )
    expect(container.querySelector('.rv-tur')).not.toBeVisible()
    expect(container.querySelector('.chat-flow-work-details')).toHaveTextContent('God idé — jeg undersøger det.')

    rerender(<FoldScenarie blocks={[
      ...arbejde,
      { type: 'text', text: 'Her er resultatet.', phase: 'final_answer' },
    ]} streaming />)
    expect(container.querySelector('.rv-tur')).toHaveAttribute('aria-expanded', 'false')
    expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
    expect(container.querySelector('.chat-flow-answer')).toHaveTextContent('Her er resultatet.')

    fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
    expect(container.querySelector('.chat-flow-work-details')).toHaveTextContent('God idé — jeg undersøger det.')
  })

  it('holder shimmeren i live gennem hullet mellem to runder (3/10-2026)', () => {
    // Bjørn: «i runde linjerne … skal shimmer fortsætte til første tænke i
    // næste runde, ellers opstår der et par sekunders stilhed hvor du tænker».
    // Fejlen: `harSvar` talte rundeopsummeringen (`tool_use_summary`) med som
    // «svar», og den lander lige når værktøjet er færdigt — altså i PRÆCIS det
    // vindue hvor modellen tænker på næste runde. Rækken stod død i sekunder.
    const { container } = render(<FoldScenarie blocks={[
      statusKald('read_file', { path: 'a.ts' }, 'done'),
      { type: 'tool_use_summary', summary: 'Læste filen', preceding_tool_use_ids: ['read_file-1'] },
    ]} streaming />)
    expect(container.querySelector('.rv-arbejdsknap')).toHaveAttribute('data-koerer')
    expect(container.querySelector('.rv-arbejdsknap .jarvis-ring')).toBeInTheDocument()
  })

  it('holder shimmeren gennem slutstreamen og slukker ved stream-stop', () => {
    const blocks = [statusKald('read_file', { path: 'a.ts' }, 'done')]
    const { container, rerender } = render(<FoldScenarie blocks={blocks} streaming />)
    expect(container.querySelector('.rv-arbejdsknap')).toHaveAttribute('data-koerer')
    rerender(<FoldScenarie blocks={blocks} streaming={false} />)
    expect(container.querySelector('.rv-arbejdsknap')).not.toHaveAttribute('data-koerer')
  })

  it('viser gemt rundeopsummering efter genindlæsning', () => {
    const medGemt: ContentBlock[] = [
      statusKald('read_file', { path: 'app.ts' }, 'done'), tekst('Svar.'),
      { type: 'tool_use_summary', summary: 'Gennemgik filen', preceding_tool_use_ids: ['read_file-1'] },
    ]
    const { container } = render(<FoldScenarie blocks={medGemt} streaming={false} />)
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.rv-arbejdsknap')?.textContent).toContain('Gennemgik filen')
  })

  it('viser kommandoens egen beskrivelse — uden et «Færdig»-præfiks', () => {
    // Bjørn 24/9-2026: «det er bare <færdig> der ikk passer ind». Præfikset er
    // væk; linjen er Jarvis' egen beskrivelse og intet andet. Vagt, så ordet
    // ikke sniger sig ind igen ad en anden vej.
    const blocks: ContentBlock[] = [
      statusKald('bash', { command: 'npm test', description: 'Kør testene' }, 'done'),
      tekst('Alle tests bestod.'),
    ]
    const { container } = render(<FoldScenarie blocks={blocks} streaming={false} />)
    fireEvent.click(container.querySelector('.rv-tur')!)
    const knap = container.querySelector('.rv-arbejdsknap')
    expect(knap?.textContent).toContain('Kør testene')
    expect(knap?.textContent).not.toContain('Færdig')
  })

  it('en FÆRDIG runde har intet ikon — kun den kørende bærer ringen', () => {
    // Bjørn 15/11-2026: «fjern iconerne foran de færdige rundelinjer men ikk
    // den aktive». Her stod fem tests der vogtede HVILKET ikon en færdig runde
    // fik (bog for research, terminal for kommandoer, værktøjets eget ellers).
    // Den mekanik er fjernet med vilje, så de er erstattet af denne ene vagt:
    // den færdige runde er ren tekst, den kørende har Jarvis-ringen.
    const faerdig: ContentBlock[] = [
      kald('read_file', { path: 'app.ts' }), kald('bash', { command: 'npm test' }), tekst('Færdig.'),
    ]
    const { container, unmount } = render(<FoldScenarie blocks={faerdig} streaming={false} />)
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.rv-arbejdsknap')).not.toBeNull()
    expect(container.querySelector('.rv-arbejdsikon')).toBeNull()
    expect(container.querySelector('.rv-arbejdsknap svg.lucide-book-open')).toBeNull()
    expect(container.querySelector('.rv-arbejdsknap svg.lucide-square-terminal')).toBeNull()
    unmount()

    const koerende = render(<FoldScenarie blocks={[
      statusKald('read_file', { path: 'app.ts' }, 'running'),
    ]} streaming />)
    expect(koerende.container.querySelector('.rv-arbejdsikon .jarvis-ring')).toBeInTheDocument()
  })

  it('lægger turens fold-ud-pil efter tiden og formaterer synteser uden indrykning', () => {
    const { container } = render(<FoldScenarie blocks={[
      tekst('Jeg har **fjernet** fejlen i `app.ts`.'),
      kald('bash', { command: 'npm test' }),
      tekst('Færdig.'),
    ]} streaming={false} />)
    const header = container.querySelector('.rv-tur')!
    expect(header.lastElementChild).toHaveClass('rv-turC')
    fireEvent.click(header)
    const syntese = container.querySelector('.rv-mellem')!
    expect(syntese.querySelector('strong')?.textContent).toBe('fjernet')
    expect(syntese.querySelector('code')?.textContent).toBe('app.ts')
    expect(syntese.textContent).not.toContain('**')
    const css = readFileSync(resolve(__dirname, '../../styles/raekkevisning.css'), 'utf8')
    expect(css).toMatch(/\.raekkevisning \.rv-mellem \{[^}]*padding-left:\s*0/)
  })

  it('folder arbejdet SAMMEN når streamingen er slut — svaret bliver stående', () => {
    // Det var praecis fejlen 22/9: raekkerne blev staaende bagefter, og
    // synteserne druknede i dem.
    render(<FoldScenarie blocks={TUR} streaming={false} varighedSekunder={65} />)
    // 15/11-2026: hovedet siger «Arbejdet» — opremsningen af værktøjer er væk.
    expect(screen.getByText('Arbejdet')).toBeInTheDocument()
    expect(screen.getByRole('timer', { name: '1m 5s' })).toBeInTheDocument()
    // Arbejdet bevares til foldens animation, men er ikke tilgængeligt lukket.
    expect(screen.getByText('Bash').closest('.chat-flow-gruppe')).toHaveAttribute('aria-hidden', 'true')
    expect(screen.getByText(/ikke betalingsklar/)).toBeInTheDocument()
  })

  it('bevarer rækkerne gennem foldens animation', () => {
    const { container } = render(<FoldScenarie blocks={TUR} streaming={false} />)
    const runder = [...container.querySelectorAll('.rv-arbejdsrunde')]
    expect(runder).toHaveLength(2)
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect([...container.querySelectorAll('.rv-arbejdsrunde')]).toEqual(runder)
    expect(container.querySelectorAll('.rv-r').length).toBeGreaterThan(0)
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect([...container.querySelectorAll('.rv-arbejdsrunde')]).toEqual(runder)
    expect(container.querySelector('.chat-flow-gruppe')).toHaveAttribute('aria-hidden', 'true')
  })

  it('holder foldelinjen på samme sted i viewport når arbejdet åbnes', () => {
    const { container } = render(<div className="transcript"><FoldScenarie blocks={TUR} streaming={false} /></div>)
    const scroller = container.querySelector('.transcript') as HTMLElement
    const button = container.querySelector('.rv-tur') as HTMLButtonElement
    scroller.scrollTop = 400
    button.getBoundingClientRect = () => ({ top: button.getAttribute('aria-expanded') === 'true' ? -150 : 250 }) as DOMRect

    fireEvent.click(button)

    expect(button).toHaveAttribute('aria-expanded', 'true')
    expect(scroller.scrollTop).toBe(0)
    expect(container.querySelector('.chat-flow-gruppe-ydre')?.previousElementSibling).toBe(button)
  })

  it('viser arbejdet mens der streames — man skal kunne følge med', () => {
    render(<FoldScenarie blocks={TUR_UNDER_ARBEJDE} streaming />)
    // Hovedet venter til folden; arbejdsrækkerne er det man følger med i.
    expect(screen.getByText('Arbejder')).not.toBeVisible()
    expect(screen.getByText('Bash')).toBeInTheDocument()
  })

  it('lander hovedet når turen folder — ikke ved første svartekst', () => {
    const blokke: ContentBlock[] = [kald('read_file'), tekst('Jeg undersøger det nu.')]
    const { container, rerender } = rtlRender(<FoldScenarie blocks={blokke} streaming />)

    // Mens turen kører er der intet hoved: rundelinjen er turens ansigt.
    expect(container.querySelector('.rv-tur')).not.toBeVisible()
    expect(container).toHaveTextContent('Jeg undersøger det nu.')

    rerender(<FoldScenarie blocks={blokke} streaming={false} />)
    const hoved = container.querySelector('.rv-tur')!
    expect(hoved).toHaveAttribute('aria-expanded', 'false')
    expect(hoved.nextElementSibling).toHaveClass('chat-flow-gruppe-ydre')
    expect(container.querySelector('.chat-flow-answer')).toHaveTextContent('Jeg undersøger det nu.')
  })

  it('folder ved det bekræftede slutsvar før svarteksten er færdig med at streame', () => {
    const { container, rerender } = rtlRender(<FoldScenarie blocks={TUR_UNDER_ARBEJDE} streaming />)
    expect(container.querySelector('.rv-tur')).not.toBeVisible()
    rerender(<FoldScenarie blocks={[...TUR_UNDER_ARBEJDE, { type: 'text', text: 'Første del', phase: 'final_answer' }]} streaming />)
    expect(container.querySelector('.rv-tur')).toHaveAttribute('aria-expanded', 'false')
    expect(container.querySelector('.chat-flow-answer')).toHaveTextContent('Første del')
    rerender(<FoldScenarie blocks={[...TUR_UNDER_ARBEJDE, { type: 'text', text: 'Første del og resten', phase: 'final_answer' }]} streaming />)
    expect(container.querySelector('.rv-tur')).toHaveAttribute('aria-expanded', 'false')
    expect(container.querySelector('.chat-flow-answer')).toHaveTextContent('Første del og resten')
  })

  it('lægger den korte syntese INDE i arbejdet, ikke i svaret', () => {
    const { container } = render(<FoldScenarie blocks={TUR} streaming />)
    const mellem = container.querySelector('.chat-flow-work-details .rv-mellem')
    expect(mellem?.textContent).toBe('Den svarer 200. Nu finder jeg ud af hvad nøglen reelt giver.')
    // …og ikke som en selvstaendig besked ved siden af svaret.
    expect(container.querySelectorAll('.chat-flow-answer > .rv-mellem')).toHaveLength(0)
  })

  it('viser emnet MENS argumenterne stadig strømmer ind', () => {
    // Bjoern 23/9-2026: «under streaming er linjerne tomme, og foerst naar
    // streamen er endt bliver raekkerne udfyldt».
    // Aarsagen: `input` er {} indtil blokken lukker — argumenterne ligger i
    // `partialJson` imens. Registrets `summarize` kender ikke det felt, saa
    // raekken stod tom praecis mens den var mest interessant.
    const streamende: ContentBlock[] = [{
      type: 'tool_use', id: 'b1', name: 'bash', input: {}, status: 'running',
      partialJson: '{"command": "grep -rn tool_calls apps/jarvis-desk',
    }]
    const { container } = render(<FoldScenarie blocks={streamende} streaming />)
    const sum = container.querySelector('.rv-sumT')?.textContent ?? ''
    expect(sum).not.toBe('')
    expect(sum).toContain('grep')
  })

  it('fører delvise argumenter ind i den åbne Bash-krop under kørslen', () => {
    const med: ContentBlock[] = [{
      type: 'tool_use', id: 'b1', name: 'operator_bash', input: {}, status: 'running',
      partialJson: '{"command":"sleep 5"',
    }]
    const { container } = render(<FoldScenarie blocks={med} streaming />)
    fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
    const button = container.querySelector('.rv-r[data-kind="terminal"] button')!
    expect(button).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(button)
    expect(container.querySelector('.rv-term .rv-kh')?.textContent).toContain('sleep 5')
    expect(container.querySelector('.rv-term pre')?.textContent).toContain('Kører stadig · intet output endnu')
  })

  it('viser live stdout i den åbne række før tool-resultatet findes', () => {
    const med: ContentBlock[] = [{
      type: 'tool_use', id: 'b1', name: 'operator_bash',
      input: { command: 'python slow.py' }, status: 'running',
      liveOutput: 'trin 1\ntrin 2\n', liveOutputSeq: 2,
    }]
    const { container } = render(<FoldScenarie blocks={med} streaming />)
    fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
    const button = container.querySelector('.rv-r[data-kind="terminal"] button')!
    expect(button).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(button)
    expect(container.querySelector('.rv-term pre')?.textContent).toContain('trin 2')
    expect(container.querySelector('.rv-term pre')?.textContent).not.toContain('Kører…')
  })

  it('viser at den levende hale er afkortet', () => {
    const med: ContentBlock[] = [{
      type: 'tool_use', id: 'b1', name: 'bash', input: { command: 'yes' },
      status: 'running', liveOutput: 'seneste hale', liveOutputSeq: 99,
      liveOutputTruncated: true,
    }]
    const { container } = render(<FoldScenarie blocks={med} streaming />)
    fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
    const button = container.querySelector('.rv-r[data-kind="terminal"] button')!
    expect(button).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(button)
    expect(container.textContent).toContain('live output afkortet')
  })

  it('tegner progress-blokke som en række', () => {
    const med: ContentBlock[] = [
      kald('bash'),
      { type: 'progress', tool_use_id: 't1', parent_tool_use_id: null,
        message: 'Analyserede billede…', status: 'running' },
      tekst('Færdig.'),
    ]
    render(<FoldScenarie blocks={med} streaming />)
    // Uden `tool`/`hint` (en gemt besked fra foer 23/9) falder linjen tilbage
    // til `message`. Labelen «Progress» findes ikke laengere — raekken viser
    // vaerktoejets ikon i stedet (Bjoern 23/9-2026).
    expect(screen.queryByText('Progress')).toBeNull()
    expect(screen.getByText('Analyserede billede…')).toBeInTheDocument()
  })

  it('viser vaerktoejets ikon og emnet — ikke labelen «Koerer kommando»', () => {
    // Bjoern 23/9-2026: «Koerer kommando skal helt vaek og erstattes af ikone
    // og dette echo === burde vise den faktisk kommando». Serveren sender nu
    // `tool` + `hint` ved siden af den flade `message`, saa klienten kan
    // vaelge ikonet selv i stedet for at vise label-teksten raat.
    const med: ContentBlock[] = [
      kald('bash'),
      { type: 'progress', tool_use_id: 't1', parent_tool_use_id: null,
        tool: 'bash', hint: 'git commit', message: 'Kører kommando: git commit',
        status: 'done' },
      tekst('Færdig.'),
    ]
    const { container } = render(<FoldScenarie blocks={med} streaming />)
    expect(container.textContent).not.toContain('Kører kommando')
    expect(screen.getByText('git commit')).toBeInTheDocument()
  })

  it('lader INGEN bloktype forsvinde sporløst', () => {
    // `Element` returnerede `null` for alt den ikke kendte — ingen fejl,
    // ingen tom raekke, bare indhold der ikke var der. `progress` blev spist
    // paa praecis den maade indtil 23/9-2026.
    //
    // En `file`-blok er proevestenen, fordi dens EGEN kommentar i
    // sseProtocol.ts beskriver samme fejl fra 15/9: `foldToolResults` kendte
    // ikke typen og droppede den, saa filen aldrig naaede skaermen. Den
    // ligger her FOER det sidste kald, altsaa i arbejdsomraadet, hvor det er
    // `Element` og ikke BlocksRenderer der afgoer om den ses.
    const medFil: ContentBlock[] = [
      { type: 'file', filename: 'chatview-run.html', url: 'https://api.srvlab.dk/files/chatview-run.html', kilde: 'published' },
      kald('bash'),
      tekst('Svar.'),
    ]
    // `AttachmentBlock` slaar op i settings-konteksten. At den overhovedet
    // NAAR dertil er beviset: blokken bliver renderet i stedet for droppet.
    const { container } = render(
      <SettingsProvider initialConfig={{ apiBaseUrl: '', authToken: null }}>
        <FoldScenarie blocks={medFil} streaming />
      </SettingsProvider>,
    )
    expect(container.textContent).toContain('chatview-run.html')
  })

  it('viser +N −M på redigerende rækker', () => {
    // Bjoern 23/9-2026: «i raekkerne mangler +xx -xx diff for edit linjer».
    // `.rv-diffstat` fandtes som CSS, men ingen tegnede den — en doed klasse.
    const redigering: ContentBlock[] = [
      kald('edit_file', { path: 'app.css', old_text: 'a\nb', new_text: 'a\nb\nc\nd' }),
      tekst('Rettet.'),
    ]
    const { container } = render(<FoldScenarie blocks={redigering} streaming />)
    expect(container.querySelector('.rv-diffstat')?.textContent?.trim()).toBe('+4 −2')
    // Farverne skal komme fra desks EGNE klasser, ikke fra nye.
    expect(container.querySelector('.rv-diffstat .git-add')?.textContent).toBe('+4')
    expect(container.querySelector('.rv-diffstat .git-del')?.textContent).toBe('−2')
  })

  it('lader diff-tallene rulle som uret når de ændrer sig', () => {
    // Bjørn 18/11-2026: «kan de gøres rullende? lige som timeren?»
    // Cifrene er `RullendeCifre`s hjul, men `+`/`−` står UDEN om dem, så
    // notationen beholder sin grønne/røde farve. Målt i chromium før og
    // efter: rgb(86,211,100) og rgb(255,123,134) — uændret, også gennem
    // shimmerens tekstmaske. Hjulene arver ikke farven af sig selv
    // (`.rullende` sætter --fg-2), så `raekkevisning.css` binder dem.
    const med = (tilfoejet: number): ContentBlock[] => [
      { type: 'tool_use', id: 'w7', name: 'write_file', input: { path: 'f.ts', content: 'x' },
        result: `{"linjer_tilfoejet": ${tilfoejet}, "linjer_fjernet": 2}` },
      tekst('Skrevet.'),
    ]
    const { container, rerender } = render(<FoldScenarie blocks={med(4)} streaming />)
    // Første visning ruller ikke — hjulet monteres direkte på sit tal.
    expect(container.querySelectorAll('.rv-diffstat .hjul-ciffer--ind-op')).toHaveLength(0)
    expect(container.querySelector('.rv-diffstat .git-add .hjul-ciffer')?.textContent).toBe('4')
    expect(container.querySelector('.rv-diffstat .git-add')?.firstChild?.textContent).toBe('+')

    rerender(<FoldScenarie blocks={med(5)} streaming />)
    // 4 → 5: præcis én rulning pr. diffstat (rækken OG den foldbare
    // arbejdsknap tegner den), og `+` står stadig uden for hjulet.
    const addStats = container.querySelectorAll('.rv-diffstat .git-add')
    expect(addStats.length).toBeGreaterThan(0)
    for (const s of addStats) expect(s.querySelectorAll('.hjul-ciffer--ind-op')).toHaveLength(1)
    for (const s of addStats) expect(s.firstChild?.textContent).toBe('+')
  })

  it('viser grønne og røde diff-tal på den foldbare arbejdsrække', () => {
    const redigering: ContentBlock[] = [
      // To kald af SAMME værktøj i samme tur: id'et er kaldets identitet, så
      // de skal være forskellige (serveren giver dem hvert sit). Ellers deler
      // de React-nøgle og React advarer om `edit_file-1`.
      kald('edit_file', { path: 'a.ts', old_text: 'a', new_text: 'a\nb' }),
      kald('edit_file', { path: 'b.ts', old_text: 'c', new_text: 'c\nd\ne' }, undefined, 'edit_file-2'),
      tekst('Rettet.'),
    ]
    const { container, rerender } = render(<FoldScenarie blocks={redigering} streaming />)
    const tal = container.querySelector('.rv-arbejdsknap .rv-diffstat')
    expect(tal?.querySelector('.git-add')?.textContent).toBe('+5')
    expect(tal?.querySelector('.git-del')?.textContent).toBe('−2')
    rerender(<FoldScenarie blocks={redigering} streaming={false} />)
    if (container.querySelector('.rv-tur')?.getAttribute('aria-expanded') === 'false')
      fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.rv-arbejdsknap .rv-diffstat')?.textContent).toContain('+5')
  })

  it('bruger serverens målte tal frem for et gæt ud fra argumenterne', () => {
    // `write_file` kan klienten ikke regne slettede linjer for — den ved ikke
    // om filen fandtes. Serveren har filen i haanden og maaler rigtigt.
    const medResultat: ContentBlock[] = [
      { type: 'tool_use', id: 'w1', name: 'write_file', input: { path: 'x.ts', content: 'en\nto' },
        result: '{"linjer_tilfoejet": 9, "linjer_fjernet": 4}' },
      tekst('Skrevet.'),
    ]
    const { container } = render(<FoldScenarie blocks={medResultat} streaming />)
    expect(container.querySelector('.rv-diffstat')?.textContent?.trim()).toBe('+9 −4')
  })

  it('viser kun den side af diffen der faktisk har ændringer', () => {
    // Bjørn 15/11-2026: «hvis den ene er 0 skal den ikk vises … hvis det kun
    // er indsættelser X+ eller hvis det er fjernelse X- … vis diffen er begge
    // dele». Et `+0` er ikke et tal om arbejdet — en række der kun slettede
    // linjer skal ikke se ud som om den også skrev nye.
    const vis = (resultat: string) => {
      const blocks: ContentBlock[] = [
        { type: 'tool_use', id: 'w9', name: 'write_file', input: { path: 'f.ts', content: 'x' }, result: resultat },
        tekst('Skrevet.'),
      ]
      const r = render(<FoldScenarie blocks={blocks} streaming />)
      const stat = r.container.querySelector('.rv-diffstat')
      const ud = {
        tekst: stat?.textContent?.trim() ?? null,
        add: stat?.querySelector('.git-add')?.textContent ?? null,
        del: stat?.querySelector('.git-del')?.textContent ?? null,
        label: stat?.getAttribute('aria-label') ?? null,
      }
      r.unmount()
      return ud
    }

    // Kun indsættelser: +N, og INGEN −0.
    expect(vis('{"linjer_tilfoejet": 2, "linjer_fjernet": 0}')).toEqual({
      tekst: '+2', add: '+2', del: null, label: 'tilføjet 2 linjer',
    })
    // Kun fjernelser: −N, og INGEN +0.
    expect(vis('{"linjer_tilfoejet": 0, "linjer_fjernet": 3}')).toEqual({
      tekst: '−3', add: null, del: '−3', label: 'fjernet 3 linjer',
    })
    // Begge: begge, som før.
    expect(vis('{"linjer_tilfoejet": 1, "linjer_fjernet": 1}')).toEqual({
      tekst: '+1 −1', add: '+1', del: '−1', label: 'tilføjet 1 linje, fjernet 1 linje',
    })
    // Målt 0/0 er et svar fra serveren — men der er intet at vise.
    expect(vis('{"linjer_tilfoejet": 0, "linjer_fjernet": 0}')).toEqual({
      tekst: null, add: null, del: null, label: null,
    })
  })

  it('tegner INTET diff-tal på læsende værktøjer', () => {
    // «ingenting at vise» er en anden besked end «nul».
    const laesning: ContentBlock[] = [kald('read_file', { path: 'x.ts' }), tekst('Læst.')]
    const { container } = render(<FoldScenarie blocks={laesning} streaming />)
    expect(container.querySelector('.rv-diffstat')).toBeNull()
    expect(container.querySelector('.rv-arbejdsknap .rv-diffstat')).toBeNull()
  })

  it('bruger engelske etiketter (Bjørn 22/9-2026)', () => {
    render(<FoldScenarie blocks={TUR} streaming />)
    expect(screen.queryByText('Think')).not.toBeInTheDocument()
    expect(screen.getByText('Search')).toBeInTheDocument()
    expect(screen.getByText('Bash')).toBeInTheDocument()
  })

  it('viser Bash ved eget klik og bevarer markering ved klik i output', () => {
    const { container } = render(<FoldScenarie blocks={TUR} streaming />)
    const row = container.querySelector('.rv-r[data-kind="terminal"]')!
    const button = row.querySelector('button')!
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(row.querySelector('pre')).toBeNull()
    fireEvent.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'true')
    expect(row.querySelector('.rv-kh')).toHaveTextContent('curl -s /v1/models')
    expect(row.querySelector('pre')).toHaveTextContent('http=200 bytes=96185')
    fireEvent.click(row.querySelector('pre')!)
    expect(row.querySelector('pre')).toHaveTextContent('http=200 bytes=96185')
    expect(container).not.toHaveTextContent('Nøglen starter')
  })

  it('fold-pilen er et rigtigt ikon — teksttegnet ▸/▾ findes ikke længere', () => {
    const { container } = render(<FoldScenarie blocks={TUR} streaming />)
    // Bjørn 23/9-2026: «slippe for ▸ som ikon og så bare bruge den rigtige >».
    // Vagten er på TEGNET, ikke på markuppen: et ▸ kan snige sig ind igen via
    // en helt anden komponent, og så skal den fanges her.
    expect(container.textContent).not.toMatch(/[▸▾]/)
    expect(container.querySelectorAll('.lucide-chevron-right, .lucide-chevron-down').length)
      .toBeGreaterThan(0)
  })

  it('viser exit-koden ogsaa naar den er 0 (Bjørn 22/9-2026)', () => {
    // DSH's kilde skjuler «exit code 0» helt. Bjørn vil have tallet vist, som
    // i hans eget forlaeg — saa koden staar altid, og det er KUN farven der
    // er forbeholdt ikke-nul.
    const { container } = render(<FoldScenarie blocks={TUR} streaming />)
    const raekke = container.querySelector('.rv-r[data-kind="terminal"]')!
    fireEvent.click(raekke.querySelector('button')!)
    const term = raekke.querySelector('.rv-term')!
    expect(term.getAttribute('data-exit')).toBe('0')
    expect(term.querySelector('.rv-exit')?.textContent).toBe('exit code 0')
  })

  it('markerer en ikke-nul exit-kode', () => {
    const fejlTur: ContentBlock[] = [
      kald('bash', { command: 'pytest' },
        '{"result":{"stdout":"1 failed","exit_code":1}}'),
      tekst('Den fejlede.'),
    ]
    const { container } = render(<FoldScenarie blocks={fejlTur} streaming />)
    const raekke = container.querySelector('.rv-r')!
    fireEvent.click(raekke.querySelector('button')!)
    const term = raekke.querySelector('.rv-term')!
    expect(term.getAttribute('data-exit')).toBe('1')
    expect(term.querySelector('.rv-exit')?.textContent).toBe('exit code 1')
  })

  it('en besked uden værktøjskald får intet turhoved', () => {
    const { container } = render(<FoldScenarie blocks={[tekst('Ja, det passer.')]} streaming={false} />)
    expect(container.querySelector('.rv-tur')).toBeNull()
    expect(screen.getByText('Ja, det passer.')).toBeInTheDocument()
  })

  it('kan åbnes igen efter turen er slut', () => {
    render(<FoldScenarie blocks={TUR} streaming={false} varighedSekunder={65} />)
    fireEvent.click(screen.getByRole('button', { name: /Arbejdet 1m 5s/ }))
    expect(screen.getByText('Bash')).toBeInTheDocument()
  })
})

describe('raekkevisning.css', () => {
  // Stien er fra pakkeroden: vitest koerer med cwd = apps/jarvis-desk.
  const css = readFileSync(resolve('src/styles/raekkevisning.css'), 'utf8')

  it('folder med en grid-raekke — ikke med display:none', () => {
    const sharedCss = readFileSync(resolve('src/styles/chat-flow.css'), 'utf8')
    // 21/11-2026 (Bjørn: «så skal foldet bar matche ord animationen.. lige nu
    // sker foldet i et blink»). Gruppen blev fjernet med `hidden`, altsaa
    // `display: none` i ÉN frame, og der var ingen hoejde at animere fra.
    // Nu bliver den ydre ramme i layoutet og glider `1fr → 0fr`.
    //
    // Historikken staar: 22/9-2026 kostede den manglende `[hidden]`-regel tre
    // symptomer, fordi `.rv-gruppe` fik `display:flex`. Den regel er ikke
    // glemt — den er overfloedig, fordi gruppen ikke laengere fjernes.
    // jsdom kan ikke se en transition, saa kilden maales.
    expect(sharedCss).toMatch(/\.chat-flow-gruppe-ydre\s*\{[^}]*grid-template-rows:\s*1fr/)
    expect(sharedCss).toMatch(/\.chat-flow-gruppe-ydre\[data-aaben='false'\]\s*\{[^}]*grid-template-rows:\s*0fr/)
    // Uden disse to kollapser raekken ikke under sit indholds mindste hoejde,
    // og `0fr` bliver til fuld hoejde — folden ville se ud som om den intet
    // gjorde, hvilket er praecis det blink vi fjerner.
    expect(sharedCss).toMatch(/\.chat-flow-gruppe-ydre > \.chat-flow-gruppe\s*\{[^}]*min-height:\s*0[^}]*overflow:\s*(?:hidden|clip)/)
    expect(css).toMatch(/\.rv-arbejdsdetaljer\[hidden\]\s*\{\s*display:\s*none/)
  })

  it('har ingen rygrad — stregen gennem gruppen er fjernet', () => {
    // Bjørn 24/9-2026: «det hele.... synes den er grim» → «Fjern stregen helt».
    // Det var en 1px lodret linje gennem hver udfoldet gruppe, med ikonerne
    // siddende på den. Vagt, så den ikke sniger sig ind igen ad en anden vej.
    expect(css).not.toMatch(/rv-gruppe::before/)
    expect(css).not.toMatch(/rv-ikon\s*\{[^}]*background/)
  })

  it('skjuler ikke exit-koden, og farver kun ikke-nul', () => {
    // jsdom indlaeser ingen CSS, saa raekke-testene ovenfor kan ikke se om
    // koden faktisk er synlig. Kilden maales.
    expect(css).not.toMatch(/data-exit='0'\]\s*\.rv-exit\s*\{[^}]*display:\s*none/)
    expect(css).toMatch(/:not\(\[data-exit='0'\]\)\s*\.rv-exit\s*\{[^}]*color:\s*var\(--error-fg\)/)
  })

  it('scoper ALT under .raekkevisning, så bobblevisningen ikke rammes', () => {
    // Vi deler stylesheet med bobblevisningen. En regel som `.rv-r { ... }`
    // uden rod-klassen ville ramme klasser vi ikke ejer.
    // Kommentarerne SKAL stripes foerst. Uden det laeser en regex-vagt
    // kommentartekst som selektorer og maaler naesten ingenting — den
    // foerste udgave af denne test rapporterede «/* Diff — maalt: +/-» som
    // en uscopet selektor.
    const uden = css.replace(/\/\*[\s\S]*?\*\//g, '')
    const uscopede = [...uden.matchAll(/(^|\})\s*([^@{}]+?)\s*\{/g)]
      .map((m) => m[2] ?? '')
      .flatMap((s) => s.split(','))
      .map((s) => s.trim())
      .filter((s) => s.length > 0)
      // keyframe-trin (`0%`, `90%, 100%`) er ikke selektorer
      .filter((s) => !/^(\d|from\b|to\b)/.test(s))
      .filter((s) => !s.includes('.raekkevisning') && !s.includes('.composer-tal'))
      // `.rv-widget*` er den ENE bevidste undtagelse (15/10-2026): `WidgetBlock`
      // bruges i BEGGE visninger, og bobblevisningen har ingen `.raekkevisning`-
      // rod — scopet gav widget'en ingen styling der (inline-iframe, 4px-stribe).
      // Klassen sættes KUN af WidgetBlock, så den kan ikke ramme noget fremmed.
      .filter((s) => !s.startsWith('.rv-widget'))
      // `.rv-code-look` er den ANDEN bevidste undtagelse (6/12-2026): chat mode
      // viser runder UDEN FOR hoveds fold, og den container har ingen
      // `.raekkevisning`-rod — den baerer font, tokens og `> * + *`-marginer,
      // som ikke hoerer der. Klassen saettes KUN af `ChatFlowPresentation`, og
      // reglerne kraever desuden `[data-code-round]`, som kun `Arbejdsrunde`
      // saetter i code-look. Bobblevisningen kan derfor ikke rammes.
      .filter((s) => !s.startsWith('.rv-code-look'))
    expect(uscopede).toEqual([])
  })
})

describe('shimmer og glimt på compositoren i den aktive rundelinje (2/12-2026, 2. udgave)', () => {
  const css = readFileSync(resolve(__dirname, '../../styles/raekkevisning.css'), 'utf8')
  const kf = (navn: string) => css.match(new RegExp(`@keyframes ${navn} \\{[^}]*\\{[^}]*\\}[^}]*\\{[^}]*\\}\\s*\\}`))?.[0] ?? ''
  const aktiv = (variant?: string) => {
    if (variant) localStorage.setItem('jarvis-desk:titel-crossfade', variant)
    try {
      const r = render(<FoldScenarie blocks={[statusKald('read_file', { path: 'app.ts' }, 'running')]} streaming workingStep="Læser kildefilerne" />)
      return r
    } finally { localStorage.removeItem('jarvis-desk:titel-crossfade') }
  }

  it('den aktive linje bærer shimmer-gpu ved siden af shimmer, og titlen har en lyskopi i et vindue', async () => {
    const { container } = aktiv()
    const indhold = container.querySelector('.rv-arbejdsindhold')!
    expect(indhold.className).toContain('shimmer')
    expect(indhold.className).toContain('shimmer-gpu')
    const kopi = container.querySelector('.rv-titelGlidInd > .shimmer-v > .shimmer-i')
    expect(kopi).not.toBeNull()
    await waitFor(() => expect(kopi!.getAttribute('data-t')).toBe('Læser kildefilerne'))
  })

  it('lyskopien ændrer IKKE textContent: titlen læses og testes uændret (kopien er data-t + ::before)', async () => {
    const { container } = aktiv()
    await waitFor(() => expect(container.querySelector('.rv-titelGlidInd')!.textContent).toBe('Læser kildefilerne'))
    expect(container.querySelector('.rv-arbejdsfortaelling')!.textContent).toBe('Læser kildefilerne')
    expect(container.querySelector('.shimmer-v')).toHaveAttribute('aria-hidden', 'true')
  })

  it('kopien følger titlen når den skifter', async () => {
    const { container, rerender } = aktiv()
    rerender(<FoldScenarie blocks={[statusKald('read_file', { path: 'app.ts' }, 'running')]} streaming workingStep="Kører testsuiten" />)
    await waitFor(() => expect(container.querySelector('.shimmer-i')!.getAttribute('data-t')).toBe('Kører testsuiten'))
  })

  it('de to andre titelvarianter (organisk, original) har hverken lyskopi eller shimmer-gpu og beholder den gamle shimmer', () => {
    for (const v of ['organisk', 'original']) {
      const { container, unmount } = aktiv(v)
      expect(container.querySelector('.shimmer-v'), v).toBeNull()
      expect(container.querySelector('.shimmer-gpu'), v).toBeNull()
      expect(container.querySelector('.rv-arbejdsindhold')!.className, v).toContain('shimmer')
      unmount()
    }
  })

  it('en afsluttet linje har hverken shimmer, shimmer-gpu eller lyskopi', () => {
    const { container } = render(<FoldScenarie blocks={[statusKald('read_file', { path: 'app.ts' }, 'done'), tekst('Svar.')]} streaming={false} />)
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.shimmer-gpu')).toBeNull()
    expect(container.querySelector('.shimmer-v')).toBeNull()
  })

  it('INGEN klip-til-tekst-teknik i shimmer-reglerne: ingen mask-clip i kode (kun i kommentaren), ingen ::after-bånd på tekstbæreren', () => {
    const udenKommentarer = css.replace(/\/\*[\s\S]*?\*\//g, '')
    expect(udenKommentarer).not.toMatch(/mask-clip/)
    expect(udenKommentarer).not.toMatch(/\.shimmer-gpu[^{]*::after/)
  })

  it('vindue og kopi animeres med transform (compositoren) — aldrig med background-position eller mask-position, og kopien flyttes modsat vinduet', () => {
    for (const navn of ['rv-shimmer-v', 'rv-shimmer-i', 'rv-glimt-vindue', 'rv-glimt-ikon']) {
      const k = kf(navn)
      expect(k, navn).toContain('transform: translateX(')
      expect(k, navn).not.toMatch(/background-position|mask-position/)
    }
    // modsat bevægelse: vindue -100 % → 200 %, kopi +50 % → -100 % (kopien er dobbelt så bred som vinduet)
    expect(kf('rv-shimmer-v')).toMatch(/translateX\(-100%\)[\s\S]*translateX\(200%\)/)
    expect(kf('rv-shimmer-i')).toMatch(/translateX\(50%\)[\s\S]*translateX\(-100%\)/)
  })

  it('vinduet er 50 % bredt, med statisk gradientmaske og overflow hidden; banen er 1,8 s med 300 ms opstart', () => {
    expect(css).toMatch(/\.raekkevisning \.shimmer-v \{[^}]*width: 50%;[^}]*overflow: hidden;[^}]*mask-image: linear-gradient\(90deg, transparent, #000 50%, transparent\)[^}]*animation: rv-shimmer-v 1\.8s linear infinite 300ms/)
    expect(css).toMatch(/\.raekkevisning \.shimmer-i \{[^}]*width: 200%;[^}]*animation: rv-shimmer-i 1\.8s linear infinite 300ms/)
  })

  it('reduceret bevægelse skjuler vinduet og glimtvinduet', () => {
    expect(css).toMatch(/prefers-reduced-motion: reduce\) \{[^]*\.shimmer-v \{ display: none; \}[^]*\.rv-glimt-vindue \{ display: none; \}/)
  })

  it('foldpilens glimt ligger i et vindue', () => {
    const { container } = aktiv()
    expect(container.querySelector('.rv-turC .rv-glimt-vindue > .rv-ikon-glimt')).not.toBeNull()
  })
})
