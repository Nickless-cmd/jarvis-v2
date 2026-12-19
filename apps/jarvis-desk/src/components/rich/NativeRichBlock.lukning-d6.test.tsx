// Lukning D6 (acceptscenarie 25, 71, 72, 74, 75): hele fladekataloget — ikke
// kun table/control/form/stats — målt i jsdom. Det er IKKE en rigtig browser
// og IKKE en rigtig skærmlæser; layout, ægte berøring og ægte offline-netværk
// kan kun måles i en browser (se resultat.md, «målte begrænsninger»).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, within, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {
  FladeApiContext, FladeKontrolContext, FladePraesentationContext, NativeRichBlock,
} from './NativeRichBlock'
import { WidgetPrompt } from './WidgetBlock'

const apiFetch = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', () => ({ apiFetch }))
afterEach(() => { cleanup(); apiFetch.mockReset(); vi.unstubAllGlobals() })

// Ét eksempel pr. katalogtype der kan renderes uden vært-infrastruktur.
// `tool`, `html` og `scene` udelades bevidst: de kræver henholdsvis en
// værktøjsgateway, en sandboxet iframe og et udtryksprogram og har egne tests.
const KATALOG: Record<string, unknown> = {
  box: { type: 'box', title: 'Samling', children: [{ type: 'stats', title: 'Indre', items: [{ label: 'a', value: '1' }] }, { type: 'callout', tone: 'info', title: 'Note', body: 'Tekst' }] },
  callout: { type: 'callout', tone: 'warning', title: 'Pas på', body: 'Noget vigtigt' },
  stats: { type: 'stats', title: 'Tal', items: [{ label: 'Fart', value: '42' }] },
  timeline: { type: 'timeline', title: 'Plan', items: [{ title: 'Byg', status: 'current' }, { title: 'Test', status: 'next' }] },
  comparison: { type: 'comparison', title: 'Valg', columns: ['A', 'B'], rows: [{ label: 'Pris', values: ['1', '2'] }] },
  choices: { type: 'choices', title: 'Vælg', options: [{ label: 'Ja', prompt: 'ja tak' }, { label: 'Nej', prompt: 'nej tak' }] },
  control: { type: 'control', title: 'Kapacitet', fields: [{ kind: 'slider', bind: 'timer', label: 'Timer', min: 1, max: 24, step: 1, value: 8 }] },
  keyvalue: { type: 'keyvalue', title: 'Fakta', items: [{ key: 'By', value: 'Aarhus' }] },
  progress: { type: 'progress', title: 'Status', items: [{ label: 'Bygning', value: 3, max: 10 }] },
  quote: { type: 'quote', title: 'Citat', text: 'Hej verden', source: 'Kilde', href: '' },
  code: { type: 'code', title: 'Kode', path: 'a.ts', language: 'ts', code: 'const a = 1', start: 1 },
  tabs: { type: 'tabs', title: 'Faner', tabs: [{ label: 'Et', children: [{ type: 'stats', title: 'S1', items: [{ label: 'x', value: '1' }] }] }, { label: 'To', children: [{ type: 'stats', title: 'S2', items: [{ label: 'y', value: '2' }] }] }, { label: 'Tre', children: [{ type: 'callout', tone: 'info', title: 'C3', body: 'b' }] }] },
  table: { type: 'table', title: 'Tabel', columns: ['Navn', 'Tal'], rows: [['b', '10'], ['a', '9']] },
  chart: { type: 'chart', title: 'Graf', kind: 'bar', labels: ['man', 'tir'], series: [{ name: 'Salg', values: [3, 5] }] },
  form: { type: 'form', title: 'Formular', fields: [{ kind: 'slider', bind: 'n', label: 'Antal', min: 1, max: 10, step: 1, value: 2 }, { kind: 'select', bind: 'v', label: 'Vej', options: ['A', 'B'], value: 'A' }, { kind: 'toggle', bind: 'k', label: 'Kode', value: false }] },
  tree: { type: 'tree', title: 'Struktur', items: [{ name: 'src', kind: 'dir', depth: 0, note: '' }, { name: 'a.ts', kind: 'file', depth: 1, note: 'ny' }] },
  diff: { type: 'diff', title: 'Ændring', path: 'a.ts', old: 'a', new: 'b' },
  'leverance-status': { type: 'leverance-status', title: 'Leverance', items: [{ label: 'Rapport', status: 'leveret', bevis: 'fil:1' }] },
  location: { type: 'location', title: 'Her', address: 'København', latitude: 55.6, longitude: 12.5 },
}
const TYPER = Object.keys(KATALOG)
// `control` og `form` er Chat Mode-only med vilje (NativeRichBlock.tsx: «Visningen
// skal eksplicit give adgang; default er lukket») — Code mode returnerer null.
const KUN_CHAT = new Set(['control', 'form'])

