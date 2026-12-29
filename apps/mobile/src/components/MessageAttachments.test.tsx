import { act, fireEvent, render } from '@testing-library/react-native'
import { MessageAttachments, formatSize } from './MessageAttachments'

jest.mock('../state/AuthContext', () => ({
  useAuth: () => ({ config: { apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token' } })
}))

describe('formatSize', () => {
  it('viser bytes under 1 kB', () => {
    expect(formatSize(512)).toBe('512 B')
  })

  it('bruger dansk komma og skjuler tom decimal', () => {
    expect(formatSize(1536)).toBe('1,5 kB')
    expect(formatSize(2048)).toBe('2 kB')
  })

  it('gaar op i MB og GB', () => {
    expect(formatSize(5 * 1024 * 1024)).toBe('5 MB')
    expect(formatSize(3 * 1024 * 1024 * 1024)).toBe('3 GB')
  })
})

it('åbner billedvedhæftninger i fullscreen preview ved tryk', async () => {
  const screen = await render(
    <MessageAttachments
      items={[{ type: 'image', attachment_id: 'img1', filename: 'køkken.png' }]}
    />
  )

  await act(async () => {
    fireEvent.press(screen.getByTestId('attachment-open-img1'))
  })

  expect(screen.getByText('køkken.png')).toBeTruthy()
  expect(screen.getByTestId('attachment-fullscreen-image')).toBeTruthy()
})

it('viser flere genererede billeder som ét stort billede med valg nedenunder', async () => {
  const screen = await render(
    <MessageAttachments side="left" items={[
      { type: 'image', attachment_id: 'a', filename: 'a.png', kilde: 'generated', tool_use_id: 'call-1' },
      { type: 'image', attachment_id: 'b', filename: 'b.png', kilde: 'generated', tool_use_id: 'call-1' },
    ] as never} />
  )
  expect(screen.getByTestId('attachment-image-a')).toBeTruthy()
  expect(screen.queryByTestId('attachment-image-b')).toBeNull()
  await act(async () => fireEvent.press(screen.getByTestId('attachment-choice-b')))
  expect(screen.getByTestId('attachment-image-b')).toBeTruthy()
  expect(screen.queryByTestId('attachment-image-a')).toBeNull()
})

it('samler ikke billeder fra to forskellige genereringer', async () => {
  const screen = await render(<MessageAttachments side="left" items={[
    { type: 'image', attachment_id: 'a', filename: 'a.png', kilde: 'generated', tool_use_id: 'call-1' },
    { type: 'image', attachment_id: 'b', filename: 'b.png', kilde: 'generated', tool_use_id: 'call-2' },
  ]} />)
  expect(screen.queryByTestId('generated-image-gallery')).toBeNull()
  expect(screen.getByTestId('attachment-image-a')).toBeTruthy()
  expect(screen.getByTestId('attachment-image-b')).toBeTruthy()
})

it('viser også ét genereret billede i stor størrelse', async () => {
  const screen = await render(<MessageAttachments side="left" items={[
    { type: 'image', attachment_id: 'solo', filename: 'solo.png', kilde: 'generated', tool_use_id: 'call-1' },
  ]} />)
  const style = flad(screen.getByTestId('attachment-image-solo').props.style)
  expect(Number(style.width)).toBeGreaterThan(240)
})

/** children kan være en streng, et array eller nested — fladgør før vi ser efter. */
const tekstAf = (node: { props: { children?: unknown } }): string => {
  const ud: string[] = []
  const gaa = (v: unknown) => {
    if (typeof v === 'string' || typeof v === 'number') ud.push(String(v))
    else if (Array.isArray(v)) v.forEach(gaa)
    else if (v && typeof v === 'object' && 'props' in (v as Record<string, unknown>)) {
      gaa(((v as { props: { children?: unknown } }).props || {}).children)
    }
  }
  gaa(node.props.children)
  return ud.join('')
}

it('siger HVAD filen er — en PDF og en zip så ens ud før', async () => {
  const screen = await render(
    <MessageAttachments items={[{ type: 'file', attachment_id: 'f1', filename: 'rapport.pdf', size_bytes: 1000 } as never]} />
  )
  expect(tekstAf(screen.getByTestId('attachment-kind-f1'))).toContain('PDF')
})

it('siger til når filen åbnes uden for appen', async () => {
  const screen = await render(
    <MessageAttachments items={[{ type: 'file', attachment_id: 'f2', filename: 'a.zip', size_bytes: 10 } as never]} />
  )
  expect(tekstAf(screen.getByTestId('attachment-kind-f2'))).toContain('åbnes i telefonen')
})

it('en lille kodefil vises ikke som «åbnes i telefonen»', async () => {
  const screen = await render(
    <MessageAttachments items={[{ type: 'file', attachment_id: 'f3', filename: 'x.py', size_bytes: 200 } as never]} />
  )
  const t = tekstAf(screen.getByTestId('attachment-kind-f3'))
  expect(t).toContain('Python')
  expect(t).not.toContain('åbnes i telefonen')
})


// ── udgivne filer (12/9-2026) ────────────────────────────────────────────
//
// publish_file lagde filen i files/ og gav en URL, men turen bar den aldrig:
// nul assistent-beskeder havde en image/file-blok. Nu baerer den dem, og
// kortet skal kunne AABNES — foer viste det navn og type og kunne ikke trykkes.
// /files kraever token, saa appen henter filen selv og viser telefonens kopi.

jest.mock('../lib/aabnFil', () => ({
  ...jest.requireActual('../lib/aabnFil'),
  aabnUdgivetFil: jest.fn(async () => undefined),
}))

it('en udgivet fil uden attachment_id faar stadig et kort', async () => {
  const screen = await render(
    <MessageAttachments
      items={[{ type: 'file', filename: 'rapport.html',
                url: 'https://api.srvlab.dk/files/rapport.html',
                mime_type: 'text/html' } as never]}
    />
  )
  expect(screen.getByText('rapport.html')).toBeTruthy()
})

it('fil-kortet kan trykkes og aabner den UDGIVNE adresse', async () => {
  const { aabnUdgivetFil } = require('../lib/aabnFil')
  const screen = await render(
    <MessageAttachments
      items={[{ type: 'file', filename: 'rapport.html',
                url: 'https://api.srvlab.dk/files/rapport.html',
                mime_type: 'text/html' } as never]}
    />
  )
  await act(async () => {
    fireEvent.press(screen.getByTestId('attachment-file-rapport.html'))
  })
  expect(aabnUdgivetFil).toHaveBeenCalled()
  const [, url, navn, mime] = (aabnUdgivetFil as jest.Mock).mock.calls[0]
  expect(url).toBe('https://api.srvlab.dk/files/rapport.html')
  expect(navn).toBe('rapport.html')
  expect(mime).toBe('text/html')
})

it('MessageList laegger assistentens filer fra sig FOER grenene', () => {
  // Koblingen. Baade ordre-grenen og taenke-grenen `continue`r, saa en
  // haandtering placeret efter dem ville aldrig naas paa en almindelig tur —
  // og uden denne proeve var mutationen usynlig: at fjerne linjen lod alle
  // 156 komponent-tests bestaa.
  const kilde = require('fs').readFileSync(
    require('path').join(__dirname, 'MessageList.tsx'), 'utf8') as string
  const iAssistent = kilde.split("if (m.role === 'assistant') {")[1] ?? ''
  const foerOrdre = iAssistent.split('if (hasOrdering(blocks))')[0] ?? ''
  expect(foerOrdre).toContain('attachmentBlocks(blocks)')
})

// ── hvilken side af traaden? (13/9-2026) ─────────────────────────────────
//
// Komponenten var stilet til HOEJRE side alene, og blev brugt til BAADE
// brugerens uploads og assistentens udgivne billeder. Et billede Jarvis havde
// lavet landede derfor i brugerens boble og saa ud som om brugeren havde sendt
// det. Siden er nu en prop — og koblingen skal kunne ses.

it('assistentens filer får deres EGEN række på deres plads', () => {
  const kilde = require('fs').readFileSync(
    require('path').join(__dirname, 'MessageList.tsx'), 'utf8') as string

  // Proeven kraever den KONKRETE kodelinje, ikke bare ordene. Foerste udgave
  // spurgte om `side: 'left'` — og bestod mutationen, fordi kommentaren
  // ovenfor selv skriver `side: 'left'`. En test der matcher beskrivelsen af
  // rettelsen i stedet for rettelsen.
  //
  // 27/9-2026: filerne flyttede fra deres EGEN række ind på beskedens sidste
  // afsnit, fordi en selvstændig række lander efter boblens handlingsrække.
  //
  // 9/12-2026 (986a2de45): den regel er ophævet. Serveren monterer fladen på
  // dens markørplads, så mobilen må ikke flytte den bagefter — fil- og
  // billedblokke får deres egen række dér hvor de står, og det sidste afsnit
  // bærer dem ikke længere. Proeven kraever derfor BEGGE halvdele: at
  // `vedhaeftninger` er tom i ordre-grenen, og at der bygges en række pr.
  // blok. Kun den ene halvdel kan bestås ved at gøre ingenting.
  const iAssistent = kilde.split("if (m.role === 'assistant') {")[1] ?? ''
  const assistentGren = iAssistent.split("if (m.role === 'user') {")[0] ?? ''
  expect(assistentGren).toContain('vedhaeftninger: undefined')
  expect(assistentGren).toContain('${m.id}-f${bi}')

  const iBruger = kilde.split("if (m.role === 'user') {")[1] ?? ''
  expect(iBruger.split("if (m.role === 'tool')")[0] ?? '')
    .toContain("items: ublocks, side: 'right'")
})

it('boblen tegner dem til VENSTRE, før handlingsrækken', () => {
  const kilde = require('fs').readFileSync(
    require('path').join(__dirname, 'MessageBubble.tsx'), 'utf8') as string
  expect(kilde).toContain('<MessageAttachments items={vedh} side="left" kantlos />')
})

it('siden foelger med hele vejen ud i komponenten', () => {
  const kilde = require('fs').readFileSync(
    require('path').join(__dirname, 'MessageList.tsx'), 'utf8') as string
  expect(kilde).toContain('<MessageAttachments items={item.items} side={item.side} />')
})

const flad = (s: unknown): Record<string, unknown> =>
  Array.isArray(s)
    ? Object.assign({}, ...s.map(flad))
    : ((s as Record<string, unknown>) ?? {})

it('en assistent-vedhaeftning staar til venstre', async () => {
  const screen = await render(
    <MessageAttachments
      side="left"
      items={[{ type: 'image', attachment_id: 'imgL', filename: 'a.png' }]}
    />
  )
  expect(flad(screen.getByTestId('attachment-wrap').props.style).alignSelf).toBe('flex-start')
})

it('en bruger-vedhaeftning staar til hoejre — ogsaa uden at sige det', async () => {
  const screen = await render(
    <MessageAttachments items={[{ type: 'image', attachment_id: 'imgR', filename: 'b.png' }]} />
  )
  expect(flad(screen.getByTestId('attachment-wrap').props.style).alignSelf).toBe('flex-end')
})

// ── DEN RIGTIGE WIDGET-BLOK FRA PRODUKTIONEN (Bjørn 6/10-2026) ─────────────
//
// «Og så virker widget ikk i mobilen» — og på spørgsmålet om hvad der står på
// skærmen: «Ingenting». Hverken flade, fil-kort eller fejltekst.
//
// Det udelukker de nemme forklaringer, og de er alle MÅLT:
//   * telefonen kører 0.2.181 (282) — `klient_versioner` har noteret det
//   * APK 282 har både det native modul (RNCWebView, 78 traef i dex) og
//     JS-koden (WidgetFlade, WidgetVedhaeftning, erWidget i Hermes-bundlen)
//   * serverens blok naar snapshottet uaendret, og `erWidget` siger true
//
// Blokken nedenfor er kopieret ORD FOR ORD fra besked 171735 i produktionen —
// ikke opfundet. Et opdigtet forlaeg ville kunne bestaa mens virkeligheden
// fejler; det er praecis den fejl der sendte mig forkert én gang i dag.
const PRODUKTIONS_WIDGET = {
  type: 'file',
  filename: 'widget-20261006T191914463821.html',
  mime_type: 'text/html',
  tool_use_id: 'call_00_BaYu3PLH3UQuaCNAPI5v1844',
  attachment_id: '6bafa385081647f3ae6a0e2cfbac5541',
  kilde: 'generated',
  size_bytes: 3201,
} as const

describe('widget-blokken fra produktionen', () => {
  it('TEGNES overhovedet — skelner «ikke tegnet» fra «tegnet usynligt»', async () => {
    const screen = await render(
      <MessageAttachments items={[PRODUKTIONS_WIDGET as never]} side="left" kantlos />
    )
    // Én af de tre tilstande WidgetVedhaeftning kan staa i. Findes ingen af
    // dem, naaede blokken aldrig frem — og saa ligger fejlen OPSTROEMS.
    const tekst = screen.toJSON()
    expect(tekst).not.toBeNull()
    const serialiseret = JSON.stringify(tekst)
    expect(serialiseret).toMatch(/Widget hentes|Widget kunne ikke vises|utilgængelig|RNCWebView|WebView/i)
  })

  it('bliver IKKE et fil-kort', async () => {
    const screen = await render(
      <MessageAttachments items={[PRODUKTIONS_WIDGET as never]} side="left" kantlos />
    )
    expect(screen.queryByText(/widget-20261006T191914463821\.html/)).toBeNull()
  })
})

it('viser et billede fra den aktive stream i fuld skærm før referencen er gemt', async () => {
  const uri = 'data:image/png;base64,AAAA'
  const ui = await render(<MessageAttachments items={[{type:'image', filename:'ny.png', src:uri}]} />)
  await fireEvent.press(ui.getByTestId('attachment-open-ny.png'))
  expect(ui.getByTestId('attachment-fullscreen-image').props.source.uri).toBe(uri)
})
