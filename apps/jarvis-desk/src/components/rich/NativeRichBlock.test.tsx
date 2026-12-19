import { describe, expect, it, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { fireEvent, render, screen } from '@testing-library/react'
import { FladeKontrolContext, NativeRichBlock, parseNativeRichSpec } from './NativeRichBlock'
import { WidgetPrompt } from './WidgetBlock'
import { FladeDeferredTurnContext } from '../../lib/fladeDeferredTurn'

describe('NativeRichBlock', () => {
  it('afviser ukendt, ugyldig og for stor struktur', () => {
    expect(parseNativeRichSpec('{')).toBeNull()
    expect(parseNativeRichSpec('{"type":"chart"}')).toBeNull()
    const spec = parseNativeRichSpec(JSON.stringify({
      type: 'stats', items: Array.from({ length: 20 }, (_, i) => ({ label: `L${i}`, value: `${i}` })),
    }))
    expect(spec?.type).toBe('stats')
    if (spec?.type === 'stats') expect(spec.items).toHaveLength(8)
  })

  it.each([
    [{ type: 'callout', tone: 'warning', title: 'Pas på', body: 'Noget vigtigt' }, 'Noget vigtigt'],
    [{ type: 'stats', title: 'Tal', items: [{ label: 'Fart', value: '42', detail: 'ms' }] }, '42'],
    [{ type: 'timeline', title: 'Plan', items: [{ time: 'Nu', title: 'Byg', detail: 'Først', status: 'current' }] }, 'Byg'],
    [{ type: 'comparison', title: 'Valg', columns: ['A', 'B'], rows: [{ label: 'Pris', values: ['1', '2'] }] }, 'Pris'],
    [{ type: 'location', title: 'Her', address: 'København' }, 'Åbn kort'],
  ])('renderer %s', (spec, expected) => {
    render(<NativeRichBlock code={JSON.stringify(spec)} />)
    expect(screen.getByText(expected)).toBeInTheDocument()
  })

  it('sender valg med synligt oprindelsesmærke', () => {
    const send = vi.fn()
    render(<WidgetPrompt.Provider value={send}><NativeRichBlock code={JSON.stringify({
      type: 'choices', title: 'Vælg', options: [{ label: 'Fortsæt', prompt: 'gør det' }],
    })} /></WidgetPrompt.Provider>)
    fireEvent.click(screen.getByRole('button', { name: 'Fortsæt' }))
    expect(send).toHaveBeenCalledWith('[fra valgkort] gør det')
  })

  it('tool-fladen får legacy-resultatet ind i sig selv og reviderer adressen', async () => {
    const run = vi.fn(async (request) => ({
      status: 'delivered' as const, retryable: false as const,
      result: { temperature: 12 },
      address: { ...request.address, contentRevision: 1 },
    }))
    render(<FladeKontrolContext.Provider value><FladeDeferredTurnContext.Provider value={{
      accountId: 'owner-1', conversationId: 'chat-1', sourceMessageId: 'msg-1', run,
    }}><NativeRichBlock code={JSON.stringify({
      type: 'tool', title: 'Vejret', tool: 'weather',
      arguments: { location: 'Svendborg' }, label: 'Hent vejret',
    })} /></FladeDeferredTurnContext.Provider></FladeKontrolContext.Provider>)
    fireEvent.click(screen.getByRole('button', { name: 'Hent vejret' }))
    expect(await screen.findByText(/temperature/)).toHaveTextContent('12')
    expect(run.mock.calls[0]?.[0].address).toMatchObject({
      conversationId: 'chat-1', sourceMessageId: 'msg-1', contentRevision: 0,
    })
  })

  it('viser det registrerede rutineresultat som læsbar tekst i kortet', async () => {
    const run = vi.fn(async (request) => ({
      status: 'delivered' as const, retryable: false as const,
      result: 'Daglig plan — active', address: request.address,
    }))
    render(<FladeKontrolContext.Provider value><FladeDeferredTurnContext.Provider value={{
      accountId: 'owner-1', conversationId: 'chat-1', sourceMessageId: 'msg-1', run,
    }}><NativeRichBlock code={JSON.stringify({
      type: 'tool', title: 'Rutiner', tool: 'list_my_routines', arguments: {}, label: 'Vis rutiner',
    })} /></FladeDeferredTurnContext.Provider></FladeKontrolContext.Provider>)
    fireEvent.click(screen.getByRole('button', { name: 'Vis rutiner' }))
    expect(await screen.findByText('Daglig plan — active')).toBeInTheDocument()
    expect(run.mock.calls[0]?.[0].tool).toBe('list_my_routines')
  })

  it('retryable tool-fejl viser en aktiv Prøv igen-knap', async () => {
    const run = vi.fn(async (request) => ({
      status: 'failed' as const, kode: 'tool_failed' as const, besked: 'netværk', retryable: true, address: request.address,
    }))
    render(<FladeKontrolContext.Provider value><FladeDeferredTurnContext.Provider value={{
      accountId: '', conversationId: 'chat-1', sourceMessageId: 'msg-1', run,
    }}><NativeRichBlock code={JSON.stringify({
      type: 'tool', title: 'Vejret', tool: 'weather', arguments: {}, label: 'Hent',
    })} /></FladeDeferredTurnContext.Provider></FladeKontrolContext.Provider>)
    fireEvent.click(screen.getByRole('button', { name: 'Hent' }))
    expect(await screen.findByRole('button', { name: 'Prøv igen' })).toBeEnabled()
    fireEvent.click(screen.getByRole('button', { name: 'Prøv igen' }))
    expect(run).toHaveBeenCalledTimes(2)
  })

  // Handlings-udfaldet (14/11-2026). Tre påstande, og den tredje er den
  // vigtigste: chat mode skal vise en ÆRLIG fejl, og code mode skal være
  // UÆNDRET. Uden den tredje kunne jeg have ændret maskinrummet uden at se det.
  const valgkort = JSON.stringify({
    type: 'choices', title: 'Vælg', options: [{ label: 'Fortsæt', prompt: 'gør det' }],
  })

  it('chat mode: en afvist handling vises — ikke en tavs død knap', () => {
    const send = vi.fn(() => ({ status: 'failed' as const, kode: 'component_unavailable' as const, besked: '', retryable: false }))
    render(<FladeKontrolContext.Provider value><WidgetPrompt.Provider value={send}>
      <NativeRichBlock code={valgkort} />
    </WidgetPrompt.Provider></FladeKontrolContext.Provider>)
    fireEvent.click(screen.getByRole('button', { name: 'Fortsæt' }))
    expect(screen.getByRole('note')).toHaveTextContent('kan ikke sende herfra')
  })

  it('chat mode: en afleveret handling tier — turen fortsætter selv i tråden', () => {
    const send = vi.fn(() => ({ status: 'delivered' as const, retryable: false as const }))
    render(<FladeKontrolContext.Provider value><WidgetPrompt.Provider value={send}>
      <NativeRichBlock code={valgkort} />
    </WidgetPrompt.Provider></FladeKontrolContext.Provider>)
    fireEvent.click(screen.getByRole('button', { name: 'Fortsæt' }))
    expect(send).toHaveBeenCalledWith('[fra valgkort] gør det')
    expect(screen.queryByRole('note')).toBeNull()
  })

  it('code mode: uden provider er knappen stadig deaktiveret — uændret', () => {
    // Ingen `FladeKontrolContext` = code mode (default er falsk).
    render(<NativeRichBlock code={valgkort} />)
    expect(screen.getByRole('button', { name: 'Fortsæt' })).toBeDisabled()
  })

  // `control` (14/11-2026): den FØRSTE flade med lokal state. Det der skal
  // måles er ikke at den ser rigtig ud — det er at slideren rykker UDEN at et
  // modelkald går ud. `send` må ikke blive kaldt én eneste gang.
  const kontrol = (felter: unknown[], title = '') => JSON.stringify({ type: 'control', title, fields: felter })
  const slider = { kind: 'slider', bind: 'timer', label: 'Timer', min: 1, max: 24, step: 1, value: 8 }

  it('slideren rykker lokalt — nul modelkald', () => {
    const send = vi.fn()
    render(<FladeKontrolContext.Provider value><WidgetPrompt.Provider value={send}>
      <NativeRichBlock code={kontrol([slider, { kind: 'text', text: 'Du har valgt {timer} timer.' }])} />
    </WidgetPrompt.Provider></FladeKontrolContext.Provider>)
    const input = screen.getByRole('slider') as HTMLInputElement
    expect(input.value).toBe('8')
    fireEvent.change(input, { target: { value: '15' } })
    expect(input.value).toBe('15')
    // Det er hele pointen: teksten regnes om lokalt, og der gik intet run ud.
    expect(screen.getByText('Du har valgt 15 timer.')).toBeInTheDocument()
    expect(send).not.toHaveBeenCalled()
  })

  it('filtrerer felter væk der ikke kan bindes eller har ulovligt interval', () => {
    // Uden `bind` er der intet at holde state i — feltet ville se interaktivt
    // ud uden at være det.
    const udenBind = parseNativeRichSpec(kontrol([{ kind: 'slider', label: 'L', min: 1, max: 2, value: 1 }]))
    expect(udenBind).toBeNull()
    // `max <= min` giver et håndtag der ikke kan trækkes.
    expect(parseNativeRichSpec(kontrol([{ ...slider, min: 10, max: 2 }]))).toBeNull()
    // Kun tekstfelter er ingen kontrol.
    expect(parseNativeRichSpec(kontrol([{ kind: 'text', text: 'hej' }]))).toBeNull()
  })

  it('afviser NaN og Infinity — de ER tal for typeof, men ikke for en slider', () => {
    // Målt: `typeof NaN === 'number'` slipper igennem en naiv kontrol og giver
    // `value={NaN}`, altså en tavs tom slider uden fejl nogen steder.
    expect(parseNativeRichSpec(kontrol([{ ...slider, min: NaN }]))).toBeNull()
    expect(parseNativeRichSpec(kontrol([{ ...slider, max: Infinity }]))).toBeNull()
    // En `value` uden for intervallet klem-mes ind i stedet for at kassere.
    const klemt = parseNativeRichSpec(kontrol([{ ...slider, value: 999 }]))
    expect(klemt?.type === 'control' && klemt.fields[0]).toMatchObject({ value: 24 })
  })

  it('er gated: uden chat-flaget vises fladen slet ikke', () => {
    // `BlocksRenderer` deles med code mode. Default i konteksten er falsk, så
    // glemmer nogen at sætte flaget, forsvinder fladen frem for at dukke op i
    // maskinrummet.
    const { container } = render(<NativeRichBlock code={kontrol([slider])} />)
    expect(container.querySelector('.native-control')).toBeNull()
  })

  // `box` (14/11-2026): en flade der bærer børn. Den ÆGTE test er ikke at den
  // ser rigtig ud, men at en tur med en nestet flade ikke koster ét eneste
  // modelkald: hverken `send` (WidgetPrompt) eller netværket må røres.
  const box = (children: unknown[], title = '') => JSON.stringify({ type: 'box', title, children })
  const callout = { type: 'callout', title: 'Barn', body: 'Indre tekst' }
  const dyb = (n: number): Record<string, unknown> =>
    n <= 1 ? callout : { type: 'box', title: `niveau${n}`, children: [dyb(n - 1)] }

  it('GUARD: en nestet flade koster nul modelkald', () => {
    const send = vi.fn()
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(() => Promise.reject(new Error('intet netværk')))
    try {
      render(<FladeKontrolContext.Provider value><WidgetPrompt.Provider value={send}>
        <NativeRichBlock code={box([
          callout,
          { type: 'box', title: 'indre', children: [
            { type: 'control', title: 'K', fields: [slider, { kind: 'text', text: 'Du har valgt {timer} timer.' }] },
          ] },
        ], 'Ydre')} />
      </WidgetPrompt.Provider></FladeKontrolContext.Provider>)
      expect(screen.getByText('Indre tekst')).toBeInTheDocument()
      // Slideren to lag nede rykker lokalt og ændrer barnets tekst.
      fireEvent.change(screen.getByRole('slider'), { target: { value: '15' } })
      expect(screen.getByText('Du har valgt 15 timer.')).toBeInTheDocument()
      expect(send).not.toHaveBeenCalled()
      expect(fetchSpy).not.toHaveBeenCalled()
    } finally {
      fetchSpy.mockRestore()
    }
  })

  it('GUARD: form-felter læser værdien FØR state-kaldet — ikke fra et tømt event', () => {
    // Målt 14/11-2026: `select` og `toggle` læste `e.currentTarget` inde i
    // opdateringsfunktionen. React nulstiller `currentTarget` når handleren
    // returnerer, så den kørende funktion læste `.value` af `null` og kastede
    // «Cannot read properties of null (reading 'value')». Hele beskeden faldt
    // ud af visningen. Slideren var upåvirket, fordi den læste værdien ud i en
    // lokal variabel først — det er mønstret de to andre nu følger.
    //
    // VAGTEN LÆSER KILDEN, fordi en adfærdstest ikke kan fange det: jsdom
    // nulstiller ikke `currentTarget` som en rigtig browser gør, så mutations-
    // prøven bestod med den brækkede kode. Målt, ikke antaget.
    const kilde = readFileSync(resolve(process.cwd(), 'src/components/rich/NativeRichBlock.tsx'), 'utf8')
    expect(kilde).not.toMatch(/setKontrolVaerdi\(\(forrige\)\s*=>\s*\(\{[^}]*e\.currentTarget/)
    // (19/12/2026) Tre nu: select, toggle og form-input — alle læser værdien
    // ud af eventet FØR state-kaldet.
    expect(kilde.match(/const v = e\.currentTarget\.(value|checked)/g) ?? []).toHaveLength(3)

    const send = vi.fn()
    const form = JSON.stringify({
      type: 'form', title: 'Prøv',
      fields: [
        { kind: 'select', bind: 'vej', label: 'Vej', options: ['Nesting', 'Katalog', 'DIL'], value: 'Nesting' },
        { kind: 'toggle', bind: 'kode', label: 'Rør code mode', value: false },
        { kind: 'text', text: 'Vej: {vej} — kode: {kode}' },
      ],
    })
    render(<FladeKontrolContext.Provider value><WidgetPrompt.Provider value={send}>
      <NativeRichBlock code={form} />
    </WidgetPrompt.Provider></FladeKontrolContext.Provider>)

    // Ingen af de to kald må kaste — det var selve fejlen.
    const valg = screen.getByRole('combobox') as HTMLSelectElement
    expect(() => fireEvent.change(valg, { target: { value: 'DIL' } })).not.toThrow()
    expect(valg.value).toBe('DIL')
    // (14/11-2026) `{kode}` viser nu `false` FØR toggle'en er rørt. Før stod
    // den råt som `{kode}`, fordi `interpolér` kun slog op i den RØRTE state —
    // så checkboxen viste `false` mens teksten viste `{kode}`. To svar på
    // samme spørgsmål på samme skærm. Nu lægger `interpolér` feltets
    // medfødte værdi i konteksten, så teksten siger det samme som kontrollen.
    expect(screen.getByText('Vej: DIL — kode: false')).toBeInTheDocument()

    const knap = screen.getByRole('checkbox') as HTMLInputElement
    expect(() => fireEvent.click(knap)).not.toThrow()
    expect(knap.checked).toBe(true)
    expect(screen.getByText('Vej: DIL — kode: true')).toBeInTheDocument()

    // Stadig nul modelkald: hele pointen med lokal state.
    expect(send).not.toHaveBeenCalled()
  })

  it('box med børn renderer dem rekursivt', () => {
    render(<NativeRichBlock code={box([callout, { type: 'box', title: 'Indre', children: [callout] }], 'Ydre')} />)
    expect(screen.getByLabelText('Ydre')).toBeInTheDocument()
    expect(screen.getByLabelText('Indre')).toBeInTheDocument()
    expect(screen.getAllByText('Indre tekst')).toHaveLength(2)
  })

  it('box med ukendt barnetype: barnet filtreres væk, boxen vises', () => {
    render(<NativeRichBlock code={box([{ type: 'chart', title: 'X' }, 'streng', 42, callout], 'Ydre')} />)
    expect(screen.getByLabelText('Ydre')).toBeInTheDocument()
    expect(screen.getByText('Indre tekst')).toBeInTheDocument()
    // Kun ukendte børn = intet at bære = ingen flade (ligesom stats uden items).
    expect(parseNativeRichSpec(box([{ type: 'chart' }]))).toBeNull()
  })

  it('box i dybde 4 afvises (dybde 3 er det yderste)', () => {
    expect(parseNativeRichSpec(JSON.stringify(dyb(4)))?.type).toBe('box')
    // Fire bokse i hinanden: den inderste (dybde 4) afvises, og de tomme
    // forfædre falder med den — der er ingen børn tilbage at bære.
    const fire = { type: 'box', children: [{ type: 'box', children: [{ type: 'box', children: [{ type: 'box', children: [callout] }] }] }] }
    expect(parseNativeRichSpec(JSON.stringify(fire))).toBeNull()
    // Men et søskendebarn ved siden af den afviste bliver stående.
    const med = { type: 'box', title: 'Rod', children: [callout, { type: 'box', children: [{ type: 'box', children: [{ type: 'box', children: [callout] }] }] }] }
    const spec = parseNativeRichSpec(JSON.stringify(med))
    expect(spec?.type === 'box' && spec.children).toHaveLength(1)
  })

  it('uafsluttet JSON i et barn kaster ikke', () => {
    const halv = box([callout]).slice(0, -12)
    expect(() => parseNativeRichSpec(halv)).not.toThrow()
    expect(parseNativeRichSpec(halv)).toBeNull()
    expect(() => render(<NativeRichBlock code={halv} />)).not.toThrow()
  })

  // Målt 24/10-2026: boksen fik alle seks flader til at skære sig ud af
  // brødteksten. Data (comparison/timeline/stats) skal ligge i tekstens
  // materiale; kun objekter (callout/choices/location) skal skille sig ud.
  it.each([
    [{ type: 'callout', title: 'T', body: 'B' }, true],
    [{ type: 'choices', title: 'T', options: [{ label: 'A', prompt: 'a' }] }, true],
    [{ type: 'location', title: 'T', address: 'K' }, true],
    [{ type: 'stats', title: 'T', items: [{ label: 'L', value: 'V' }] }, false],
    [{ type: 'timeline', title: 'T', items: [{ title: 'X' }] }, false],
    [{ type: 'comparison', title: 'T', columns: ['A', 'B'], rows: [{ label: 'R', values: ['1', '2'] }] }, false],
  ])('boks kun på objekter: %s', (spec, boxed) => {
    const { container } = render(<NativeRichBlock code={JSON.stringify(spec)} />)
    const el = container.querySelector('.native-rich')
    expect(el).toBeInTheDocument()
    expect(el!.classList.contains('native-card')).toBe(boxed)
  })

  // Scenarie 46 i acceptmatrixen: sortering på en tabel sker lokalt i
  // browseren og koster intet modelkald. Klikket rører kun denne visning.
  it('scenarie 46: tabel-sortering er lokal og laver intet modelkald', () => {
    const hent = vi.fn()
    const oprindelig = globalThis.fetch
    globalThis.fetch = hent as unknown as typeof fetch
    try {
      render(<NativeRichBlock code={JSON.stringify({
        type: 'table', title: 'Tal', columns: ['Navn', 'Tal'],
        rows: [['b', '10'], ['a', '9']],
      })} />)
      const foersteRaekke = () => screen.getAllByRole('row')[1]!.textContent
      expect(foersteRaekke()).toContain('b')
      fireEvent.click(screen.getByRole('button', { name: 'Tal' }))
      // 9 før 10: tal sorteres som tal, ikke som tekst.
      expect(foersteRaekke()).toContain('a')
      expect(foersteRaekke()).toContain('9')
      expect(hent).not.toHaveBeenCalled()
    } finally {
      globalThis.fetch = oprindelig
    }
  })
})