type Tilstand = 'chat' | 'code'
function visFlade(spec: unknown, tilstand: Tilstand = 'chat', send = vi.fn()) {
  return render(
    <FladeKontrolContext.Provider value={tilstand === 'chat'}>
      <WidgetPrompt.Provider value={tilstand === 'chat' ? send : null}>
        <NativeRichBlock code={JSON.stringify(spec)} />
      </WidgetPrompt.Provider>
    </FladeKontrolContext.Provider>,
  )
}

/** Fladens tilgængelighedsfodaftryk: rolle + navn for alle semantiske/interaktive noder. */
function traeFodaftryk(root: HTMLElement): string[] {
  const sel = 'section,aside,blockquote,[role],button,input,select,a,table,th,dl,ul,ol,svg,h4'
  return Array.from(root.querySelectorAll<HTMLElement>(sel)).map((el) => {
    const navn = el.getAttribute('aria-label') ?? el.getAttribute('aria-labelledby') ?? (el.matches('button,h4,th') ? el.textContent : '')
    return `${el.tagName.toLowerCase()}|${el.getAttribute('role') ?? ''}|${(navn ?? '').replace(/_r_[0-9a-z]+_/g, 'ID')}|${el.getAttribute('aria-selected') ?? ''}|${el.getAttribute('tabindex') ?? ''}`
  })
}

describe('scenarie 71 — hele kataloget: navngivet landemærke og navn på hver interaktiv node', () => {
  it.each(TYPER)('%s: rod-landemærke har tilgængeligt navn, og alle knapper/felter har navn', (type) => {
    const { container } = visFlade(KATALOG[type])
    const titel = (KATALOG[type] as { title: string }).title
    // Rod: sektion/aside/blockquote med aria-label = titlen (ikke tom, ikke «undefined»).
    const rod = container.querySelector(`[aria-label="${titel}"]`)
    expect(rod, `${type} mangler navngivet rod «${titel}»`).not.toBeNull()
    for (const el of Array.from(container.querySelectorAll<HTMLElement>('button,input,select'))) {
      const navn = el.getAttribute('aria-label') || el.textContent?.trim() || (el as HTMLInputElement).labels?.[0]?.textContent?.trim()
      expect(navn, `${type}: ${el.outerHTML.slice(0, 80)} mangler navn`).toBeTruthy()
    }
    // Ingen positiv tabindex (ville bryde den naturlige fokusrækkefølge).
    for (const el of Array.from(container.querySelectorAll('[tabindex]'))) {
      expect(Number(el.getAttribute('tabindex'))).toBeLessThanOrEqual(0)
    }
  })

  it('tabs: ARIA tabs-mønstret — rolle, aria-controls/labelledby, roving tabindex, piletaster/Home/End', async () => {
    const user = userEvent.setup()
    visFlade(KATALOG.tabs)
    const liste = screen.getByRole('tablist', { name: 'Faner' })
    const faner = within(liste).getAllByRole('tab')
    expect(faner.map((f) => f.textContent)).toEqual(['Et', 'To', 'Tre'])
    expect(faner.map((f) => f.getAttribute('tabindex'))).toEqual(['0', '-1', '-1'])
    const panel = screen.getByRole('tabpanel')
    expect(faner[0]!.getAttribute('aria-controls')).toBe(panel.id)
    expect(panel.getAttribute('aria-labelledby')).toBe(faner[0]!.id)
    expect(screen.getByRole('tabpanel', { name: 'Et' })).toBeInTheDocument()
    // Tab lander på den valgte fane og forlader derefter listen (ingen skjulte tab-stop).
    await user.tab(); expect(faner[0]).toHaveFocus()
    await user.keyboard('{ArrowRight}')
    expect(faner[1]).toHaveFocus(); expect(faner[1]).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tabpanel', { name: 'To' })).toHaveTextContent('S2')
    await user.keyboard('{End}'); expect(faner[2]).toHaveFocus()
    await user.keyboard('{ArrowRight}'); expect(faner[0]).toHaveFocus() // wrap
    await user.keyboard('{ArrowLeft}'); expect(faner[2]).toHaveFocus() // wrap baglæns
    await user.keyboard('{Home}'); expect(faner[0]).toHaveFocus()
    await user.tab() // ud af listen: næste Tab-stop er panelets indhold eller uden for fladen, ikke en anden fane
    expect(faner.includes(document.activeElement as HTMLElement)).toBe(false)
  })

  it('chart: role=img bærer data i navnet (serie, kategorier, værdier), ikke kun serienavnet', () => {
    const { container } = visFlade(KATALOG.chart)
    const svg = container.querySelector('svg[role="img"]')!
    const navn = svg.getAttribute('aria-label')!
    expect(navn).toContain('Søjler')
    expect(navn).toContain('Salg')
    expect(navn).toContain('man 3')
    expect(navn).toContain('tir 5')
  })

  it('tree: niveau og type (mappe/fil) er tilgængelige uden for farve og indrykning', () => {
    const { container } = visFlade(KATALOG.tree)
    const items = Array.from(container.querySelectorAll('li'))
    expect(items.map((li) => li.getAttribute('aria-level'))).toEqual(['1', '2'])
    expect(items[0]!.textContent).toMatch(/src.*\(mappe\)/)
    expect(items[1]!.textContent).toMatch(/a\.ts.*\(fil\)/)
  })

  it('progress: progressbar har navn og værdiinterval', () => {
    visFlade(KATALOG.progress)
    const bar = screen.getByRole('progressbar', { name: 'Bygning' })
    expect(bar).toHaveAttribute('aria-valuenow', '3')
    expect(bar).toHaveAttribute('aria-valuemax', '10')
  })

  it('leverance-status: status er tekst, ikke kun farve/ikon (ikon er aria-hidden)', () => {
    const { container } = visFlade(KATALOG['leverance-status'])
    expect(container.querySelector('.native-leverance-status')!.textContent).toMatch(/\S/)
    for (const svg of Array.from(container.querySelectorAll('.native-leverance-status svg'))) {
      expect(svg.getAttribute('aria-hidden')).toBe('true')
    }
  })
})

describe('scenarie 72 — berøring (pointerType=touch) på alle trykflader', () => {
  const touch = () => userEvent.setup({ pointerEventsCheck: 0 })

  it('table: tryk på kolonnehoved sorterer lokalt', async () => {
    const u = touch()
    visFlade(KATALOG.table)
    await u.pointer([{ keys: '[TouchA>]', target: screen.getByRole('button', { name: 'Tal' }) }, { keys: '[/TouchA]' }])
    const celler = within(screen.getByRole('region', { name: 'Tabel' })).getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[1]!.textContent)
    expect(celler).toEqual(['9', '10'])
  })

  it('tabs: tryk skifter fane og panel', async () => {
    const u = touch()
    visFlade(KATALOG.tabs)
    await u.pointer([{ keys: '[TouchA>]', target: screen.getByRole('tab', { name: 'To' }) }, { keys: '[/TouchA]' }])
    expect(screen.getByRole('tab', { name: 'To' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tabpanel')).toHaveTextContent('S2')
  })

  it('choices: tryk sender præcis ét valg (ikke dobbelt via touch+klik)', async () => {
    const u = touch(); const send = vi.fn()
    visFlade(KATALOG.choices, 'chat', send)
    await u.pointer([{ keys: '[TouchA>]', target: screen.getByRole('button', { name: 'Ja' }) }, { keys: '[/TouchA]' }])
    expect(send).toHaveBeenCalledTimes(1)
    expect(send).toHaveBeenCalledWith('[fra valgkort] ja tak')
  })

  it('form: tryk på toggle, slider via change, select — alt lokalt, intet modelkald', async () => {
    const u = touch(); const send = vi.fn()
    visFlade({ ...(KATALOG.form as object), fields: [...(KATALOG.form as { fields: unknown[] }).fields, { kind: 'text', text: 'n={n} v={v} k={k}' }] }, 'chat', send)
    await u.pointer([{ keys: '[TouchA>]', target: screen.getByRole('checkbox', { name: 'Kode' }) }, { keys: '[/TouchA]' }])
    expect(screen.getByRole('checkbox', { name: 'Kode' })).toBeChecked()
    fireEvent.change(screen.getByRole('slider', { name: /^Antal/ }), { target: { value: '7' } })
    await u.selectOptions(screen.getByRole('combobox', { name: 'Vej' }), 'B')
    expect(screen.getByText(/n=7 v=B k=true/)).toBeInTheDocument()
    expect(send).not.toHaveBeenCalled()
  })

  it('ingen trykflade i kataloget afhænger af hover (ingen onMouseEnter/onMouseOver-only styring)', async () => {
    const fs = await import('node:fs')
    const kilde = fs.readFileSync('src/components/rich/NativeRichBlock.tsx', 'utf8')
    expect(kilde).not.toMatch(/onMouse(Enter|Over|Leave)\b/)
    expect(kilde).not.toMatch(/onDoubleClick|onContextMenu/)
  })

  it('CSS: grov pointer giver ≥44 px trykmål til tab, sorter, citat-knap, select, toggle og slider', async () => {
    const fs = await import('node:fs')
    const css = fs.readFileSync('src/styles/app.css', 'utf8')
    const blok = css.slice(css.indexOf('@media (pointer: coarse) {\n  .native-tab'))
    const slut = blok.indexOf('\n}\n')
    const b = blok.slice(0, slut)
    for (const vaelger of ['.native-tab', '.native-table-sorter', '.native-quote cite button', '.native-form-select select', '.native-form-toggle', 'input[type="range"]']) {
      expect(b, vaelger).toContain(vaelger)
    }
    expect(b).toMatch(/min-height: 44px/)
    // Eksisterende 44 px-mål til valgkort/lokationsknap er uændrede.
    expect(css).toMatch(/\.native-choices button, \.native-location button \{ min-height: 44px/)
  })
})

describe('scenarie 74 — Desk vs PWA: SAMME besked i to viewports giver identisk DOM og tilgængelighedstræ', () => {
  function medViewport<T>(bredde: number, coarse: boolean, f: () => T): T {
    const forrigeB = window.innerWidth
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: bredde })
    vi.stubGlobal('matchMedia', (q: string) => ({
      matches: /max-width:\s*(\d+)px/.test(q) ? bredde <= Number(/max-width:\s*(\d+)px/.exec(q)![1]) : /pointer:\s*coarse|hover:\s*none/.test(q) ? coarse : false,
      media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false,
    }))
    try { return f() } finally { Object.defineProperty(window, 'innerWidth', { configurable: true, value: forrigeB }); vi.unstubAllGlobals() }
  }
  // Ét og samme beskedindhold: alle katalogtyper i ét «svar».
  const besked = TYPER.map((t) => JSON.stringify(KATALOG[t]))

  it.each(TYPER)('%s: DOM og tilgængelighedsfodaftryk er byte-ens i 1280 px/mus og 390 px/berøring', (type) => {
    const desk = medViewport(1280, false, () => { const r = visFlade(KATALOG[type]); const h = r.container.innerHTML; const f = traeFodaftryk(r.container); r.unmount(); return { h, f } })
    const pwa = medViewport(390, true, () => { const r = visFlade(KATALOG[type]); const h = r.container.innerHTML; const f = traeFodaftryk(r.container); r.unmount(); return { h, f } })
    expect(pwa.f).toEqual(desk.f)
    // innerHTML indeholder useId-værdier (`:r1:`); normalisér dem — de er rendringsrækkefølge, ikke indhold.
    const norm = (s: string) => s.replace(/:r[0-9a-z]+:|_r_[0-9a-z]+_/g, ':id:')
    expect(norm(pwa.h)).toBe(norm(desk.h))
  })

  it('hele beskeden: samme antal flader og samme rækkefølge i begge viewports', () => {
    const tael = (b: number, c: boolean) => medViewport(b, c, () => {
      const r = render(<FladeKontrolContext.Provider value><>{besked.map((code, i) => <NativeRichBlock key={i} code={code} />)}</></FladeKontrolContext.Provider>)
      const rod = Array.from(r.container.children)
        .filter((e) => e.classList.contains('flade-ankomst'))
        .map((e) => e.getAttribute('aria-label'))
      r.unmount(); return rod
    })
    const desk = tael(1280, false); const pwa = tael(390, true)
    expect(desk).toHaveLength(TYPER.length)
    expect(pwa).toEqual(desk)
  })

  it('fladens JS forgrener ikke på viewport (ingen innerWidth/matchMedia/userAgent i NativeRichBlock)', async () => {
    const fs = await import('node:fs')
    const kilde = fs.readFileSync('src/components/rich/NativeRichBlock.tsx', 'utf8')
    expect(kilde).not.toMatch(/innerWidth|matchMedia|userAgent|isMobile|isPwa/)
  })
})

describe('scenarie 75 — Chat/Code: hele kataloget i begge tilstande og måling af renderingstid', () => {
  it.each(TYPER)('%s: renderer i Chat OG Code uden fejl, samme rod og samme tekstindhold', (type) => {
    const fejl = vi.spyOn(console, 'error').mockImplementation(() => {})
    if (KUN_CHAT.has(type)) {
      const code = visFlade(KATALOG[type], 'code')
      expect(code.container.querySelector('[aria-label="'+(KATALOG[type] as { title: string }).title+'"]'), `${type}: ingen flade i Code mode`).toBeNull()
      expect(code.container.querySelector('input,select')).toBeNull()
      code.unmount()
      const chat = visFlade(KATALOG[type], 'chat')
      expect(chat.container.querySelector('input,select')).not.toBeNull()
      return
    }
    const chat = visFlade(KATALOG[type], 'chat'); const chatTekst = chat.container.textContent; const chatRod = chat.container.firstElementChild!.getAttribute('aria-label'); chat.unmount()
    const code = visFlade(KATALOG[type], 'code'); const codeTekst = code.container.textContent; const codeRod = code.container.firstElementChild!.getAttribute('aria-label'); code.unmount()
    expect(codeRod).toBe(chatRod)
    expect(codeTekst).toBe(chatTekst)
    expect(fejl.mock.calls.filter((c) => /Warning|Error: Uncaught|not wrapped/.test(String(c[0])) === false || /Uncaught/.test(String(c[0])))).toEqual([])
    fejl.mockRestore()
  })

  it('pace: hver katalogtype renderer synkront under budgettet (jsdom-måling, median af 20)', () => {
    const BUDGET_MS = 50 // jsdom er langsommere end en browser; budgettet er et loft mod regression, ikke en browser-måling
    const maal: Record<string, number> = {}
    for (const type of TYPER) {
      const tider: number[] = []
      for (let i = 0; i < 20; i++) {
        const t0 = performance.now(); const r = visFlade(KATALOG[type]); tider.push(performance.now() - t0); r.unmount()
      }
      tider.sort((a, b) => a - b); maal[type] = tider[10]!
    }
    const over = Object.entries(maal).filter(([, ms]) => ms > BUDGET_MS)
    expect(over, JSON.stringify(maal)).toEqual([])
  })

  it('Chat og Code har samme tastaturfodaftryk for kataloget (Code mode mister ingen betjening)', () => {
    for (const type of TYPER.filter((t) => !KUN_CHAT.has(t))) {
      const chat = visFlade(KATALOG[type], 'chat'); const a = traeFodaftryk(chat.container).filter((x) => !x.startsWith('button|||Ja') ); chat.unmount()
      const code = visFlade(KATALOG[type], 'code'); const b = traeFodaftryk(code.container).filter((x) => !x.startsWith('button|||Ja')); code.unmount()
      expect(b, type).toEqual(a)
    }
  })
})

describe('scenarie 25 — offline/headless: fladen deadlocker ikke', () => {
  const kontrol = { type: 'control', title: 'K', fields: [{ kind: 'slider', bind: 'antal', label: 'Antal', min: 0, max: 100, step: 1, value: 10 }] }
  const medApi = (code: string) => render(
    <FladeKontrolContext.Provider value>
      <FladeApiContext.Provider value={{ apiBaseUrl: 'http://offline.invalid', authToken: 't' }}>
        <FladePraesentationContext.Provider value={{ sessionId: 's', beskedId: 'm', instans: '0' }}>
          <NativeRichBlock code={code} />
        </FladePraesentationContext.Provider>
      </FladeApiContext.Provider>
    </FladeKontrolContext.Provider>,
  )

  it('offline (netværksfejl): fladen tegnes, slideren virker lokalt, fejlen vises ærligt', async () => {
    apiFetch.mockRejectedValue(new TypeError('Failed to fetch'))
    medApi(JSON.stringify(kontrol))
    const slider = screen.getByRole('slider')
    fireEvent.change(slider, { target: { value: '55' } })
    expect(slider).toHaveValue('55')
    expect(await screen.findByText(/Revisionshistorik er midlertidigt utilgængelig/)).toBeInTheDocument()
    expect(slider).toHaveValue('55') // fejlen nulstiller ikke brugerens træk
  })

  it('hængende netværk (promise der aldrig løses): ingen deadlock — fladen er stadig betjenelig og ukendt revision overskriver intet', async () => {
    apiFetch.mockImplementation(() => new Promise(() => {}))
    const { container } = medApi(JSON.stringify(kontrol))
    const slider = screen.getByRole('slider')
    fireEvent.change(slider, { target: { value: '30' } })
    expect(slider).toHaveValue('30')
    fireEvent.change(slider, { target: { value: '31' } })
    expect(slider).toHaveValue('31')
    expect(container.querySelector('[aria-label="K"]')).not.toBeNull()
    await waitFor(() => expect(screen.getByText(/utilgængelig/)).toBeInTheDocument()) // første træk før hentning er afsluttet markeres, blokerer ikke
  })

  it('headless (ingen matchMedia, ingen Provider, ingen api-config): hele kataloget renderer uden at kaste', () => {
    vi.stubGlobal('matchMedia', undefined)
    for (const type of TYPER) {
      expect(() => { const r = render(<NativeRichBlock code={JSON.stringify(KATALOG[type])} />); r.unmount() }, type).not.toThrow()
    }
    expect(apiFetch).not.toHaveBeenCalled() // uden config: nul netværk, altså intet at vente på
  })

  it('ugyldig/halv flade i headless: ingen rå JSON lækker og ingen hængende tilstand', () => {
    const { container } = render(<NativeRichBlock code={'{"type":"chart"'} />)
    expect(container.textContent).not.toContain('"type"')
  })
})
