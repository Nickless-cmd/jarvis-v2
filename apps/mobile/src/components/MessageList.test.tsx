import { ConversationContext } from '../companion/Conversation'
import { act, fireEvent, render, within } from '@testing-library/react-native'
import { StyleSheet } from 'react-native'
import { laasAktivRundeNederst, MessageList } from './MessageList'
import type { ChatMessage } from '../lib/types'
import type { ContentBlock } from '../lib/sseProtocol'

// `MessageAttachments` henter sin konfiguration gennem `useAuth`, som kaster
// uden for en AuthProvider. Samme mock som `MessageAttachments.test.tsx`.
jest.mock('../state/AuthContext', () => {
  const config = { apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token' }
  return {
    ...jest.requireActual('../state/AuthContext'),
    useAuth: () => ({ config }),
    useAuthOptional: () => ({ config }),
  }
})

const msg = (over: Partial<ChatMessage>): ChatMessage => ({
  id: 'm1',
  role: 'user',
  content: 'hej',
  created_at: '2026-09-12T12:00:00Z',
  ...over
})

it('viser ikke pause_and_ask igen under svaret i samtalen', async () => {
  const result = JSON.stringify({ kind: 'pause_and_ask', question: 'Hvilke flader?', options: ['Desk', 'Mobil'] })
  const assistant = msg({ id: 'a1', role: 'assistant', content: 'Jeg har et spørgsmål.', content_json: [
    { type: 'text', text: 'Jeg har et spørgsmål.' },
    { type: 'tool_use', id: 'ask-1', name: 'pause_and_ask', result },
    { type: 'tool_result', tool_use_id: 'ask-1', content: result },
  ] })
  const view = await render(<MessageList messages={[assistant]} blocks={[]} />)
  expect(view.queryByText('Hvilke flader?')).toBeNull()
  expect(view.getByText('Jeg har et spørgsmål.')).toBeTruthy()
})

it('lader en stor live-tekst komme frem i flere trin og viser alt ved afslutning', async () => {
  jest.useFakeTimers()
  try {
    const text = 'Et langt svar med mange ord. '.repeat(12)
    const view = await render(<MessageList messages={[]} blocks={[{ type: 'text', text }]} working />)
    expect(view.queryByText(text)).toBeNull()
    await act(async () => { jest.advanceTimersByTime(99) })
    expect(view.queryByText(text)).toBeNull()
    await view.rerender(<MessageList messages={[]} blocks={[{ type: 'text', text }]} working={false} />)
    expect(view.queryByText(text)).toBeNull()
    // 18/11-2026: 2000 ms var den gamle kadence (848 tegn/s, et loft). Pacen
    // er nu desks model, der fordeler efterslæbet i stedet for at klippe det:
    // 348 tegn lander på ~4 s. Kontrakten er at ALT er vist ved afslutning.
    await act(async () => { jest.advanceTimersByTime(6000) })
    expect(view.getByText(text)).toBeTruthy()
  } finally { jest.useRealTimers() }
})

/**
 * Et billede Jarvis laver MIDT i streamen. Det bærer sin egen `src` (en
 * data-URL), så det kan tegnes med det samme.
 *
 * Uden en gren for det faldt billedet ud af den LEVENDE visning og dukkede
 * først op ved genindlæsning — altså netop mens man venter på det. Bjørn
 * pegede på ChatGPT-appen som facit (27/9-2026): dér kommer billedet ind i
 * samtalen mens det laves.
 */
it('viser et live-billede mens svaret streames', async () => {
  const blocks: ContentBlock[] = [
    { type: 'tool_use', id: 'img-1', name: 'openrouter_image', input: { prompt: 'et æble' }, status: 'done' },
    { type: 'text', text: 'Her er billedet.' },
    { type: 'image', src: 'data:image/png;base64,AAAA', alt: 'et æble' },
  ]
  const s = await render(<MessageList messages={[]} blocks={blocks} working />)
  expect(s.queryByTestId('turn-header')).toBeNull()
  expect(s.getByTestId('attachment-wrap')).toBeTruthy()
  expect(s.getByText('Her er billedet.')).toBeTruthy()
})

it('viser billedgenerering som venteflade uden opdigtet procent', async () => {
  const blocks: ContentBlock[] = [
    { type: 'tool_use', id: 'img-1', name: 'openrouter_image', input: { prompt: 'en kat' }, status: 'running' },
  ]
  const s = await render(<MessageList messages={[]} blocks={blocks} working />)
  expect(s.getByTestId('image-generation-progress')).toBeTruthy()
  expect(s.queryByText(/%/)).toBeNull()
})

it('fjerner ventefladen når Jarvis fortsætter med tekst', async () => {
  const s = await render(<MessageList messages={[]} blocks={[
    { type: 'tool_use', id: 'img-1', name: 'openrouter_image', input: {}, status: 'running' },
    { type: 'text', text: 'Her er billedet.' },
  ]} working />)
  expect(s.queryByTestId('image-generation-progress')).toBeNull()
})

/**
 * Den merged linje: KOMMANDOEN skal FØRES hele vejen — fra `ChatScreen`s
 * `workingStep` gennem rækken og ned i runde-linjen. Uden den kobling ville
 * sætningen blive regnet, sendt og glemt: husets hyppigste fejl, en prop der
 * aldrig når skærmen.
 *
 * Bjørn 11/10-2026: arbejdslinjen er smeltet ind i runde-linjen, så der ikke
 * staar to linjer om samme arbejde.
 *
 * Bjørn 11/10-2026, senere samme dag: «Kan du fjerne token count fra
 * linjen?» — tallet er ude, og prop-kæden med det. Denne test bærer den
 * beslutning: MUT: sæt en token-celle tilbage i `InlineToolGroup` →
 * `runde-tokens` dukker op igen → fanger.
 */
it('fører kommandoen ned i den merged runde-linje — og token-tallet er ude', async () => {
  const arbejde: ContentBlock[] = [
    { type: 'tool_use', id: 't1', name: 'bash', input: { command: 'npm test' }, status: 'running' },
  ]
  const s = await render(
    <MessageList messages={[]} blocks={arbejde} working arbejdslinje="Kører npm test" />
  )
  // Den positive kontrol: linjen tegnes, og sætningen staar der.
  expect(s.getByText('Kører npm test')).toBeTruthy()
  // Tallet maa hverken have en celle eller en tekst.
  expect(s.queryByTestId('runde-tokens')).toBeNull()
  expect(s.queryByLabelText('45.2k')).toBeNull()
})

it('kommandoen staar ikke tilbage naar streamen er slut', async () => {
  // Arbejdslinjen forsvandt med streamen (Bjørn 29/9-2026). Nu hvor den er
  // smeltet ind i runde-linjen, skal KOMMANDOEN ikke blive hængende der — kun
  // rundens egen sætning, i datid.
  const arbejde: ContentBlock[] = [
    { type: 'tool_use', id: 't1', name: 'bash', input: { command: 'npm test' }, status: 'done', result: 'ok' },
  ]
  const s = await render(
    <MessageList messages={[]} blocks={arbejde} working={false} arbejdslinje="Kører npm test" />
  )
  expect(s.queryByText('Kører npm test')).toBeNull()
  expect(s.queryByTestId('runde-tid')).toBeNull()
})

it('turens ur staar KUN paa den runde der koerer — ogsaa naar starttidspunktet er sat', async () => {
  // Bjørn 11/10-2026: «tid skal kun vises i den aktuelle linje, ikk i de
  // færdige». Vagtens første udgave bed kun paa at `turStart` var UDELADT —
  // men ChatScreen sender den, saa efter `message_stop` stod det frosne ur
  // tilbage paa den færdige linje. Testen her sender derfor et
  // starttidspunkt MED, mens turen er slut: det er forskellen mellem at maale
  // noget og at maale ingenting.
  //
  // DEN ANDEN HALVDEL ER DEN DER BAERER TESTEN. Maalt 11/10: ved
  // `working={false}` tegnes linjen SLET IKKE — den færdige runde kommer fra
  // `persisted`, ikke fra live-blokkene. Den negative assertion alene bestod
  // derfor af den «rigtige» grund uden at bevise noget. Den positive kontrol
  // (kørende tur ⇒ uret FINDES) er hvad der gør den til en vagt.
  //
  // Serverens EFTERSLAEB er ikke daekket her — det er en anden vej til
  // `working` (se `ChatScreen`), og den vagt ligger i
  // `rundeLinje.kobling.test.ts`.
  const start = Date.now()
  const faerdig: ContentBlock[] = [
    { type: 'tool_use', id: 't1', name: 'bash', input: { command: 'npm test' }, status: 'done', result: 'ok' },
  ]
  const slut = await render(
    <MessageList messages={[]} blocks={faerdig} working={false} turStart={start - 5000} />
  )
  expect(slut.queryByTestId('tool-group')).toBeNull()
  expect(slut.queryByTestId('runde-tid')).toBeNull()

  const kører: ContentBlock[] = [
    { type: 'tool_use', id: 't2', name: 'bash', input: { command: 'npm test' }, status: 'running' },
  ]
  const live = await render(
    <MessageList messages={[]} blocks={kører} working turStart={start - 3000} />
  )
  expect(live.getByTestId('tool-group')).toBeTruthy()
  expect(live.getByTestId('runde-tid')).toBeTruthy()
})

it('viser turn header fra turen starter, før første blok kommer', async () => {
  const s = await render(<MessageList messages={[]} blocks={[]} working />)
  expect(s.getByTestId('turn-header')).toBeTruthy()
  expect(s.getByText('Arbejder')).toBeTruthy()
})

it.each(['chat', 'code'] as const)('%s fjerner ventehovedet ved et direkte slutsvar før streamen stopper', async (presentation) => {
  jest.useFakeTimers()
  try {
    const svar = 'Her er dit svar.'
    const view = await render(<MessageList presentation={presentation} messages={[]} blocks={[]} working />)
    expect(view.getByTestId('turn-header')).toBeTruthy()
    expect(view.getByText(presentation === 'chat' ? 'Tænker' : 'Arbejder')).toBeTruthy()

    await view.rerender(<MessageList presentation={presentation} messages={[]} working finalAnswerStarted
      blocks={[{ type: 'text', phase: 'final_answer', text: svar }]} />)
    await act(async () => { jest.advanceTimersByTime(1500) })
    expect(view.getByText(svar)).toBeTruthy()
    expect(view.queryByTestId('turn-header')).toBeNull()

    await view.rerender(<MessageList presentation={presentation} working={false} blocks={[]}
      messages={[msg({ role: 'assistant', content: svar })]} />)
    expect(view.getByText(svar)).toBeTruthy()
    expect(view.queryByTestId('turn-header')).toBeNull()
  } finally { jest.useRealTimers() }
})

it('chat mode viser Desk-flowets ene levende rundelinje og gemmer Code-detaljerne bag pilen', async () => {
  const blocks: ContentBlock[] = [
    { type: 'thinking', thinking: 'Finder filen.', startet: 1000, sidst: 3000 },
    { type: 'tool_use', id: 't1', name: 'read_file', input: { path: 'app.py' }, status: 'running' },
  ]
  const s = await render(
    <MessageList
      presentation="chat"
      messages={[]}
      blocks={blocks}
      working
      arbejdslinje="Læser app.py"
      turStart={Date.now() - 3000}
    />
  )
  // Som i desk: den aktive rundelinje (logo, titel, turens ur, pil) ER hovedet — intet separat «Arbejder ⌄»-hoved bag den.
  // MUTATION: fjern chat-grenen i filteret (medHoveder) → hovedet står dobbelt → fejler.
  expect(s.queryByTestId('turn-header')).toBeNull()
  expect(s.getByTestId('chat-flow-activity')).toBeTruthy()
  expect(s.getByTestId('chat-flow-puls')).toBeTruthy()
  expect(s.getByText('Læser app.py')).toBeTruthy()
  expect(s.getByLabelText('3s')).toBeTruthy()
  expect(s.queryByTestId('tool-group')).toBeNull()
  await act(async () => { fireEvent.press(s.getByTestId('chat-flow-round-fold')) })
  expect(s.queryByTestId('chat-flow-activity')).toBeNull()
  expect(s.getByTestId('tool-group')).toBeTruthy()
})

it('code mode viser output-tokens i det fælles turhoved', async () => {
  const s = await render(
    <MessageList presentation="code" messages={[]} blocks={[]} working outputTokens={321} />
  )
  expect(s.getByText('Arbejder')).toBeTruthy()
  expect(s.getByTestId('rullende-tokens').props.accessibilityLabel).toBe('321')
  expect(s.getByText('tokens')).toBeTruthy()
})

it('holder live arbejde åbent gennem synteser (uden separat hoved) og folder først efter afslutning', async () => {
  const arbejde: ContentBlock[] = [
    { type: 'thinking', thinking: 'Finder årsagen.' },
    { type: 'tool_use', id: 't1', name: 'read_file', input: { path: 'app.py' }, status: 'done' },
  ]
  const s = await render(<MessageList messages={[]} blocks={arbejde} working />)
  expect(s.queryByTestId('turn-header')).toBeNull()   // code mode: den aktive rundelinje ER hovedet under arbejdet

  await act(async () => { s.rerender(<MessageList messages={[]} blocks={[...arbejde, { type: 'text', text: 'Her er svaret' }]} working />) })
  expect(s.queryByTestId('turn-header')).toBeNull()   // code mode: den aktive rundelinje ER hovedet under arbejdet
  expect(s.getByText('Her er svaret')).toBeTruthy()

  await act(async () => { s.rerender(<MessageList messages={[]} blocks={[...arbejde,
    { type: 'text', text: 'Jeg tjekker mere.' },
    { type: 'tool_use', id: 't2', name: 'grep', input: { pattern: 'fejl' }, status: 'running' },
  ]} working />) })
  expect(s.queryByTestId('turn-header')).toBeNull()   // code mode: den aktive rundelinje ER hovedet under arbejdet
  expect(s.getByText('Jeg tjekker mere.')).toBeTruthy()

  await act(async () => { s.rerender(<MessageList messages={[msg({
    id: 'a1', role: 'assistant', content: 'Færdig.',
    content_json: [
      { type: 'tool_use', id: 't1', name: 'read_file', input: { path: 'app.py' } },
      { type: 'text', text: 'Færdig.' },
    ],
  })]} blocks={[]} working={false} />) })
  expect(s.getByTestId('turn-header').props.accessibilityState.expanded).toBe(false)
  expect(s.getByText('Færdig.')).toBeTruthy()
})

it('låser den aktive code-runde efter syntesen i den kronologiske liste', () => {
  const rows = [{ kind: 'header' }, { kind: 'tool-group' }, { kind: 'msg' }]
  laasAktivRundeNederst(rows, 1)
  // Listen vendes bagefter: sidste kronologiske række bliver visuelt nederst.
  expect(rows.map((row) => row.kind)).toEqual(['header', 'msg', 'tool-group'])
})

it('en ny tur starter åben, selv hvis forrige live tur blev lukket', async () => {
  const blocks: ContentBlock[] = [{ type: 'thinking', thinking: 'Undersøger.' }]
  const s = await render(<MessageList messages={[]} blocks={blocks} working />)
  expect(s.getByTestId('thinking-summary')).toBeTruthy()
  await act(async () => { fireEvent.press(s.getByTestId('turn-header')) })
  expect(s.queryByTestId('thinking-summary')).toBeNull()
  await act(async () => { s.rerender(<MessageList messages={[]} blocks={[]} working={false} />) })
  await act(async () => { s.rerender(<MessageList messages={[]} blocks={blocks} working />) })
  expect(s.getByTestId('thinking-summary')).toBeTruthy()
})

it('samler gemt arbejde bag én turn header og lader slutsvaret stå synligt', async () => {
  const s = await render(<MessageList messages={[msg({
    id: 'a1', role: 'assistant', content: 'Det er løst.',
    content_json: [
      { type: 'text', text: 'Jeg undersøger filen.' },
      { type: 'tool_use', id: 't1', name: 'read_file', input: { path: 'app.py' } },
      { type: 'text', text: 'Det er løst.' },
    ],
  })]} blocks={[]} />)
  expect(s.getByTestId('turn-header')).toBeTruthy()
  expect(s.getByText('Det er løst.')).toBeTruthy()
  expect(s.queryByText('Jeg undersøger filen.')).toBeNull()
  expect(s.queryByTestId('tool-group')).toBeNull()
  await fireEvent.press(s.getByTestId('turn-header'))
  expect(s.getByText('Jeg undersøger filen.')).toBeTruthy()
  expect(s.getByTestId('tool-group')).toBeTruthy()
})

it('live arbejde står åbent og svaret skjules aldrig — uden et separat hoved bag rundelinjen', async () => {
  const blocks: ContentBlock[] = [
    { type: 'thinking', thinking: 'Jeg lægger en plan.' },
    { type: 'text', text: 'Jeg finder filen.' },
    { type: 'tool_use', id: 't1', name: 'read_file', input: { path: 'app.py' }, status: 'done' },
    { type: 'text', text: 'Her er svaret.' },
  ]
  const s = await render(<MessageList messages={[]} blocks={blocks} working />)
  expect(s.queryByTestId('turn-header')).toBeNull()
  expect(s.getByText('Her er svaret.')).toBeTruthy()
  expect(s.getByText('Jeg finder filen.')).toBeTruthy()
  expect(s.getByTestId('thinking-summary')).toBeTruthy()
})

it('folder arbejdet sammen ved skiftet fra stream til gemt slutsvar', async () => {
  const blocks: ContentBlock[] = [{ type: 'thinking', thinking: 'Finder årsagen.' }]
  const s = await render(<MessageList messages={[]} blocks={blocks} working />)
  expect(s.getByTestId('turn-header').props.accessibilityState.expanded).toBe(true)
  expect(s.getByTestId('thinking-summary')).toBeTruthy()

  await act(async () => { s.rerender(<MessageList messages={[]} blocks={[...blocks, { type: 'text', text: 'Rettet.' }]} working />) })
  expect(s.getByTestId('turn-header').props.accessibilityState.expanded).toBe(true)
  expect(s.getByText('Rettet.')).toBeTruthy()

  const saved = msg({
    id: 'a1', role: 'assistant', content: 'Rettet.',
    content_json: [
      { type: 'thinking', text: 'Finder årsagen.', seconds: 2 },
      { type: 'text', text: 'Rettet.' },
    ],
  })
  await act(async () => { s.rerender(<MessageList messages={[saved]} blocks={[]} working={false} />) })
  expect(s.getByTestId('turn-header').props.accessibilityState.expanded).toBe(false)
  expect(s.queryByTestId('thinking-summary')).toBeNull()
  expect(s.getByText('Rettet.')).toBeTruthy()
})

it('en bruger-upload tegnes STRAKS — også før serveren har persisteret beskeden', async () => {
  // Den optimistiske besked bærer sine vedhæftninger som blokke. Uden dem stod
  // den tom, og billedet dukkede først op da serverens persisterede kopi
  // overtog den — altså ved run-slut (målt 27/9-2026, samme fejl i mobil og
  // desk).
  //
  // Persisteret form: kun en REFERENCE. Hentningen går derfor gennem
  // token-ruten (`AuthImage`), ikke direkte i `<Image>`.
  const s = await render(<MessageList messages={[msg({
    id: 'local-1',
    role: 'user',
    content: 'her ser du',
    content_json: [
      { type: 'image', attachment_id: '6a048f50', filename: 'skærm.png', mime_type: 'image/png' },
    ],
  })]} blocks={[]} />)

  expect(s.getByTestId('attachment-wrap')).toBeTruthy()
  expect(s.getByTestId('attachment-image-6a048f50')).toBeTruthy()
})

/**
 * Målt 12/9-2026: markøren faldt i default-grenen og blev tegnet som en
 * almindelig boble med HELE den serialiserede transcript som indhold (111k
 * tegn: `[Bjørn] …`, `[tool:tool] …`, «Use read_tool_result with result_id=…»).
 * Bjørn fandt den på sin telefon. Serveren trimmer nu indholdet; grenen her
 * sørger for at det også ser ud som det det er: intern bogholderi, ikke en
 * samtale-besked.
 */
it('kompakterings-markøren tegnes som én diskret linje — ikke en boble', async () => {
  const s = await render(
    <MessageList
      messages={[
        msg({ id: 'u1', role: 'user', content: 'hej' }),
        msg({
          id: 'c1',
          role: 'compact_marker',
          content: 'Samtalen blev komprimeret — 111.507 tegn arkiveret'
        })
      ]}
      blocks={[]}
    />
  )

  expect(s.getByTestId('compact-marker')).toBeTruthy()
  expect(
    s.getByText('Samtalen blev komprimeret — 111.507 tegn arkiveret')
  ).toBeTruthy()
})

it('markøren får ingen handlingsrække — den er ikke et svar', async () => {
  // Uden grenen ville rollen lande i MessageBubble, og et «svar» får
  // kopiér/oplæs. En intern markør skal ikke kunne kopieres som om den var
  // Jarvis' ord.
  const s = await render(
    <MessageList
      messages={[
        msg({
          id: 'c1',
          role: 'compact_marker',
          content: 'Samtalen blev komprimeret — 111.507 tegn arkiveret'
        })
      ]}
      blocks={[]}
    />
  )

  expect(s.queryByLabelText('Kopiér')).toBeNull()
})

/**
 * Målt 12/9-2026: buildStreamingRows smeltede thinking-blokke sammen med
 * text-blokke i én boble (`textBuf += b.thinking`). Bjørn så rå CoT flyde
 * ind i svaret mens det streames. Nu skal thinking få sin egen række —
 * samme mønster som InlineToolGroup: én foldbar linje over svaret.
 */
it('thinking-blokke i stream får egen række — ikke smeltet ind i svaret', async () => {
  const blocks: ContentBlock[] = [
    { type: 'thinking', thinking: 'jeg overvejer om 2+2 er 4' },
    { type: 'text', text: 'Svaret er 4' }
  ]

  const s = await render(
    <MessageList
      messages={[msg({ id: 'u1', role: 'user', content: 'hvad er 2+2?' })]}
      blocks={blocks}
    />
  )

  // Thinking ligger under turn headeren, ikke inde i selve svaret.
  expect(s.getByTestId('turn-header')).toBeTruthy()
  expect(s.queryByTestId('thinking-summary')).toBeNull()
  await act(async () => { fireEvent.press(s.getByTestId('turn-header')) })
  expect(s.getByTestId('thinking-summary')).toBeTruthy()
  // Og teksten skal være en separat boble
  expect(s.getByText('Svaret er 4')).toBeTruthy()

  // LINJEN OVER KOMPONISTEN FINDES IKKE LAENGERE (Bjørn 21/9-2026). Den bar
  // taenke-fragmenterne nederst i traaden, og desk har ingen saadan linje.
  expect(s.queryByTestId('thinking-label')).toBeNull()
})

/**
 * Bjørn 21/9-2026: «vi har en linje over composer der viser tænke fragmenter og
 * forsvinder igen efter streamen.. tænke fragmenter bør vises I tænke linjen i
 * chatview og linjen over composer væk».
 *
 * Fragmentet står nu PÅ tænke-linjen selv — samme sted som desk viser det
 * («Tænker · 4 s · Lad mig se hvor værnet sidder…»). Mobilen har intet løbende
 * ur, så kun fragmentet følger med ordet.
 */
it('tænke-fragmentet står på trådens linje mens den tænker', async () => {
  const s = await render(
    <MessageList
      messages={[msg({ id: 'u1', role: 'user', content: 'hvad er 2+2?' })]}
      // Tanken er den SIDSTE blok → rækken er live og bærer fragmentet.
      blocks={[{ type: 'thinking', thinking: 'jeg overvejer om 2+2 er 4' }]}
      working
    />
  )
  expect(
    within(s.getByTestId('thinking-summary')).getByText(/jeg overvejer om 2\+2 er 4/)
  ).toBeTruthy()
})

/**
 * Bjørn 12/9-2026: «det er kun den første tænkte der bliver i chatview, dem der
 * er under forsvinder efter streamen».
 *
 * Netop EFTER streamen: den levende visning bygger rækkerne af blokkene i
 * rækkefølge og har derfor altid vist dem alle. Den gemte visning hentede
 * tænkningen med `thinkingBlock` — som er `.find()` — og filtrerede resten væk
 * i `threadBlocks`. De to visninger var uenige om den samme tur.
 */
it('en gemt tur med flere tanker beholder dem alle, på deres plads', async () => {
  const s = await render(
    <MessageList
      messages={[
        msg({ id: 'u1', role: 'user', content: 'kør noget' }),
        msg({
          id: 'a1',
          role: 'assistant',
          content: 'færdig',
          content_json: [
            { type: 'thinking', text: 'først overvejer jeg planen', seconds: 3 },
            { type: 'tool_use', name: 'bash', input: { command: 'ls' }, tool_use_id: 't1' },
            { type: 'tool_result', tool_use_id: 't1', content: 'fil.txt', status: 'ok' },
            { type: 'thinking', text: 'så ser jeg på resultatet', seconds: 9 },
            { type: 'text', text: 'færdig' }
          ]
        } as Partial<ChatMessage>)
      ]}
      blocks={[]}
    />
  )
  await fireEvent.press(s.getByTestId('turn-header'))
  // BEGGE tanker hører til runden: den ene kom før kaldet, den anden efter det.
  // Desk lukker kun runden på et mellemsvar — ikke på en tanke
  // (`opdelArbejdsrunder`, raekkeModel.ts:71).
  expect(s.queryAllByText(/Tænkte/).length).toBe(0)
  await fireEvent.press(s.getByTestId('tool-group'))
  const taenkte = s.queryAllByText(/Tænkte/)
  expect(taenkte.length).toBe(2)
  // Og de baerer hver sin maalte tid — ikke den foerstes for dem begge.
  expect(s.queryAllByText(/Tænkte i 3s/).length).toBe(1)
  expect(s.queryAllByText(/Tænkte i 9s/).length).toBe(1)
})

/**
 * Prikkerne skal danne et 16×16-KVADRAT — ikke én lang stribe.
 *
 * Målt 27/9-2026 på mobilen: den flade `flexWrap`-liste wrappede ved
 * CONTAINERBREDDEN (64 prikker à 4 px) i stedet for ved 16, så kvadratet blev
 * 4 rækker à 16 px høj i en 256 px høj boks — en tynd vandret bjælke, og
 * opacity-gradienten pegede på prikker der lå helt andre steder. Desk slap,
 * fordi CSS grid med `repeat(16, 1fr)` TILLADER 16 kolonner. Rækkerne er nu
 * eksplicitte, så formen ikke afhænger af containerbredden.
 */
it('tegner prikkerne som 16 rækker — ikke én flad stribe', async () => {
  const s = await render(<MessageList messages={[]} blocks={[
    { type: 'tool_use', id: 'img-1', name: 'openrouter_image', input: {}, status: 'running' },
  ]} working />)
  expect(s.getAllByTestId('image-generation-raekke')).toHaveLength(16)
})

/**
 * Billedet i streamen bærer sin REFERENCE (27/9-2026).
 *
 * Er billedet for stort til en data-URL, sender serveren `attachment_id`
 * alene — attachment'en er allerede registreret, så adressen findes. Gav
 * streaming-rækken kun `src` videre, fik `tegnBillede` hverken src eller
 * adresse og tegnede INTET, præcis for de største billeder.
 *
 * Testet gennem den rigtige visning, ikke mod hjælperen: det er koblingen
 * fra blok til tegnet billede der kunne knække.
 */
it('et streamet billede UDEN src tegnes stadig — via sin attachment_id', async () => {
  const blocks: ContentBlock[] = [
    { type: 'image', attachment_id: 'att-9', filename: 'stor.png',
      mime_type: 'image/png', kilde: 'generated', tool_use_id: 'tu-1' } as ContentBlock,
  ]
  const s = await render(<MessageList messages={[]} blocks={blocks} working />)
  expect(s.getByTestId('attachment-open-att-9')).toBeTruthy()
})

it('et streamet billede MED data-URL tegnes direkte', async () => {
  const blocks: ContentBlock[] = [
    { type: 'image', src: 'data:image/png;base64,AAA', filename: 'k.png' } as ContentBlock,
  ]
  const s = await render(<MessageList messages={[]} blocks={blocks} working />)
  expect(s.getByTestId('attachment-open-k.png')).toBeTruthy()
})

// ── Trådens top-clearance (28/9-2026) ───────────────────────────────────
//
// Bjørn: «Der sker et eller andet ved header … men kun når streamen står
// stille.» Den øverste boble blev klippet fladt foroven.
//
// Årsagen var at clearance var et FAST tal (72 dp) målt fra skærmens top,
// mens header'en fylder `insets.top + BADGE_H + polstring` — ca. 74 dp på
// hans enhed. Tråden begyndte derfor 2 dp inde UNDER header'ens underkant.
// I hvile lander tråden på sin faste plads; mens der streames skubbes den op,
// og derfor sås fejlen kun i hvile.
//
// Vagten holder at tallet kommer UDEFRA. Sætter nogen det faste tal tilbage,
// fejler den her — og ikke først på hans telefon.
it('lægger headerens højde oveni top-clearance — den er ikke et fast tal', async () => {
  const s = await render(<MessageList messages={[msg({})]} blocks={[]} topInset={74} />)
  const liste = s.getByTestId('traad')
  const stil = liste.props.contentContainerStyle
  const flad = Array.isArray(stil) ? Object.assign({}, ...stil.filter(Boolean)) : stil
  // 12 (TOP_CLEARANCE) + 74 (header) = 86. Med det gamle faste tal ville
  // paddingBottom vaere 72 uanset hvad der blev sendt ind.
  expect(flad.paddingBottom).toBe(86)
})

it('uden topInset er der stadig luft — men kun den faste margin', async () => {
  const s = await render(<MessageList messages={[msg({})]} blocks={[]} />)
  const liste = s.getByTestId('traad')
  const stil = liste.props.contentContainerStyle
  const flad = Array.isArray(stil) ? Object.assign({}, ...stil.filter(Boolean)) : stil
  expect(flad.paddingBottom).toBe(12)
})

/** Alle testID'er og accessibility-labels i render-rækkefølge — samme hjælper
 *  som `MessageBubble.test.tsx` bruger til at måle hvad der står over hvad. */
const raekkefoelge = (node: unknown, ud: string[] = []): string[] => {
  if (Array.isArray(node)) {
    node.forEach((n) => raekkefoelge(n, ud))
    return ud
  }
  if (!node || typeof node !== 'object') return ud
  const n = node as { props?: Record<string, unknown>; children?: unknown }
  const p = n.props ?? {}
  if (typeof p.testID === 'string') ud.push(p.testID)
  if (typeof p.accessibilityLabel === 'string') ud.push(p.accessibilityLabel)
  raekkefoelge(n.children, ud)
  return ud
}

/**
 * Tænkelinjen skal ligge INDE i runde-linjens fold (Bjørn 29/9-2026:
 * «tænke-linjen ind i runde-linjen efter foldet.. det er det tætteste på
 * chatview I desk»).
 *
 * Første forsøg lagde den som en søskenderække UNDER linjen. Desk gør mere end
 * det: tænke-blokken er et ELEMENT i `rv-arbejdsdetaljer` — inde bag rundens
 * chevron (`RaekkeTranskript.tsx:324`), tegnet som sin egen foldbare række.
 * Tråden mister en linje pr. runde, og tanken er ét tryk væk.
 *
 * Derfor skal chevronen også frem når runden kun havde ÉT kald: uden den ville
 * tanken ikke kunne nås, og vi havde byttet en synlig linje for en skjult.
 */
it('tænkelinjen ligger INDE i runde-linjens fold — som i desk', async () => {
  const s = await render(
    <MessageList
      messages={[
        msg({ id: 'u1', role: 'user', content: 'kør noget' }),
        msg({
          id: 'a1',
          role: 'assistant',
          content: 'færdig',
          content_json: [
            { type: 'thinking', text: 'først overvejer jeg planen', seconds: 3 },
            { type: 'tool_use', name: 'bash', input: { command: 'ls' }, tool_use_id: 't1' },
            { type: 'tool_result', tool_use_id: 't1', content: 'fil.txt', status: 'ok' },
            { type: 'text', text: 'færdig' }
          ]
        } as Partial<ChatMessage>)
      ]}
      blocks={[]}
    />
  )
  await fireEvent.press(s.getByTestId('turn-header'))
  // Foldet: tænke-linjen er ikke sin egen række i tråden.
  expect(s.queryByTestId('thinking-summary')).toBeNull()
  // Chevronen står frem selvom runden kun havde ét kald.
  expect(s.getByTestId('tool-status-caret')).toBeTruthy()
  // Åbn runden: tanken står nu inde i dens detaljer.
  await fireEvent.press(s.getByTestId('tool-group'))
  const detaljer = within(s.getByTestId('tool-group-details'))
  expect(detaljer.getByTestId('thinking-summary')).toBeTruthy()
})

/**
 * Tur-hovedet skal stadig bære tænketiden — også nu hvor tanken bor INDE i
 * runde-linjens fold.
 *
 * `medTurHoveder` regnede sekunderne fra tænke-RÆKKER. Da tanken flyttede ind i
 * gruppen, faldt den ud af den optælling, og hovedet ville tie om sine sekunder
 * uden at nogen fejl blev rejst. Målt: mutation M5 (tællingen fjernet fra
 * gruppen) slap gennem HELE suiten — derfor denne test.
 */
it('tur-hovedet tæller tænketiden med, selvom tanken ligger i folden', async () => {
  const s = await render(
    <MessageList
      messages={[
        msg({ id: 'u1', role: 'user', content: 'kør noget' }),
        msg({
          id: 'a1',
          role: 'assistant',
          content: 'færdig',
          content_json: [
            { type: 'thinking', text: 'først overvejer jeg planen', seconds: 3 },
            { type: 'tool_use', name: 'bash', input: { command: 'ls' }, tool_use_id: 't1' },
            { type: 'tool_result', tool_use_id: 't1', content: 'fil.txt', status: 'ok' },
            { type: 'text', text: 'færdig' }
          ]
        } as Partial<ChatMessage>)
      ]}
      blocks={[]}
    />
  )
  // Hovedet står uden at folde ud — det er dér tallet skal læses.
  expect(s.getByText(/· 3s/)).toBeTruthy()
})

it('en tanke UDEN et kald efter sig bliver hvor den er', async () => {
  // Flytningen gælder kun når der faktisk ER en linje at ligge under. En tanke
  // der ender turen (eller går direkte over i svaret) har ingen værktøjs-linje.
  const s = await render(
    <MessageList
      messages={[msg({
        id: 'a2', role: 'assistant', content: 'færdig',
        content_json: [
          { type: 'thinking', text: 'jeg tænker mig om', seconds: 4 },
          { type: 'text', text: 'færdig' }
        ]
      } as Partial<ChatMessage>)]}
      blocks={[]}
    />
  )
  await fireEvent.press(s.getByTestId('turn-header'))
  const orden = raekkefoelge(s.toJSON())
  expect(orden.indexOf('thinking-summary')).toBeGreaterThan(-1)
  expect(orden.indexOf('tool-group')).toBe(-1)
})

/**
 * Bjørns faktiske blok-rækkefølge — målt 30/9-2026 i besked 153522:
 *
 *   thinking → text → tool_use → thinking → text → tool_use → thinking → text
 *
 * Den gamle `groupToolRounds` LUKKEDE runden i det øjeblik den så en tanke, så
 * tanke 2 og 3 blev skubbet ud som deres EGNE rækker — og stod derfor under den
 * foregående runde-linje. Det var netop dét Bjørn så: «Tænkte linjen står stadig
 * under tool result linjen».
 *
 * Desk lukker kun på et mellemsvar (`opdelArbejdsrunder`, raekkeModel.ts:71), så
 * tanken bliver liggende i den runde den hørte til.
 */
it('tanker efter et kald bliver i DEN runde — ikke skubbet ud som egne rækker', async () => {
  const s = await render(
    <MessageList
      messages={[
        msg({ id: 'u1', role: 'user', content: 'kør noget' }),
        msg({
          id: 'a1',
          role: 'assistant',
          content: 'færdig',
          content_json: [
            { type: 'thinking', text: 'først overvejer jeg', seconds: 3 },
            { type: 'text', text: 'nu kalder jeg' },
            { type: 'tool_use', name: 'bash', input: { command: 'ls' }, tool_use_id: 't1' },
            { type: 'tool_result', tool_use_id: 't1', content: 'a.txt', status: 'ok' },
            { type: 'thinking', text: 'så ser jeg på det', seconds: 4 },
            { type: 'text', text: 'så kalder jeg igen' },
            { type: 'tool_use', name: 'bash', input: { command: 'pwd' }, tool_use_id: 't2' },
            { type: 'tool_result', tool_use_id: 't2', content: '/tmp', status: 'ok' },
            { type: 'thinking', text: 'til sidst konkluderer jeg', seconds: 5 },
            { type: 'text', text: 'færdig' }
          ]
        } as Partial<ChatMessage>)
      ]}
      blocks={[]}
    />
  )
  await fireEvent.press(s.getByTestId('turn-header'))
  // Kun den FØRSTE tanke står selv: den kom før det første kald, og der var
  // ingen runde at lægge den i. Desk gør præcis det samme (enkeltræk).
  expect(s.queryAllByText(/Tænkte/).length).toBe(1)
  expect(s.queryAllByText(/Tænkte i 3s/).length).toBe(1)
  const grupper = s.getAllByTestId('tool-group')
  expect(grupper.length).toBe(2)
  // Ingen af de to tanker der HØRTE til en runde står løst i tråden.
  expect(s.queryAllByText(/Tænkte i 4s/).length).toBe(0)
  expect(s.queryAllByText(/Tænkte i 5s/).length).toBe(0)
  // Åbn begge runder. Listen er inverteret, så træets index 0 er den NYESTE
  // runde — derfor spørges der efter begge, ikke efter «den første».
  await fireEvent.press(s.getAllByTestId('tool-group')[0]!)
  await fireEvent.press(s.getAllByTestId('tool-group')[1]!)
  expect(s.queryAllByText(/Tænkte i 4s/).length).toBe(1)
  expect(s.queryAllByText(/Tænkte i 5s/).length).toBe(1)
})

it('tanken ligger EFTER sit eget kald i folden — ikke samlet øverst', async () => {
  // `foerKald` bærer tankens plads i runden. Uden den blev ALLE tanker tegnet
  // før alle kald, og en tanke der kom efter et kald stod foran det.
  const s = await render(
    <MessageList
      messages={[
        msg({ id: 'u1', role: 'user', content: 'kør noget' }),
        msg({
          id: 'a1',
          role: 'assistant',
          content: 'færdig',
          content_json: [
            { type: 'thinking', text: 'først overvejer jeg', seconds: 3 },
            { type: 'text', text: 'nu kalder jeg' },
            { type: 'tool_use', name: 'bash', input: { command: 'ls' }, tool_use_id: 't1' },
            { type: 'tool_result', tool_use_id: 't1', content: 'a.txt', status: 'ok' },
            { type: 'thinking', text: 'så ser jeg på det', seconds: 4 },
            { type: 'text', text: 'færdig' }
          ]
        } as Partial<ChatMessage>)
      ]}
      blocks={[]}
    />
  )
  await fireEvent.press(s.getByTestId('turn-header'))
  await fireEvent.press(s.getByTestId('tool-group'))
  const r = raekkefoelge(s.toJSON())
  const kald = r.indexOf('Kørte ls')
  // Vagt: et forkert label-navn ville give -1, og så målte testen ingenting.
  expect(kald).toBeGreaterThan(-1)
  expect(r.indexOf('thinking-summary')).toBeGreaterThan(-1)
  expect(kald).toBeLessThan(r.indexOf('thinking-summary'))
})


it('bevarer en gemt fil mellem tekstafsnit uden at duplikere den på slutafsnittet', async () => {
  const file = { type: 'file', attachment_id: 'placed-file', filename: 'rapport.pdf' }
  const assistant = msg({ id: 'placed', role: 'assistant', content: 'Før. Efter.', content_json: [
    { type: 'tool_use', id: 'publish', name: 'publish_file', input: {} },
    { type: 'text', text: 'Før.' }, file, { type: 'text', text: 'Efter.' },
  ] })
  const view = await render(<MessageList messages={[assistant]} blocks={[]} visning="verbose" />)
  const rendered: string[] = []
  const visit = (node: unknown): void => {
    if (typeof node === 'string') { rendered.push(node); return }
    if (Array.isArray(node)) { node.forEach(visit); return }
    if (!node || typeof node !== 'object') return
    const item = node as { props?: { testID?: string }; children?: unknown }
    if (item.props?.testID) rendered.push(item.props.testID)
    visit(item.children)
  }
  visit(view.toJSON())
  expect(view.getAllByTestId('attachment-file-placed-file')).toHaveLength(1)
  // FlatList renders its inverted cells newest first. The file stays between
  // the two paragraphs, instead of being appended to the final bubble.
  const before = rendered.indexOf('Før.')
  const fileAt = rendered.indexOf('attachment-file-placed-file')
  const after = rendered.indexOf('Efter.')
  expect(after).toBeGreaterThanOrEqual(0)
  expect(fileAt).toBeGreaterThan(after)
  expect(before).toBeGreaterThan(fileAt)
})


describe('korte tråde starter øverst og vokser nedad (22/12-2026)', () => {
  it('listens indholdsbeholder fylder skærmen og samler indholdet i VISUELT top (inverteret: flex-end)', async () => {
    // MUTATION: fjern flexGrow/justifyContent fra styles.content → en kort tråd forankres i bunden og skubbes op → fejler.
    const s = await render(<MessageList messages={[{ id: 'u1', role: 'user', content: 'Hej', created_at: '2026-12-22T10:00:00Z' } as never]} blocks={[]} />)
    const stil = StyleSheet.flatten(s.getByTestId('traad').props.contentContainerStyle) as Record<string, unknown>
    expect(stil.flexGrow).toBe(1)
    expect(stil.justifyContent).toBe('flex-end')
    expect(s.getByTestId('traad').props.inverted).toBe(true)
  })
})

it('viser samtalens lokale starttid én gang og udelader ugyldig tid', async () => {
  const now = new Date()
  now.setHours(10, 2, 0, 0)
  const first = msg({created_at: now.toISOString()})
  const v = await render(<MessageList messages={[first, msg({id:'m2'})]} blocks={[]} />)
  expect(v.getByText('I dag · 10.02')).toBeTruthy()
  await v.rerender(<MessageList messages={[msg({created_at:''})]} blocks={[]} />)
  expect(v.queryByTestId('conversation-time')).toBeNull()
})

it('viser korte Companion-kommandoer direkte i kortet og bevarer hvert svar', async () => {
  const commands = ['npm run lint','npm test'].map((command, i) => ({
    type: 'tool_use', name: 'bash', id: String(i), input: {command}, status: 'done', result: 'ok',
  }))
  const messages = [msg({id:'u'}), msg({id:'a',created_at:'2026-09-12T12:00:08Z',role:'assistant',content:'Færdig.', content_json:
    JSON.stringify([...commands,{type:'text',text:'Færdig.'}]) })]
  const v = await render(<ConversationContext.Provider value={{code:true,busy:false,choose:jest.fn(),chat:jest.fn()}}>
    <MessageList messages={messages} blocks={[]} working={false} presentation="code"/>
  </ConversationContext.Provider>)
  await fireEvent.press(v.getByTestId('turn-header'))
  expect(v.queryByText('Kørte 2 kommandoer')).toBeNull()
  expect(v.getByText(/^Jarvis · Code · /)).toBeTruthy()
  const card = within(v.getByTestId('turn-header-entre'))
  expect(card.getByText('✓ npm run lint')).toBeTruthy()
  await fireEvent.press(card.getByText('✓ npm test'))
  expect(card.getByTestId('svar-1')).toBeTruthy()
  await fireEvent.press(v.getByTestId('turn-header'))
  expect(v.queryByTestId('tool-group-details')).toBeNull()
  expect(v.getByText('Færdig.')).toBeTruthy()
})

it.each(['error', 'running'])('bevarer den normale arbejdslinje ved kommando med status %s', async (status) => {
  const commands = ['npm run lint','npm test'].map((command, i) => ({
    type: 'tool_use', name: 'bash', id: String(i), input: {command}, status: i ? status : 'done', result: i ? 'afbrudt' : 'ok',
  }))
  const messages = [msg({id:'u'}), msg({id:'a', created_at:'2026-09-12T12:00:08Z', role:'assistant',
    content:'Kontrollér resultatet.', content_json: JSON.stringify([...commands,{type:'text',text:'Kontrollér resultatet.'}]) })]
  const v = await render(<ConversationContext.Provider value={{code:true,busy:false,choose:jest.fn(),chat:jest.fn()}}>
    <MessageList messages={messages} blocks={[]} working={false} presentation="code"/>
  </ConversationContext.Provider>)
  await fireEvent.press(v.getByTestId('turn-header'))
  expect(v.getByText('Kørte 2 kommandoer')).toBeTruthy()
  expect(v.queryByText('✓ npm test')).toBeNull()
})

it.each(['chat', 'code'] as const)('Companion %s viser ventepulsen frem til første blok', async presentation => {
  const view = (blocks: ContentBlock[]) => (
    <ConversationContext.Provider value={{ code: presentation === 'code', busy: true, choose: jest.fn(), chat: jest.fn() }}>
      <MessageList messages={[msg({})]} blocks={blocks} working presentation={presentation} />
    </ConversationContext.Provider>
  )
  const screen = await render(view([]))
  expect(screen.getByText('Et øjeblik …')).toBeTruthy()
  expect(screen.queryByTestId('turn-header')).toBeNull()
  await screen.rerender(view([{ type: 'text', text: 'Svar' }]))
  expect(screen.queryByText('Et øjeblik …')).toBeNull()
})

it.each(['code','chat'] as const)('shows observed Bash subcalls after reload in %s', async presentation => {
  const saved = [{type:'tool_use',id:'p',name:'run_code',round_key:'r1',input:{},status:'done'},
    {type:'tool_result',tool_use_id:'p',round_key:'r1',status:'ok',ptc_children:[1,3,1].map(seq=>({
      seq,tool_use_id:'c'+seq,tool:'bash',detail:'Bash',status:seq===3?'error':'done',duration_ms:8,
    }))},{type:'text',text:'Færdig.'}]
  const messages = [msg({id:'u'}), msg({id:'a',created_at:'2026-09-12T12:00:08Z',role:'assistant',
    content:'Færdig.',content_json:JSON.stringify(saved)})]
  const v = await render(<ConversationContext.Provider value={{code:presentation==='code',busy:false,choose:jest.fn(),chat:jest.fn()}}>
    <MessageList messages={messages} blocks={[]} working={false} presentation={presentation}/>
  </ConversationContext.Provider>)
  expect(v.getByTestId('turn-ptc')).toHaveTextContent('· 2 underkald · 1 fejl')
  await fireEvent.press(v.getByTestId('turn-header'))
  if (!v.queryByTestId('subcall-c1')) await fireEvent.press(v.getByTestId('tool-group'))
  expect(v.getByText('1. Bash')).toBeTruthy()
  expect(within(v.getByTestId('subcall-c3')).getByText('fejl · 8 ms')).toBeTruthy()
})

it.each(['chat','code'] as const)('shows a live count outside the paced title in %s', async presentation => {
  const view = await render(<MessageList messages={[]} working presentation={presentation} arbejdslinje="Læser projektet"
    blocks={[{type:'tool_use',id:'p',name:'run_code',status:'running',input:{},partialJson:'',roundKey:'r1',
      ptcChildren:[{id:'a',seq:1,tool:'bash',detail:'Bash',status:'running'}]}]}/>)
  expect(view.getByTestId('active-ptc')).toHaveTextContent('1 underkald')
})

describe('ældre beskeder', () => {
  const messages = [msg({id:'recent', content:'Seneste besked'})]
  it('bevarer tråden og viser først starttiden, når hele historikken er hentet', async () => {
    const load = jest.fn(async () => undefined)
    const ui = await render(<MessageList messages={messages} blocks={[]} onLoadHistory={load}/>)
    expect(ui.queryByTestId('conversation-time')).toBeNull()
    expect(load).not.toHaveBeenCalled()
    await fireEvent.press(ui.getByLabelText('Hent ældre beskeder'))
    expect(load).toHaveBeenCalledTimes(1)
    await ui.rerender(<MessageList messages={[msg({id:'older', content:'Første besked'}), ...messages]} blocks={[]}/>)
    expect(ui.getByTestId('conversation-time')).toBeTruthy()
    expect(ui.queryByTestId('load-history')).toBeNull()
    expect(ui.getByText('Første besked')).toBeTruthy()
    expect(ui.getByText('Seneste besked')).toBeTruthy()
  })

  it('viser en ny chance ved fejl uden at lække serverens svar', async () => {
    const load = jest.fn(async () => undefined).mockRejectedValueOnce(new Error('intern fejl'))
    const ui = await render(<MessageList messages={messages} blocks={[]} onLoadHistory={load} />)
    await fireEvent.press(ui.getByTestId('load-history'))
    expect(ui.queryByText('intern fejl')).toBeNull()
    expect(ui.getByText('Seneste besked')).toBeTruthy()
    await fireEvent.press(ui.getByLabelText('Kunne ikke hente. Prøv igen'))
    expect(load).toHaveBeenCalledTimes(2)
    expect(ui.getByLabelText('Hent ældre beskeder')).toBeTruthy()
  })

  it('afviser dobbelttryk og lader ikke tidligere fejl følge med til en ny samtale', async () => {
    let reject!: () => void
    const load = jest.fn(() => new Promise<void>((_, fail) => { reject = () => fail(new Error('fejl')) }))
    const next = jest.fn(async () => undefined)
    const ui = await render(<MessageList sessionId="a" messages={messages} blocks={[]} onLoadHistory={load} />)
    await fireEvent.press(ui.getByTestId('load-history'))
    expect(ui.getByLabelText('Henter ældre beskeder…').props.accessibilityState.busy).toBe(true)
    await fireEvent.press(ui.getByTestId('load-history'))
    expect(load).toHaveBeenCalledTimes(1)
    await ui.rerender(<MessageList sessionId="b" messages={messages} blocks={[]} onLoadHistory={next} />)
    await act(async () => { reject() })
    await fireEvent.press(ui.getByLabelText('Hent ældre beskeder'))
    expect(next).toHaveBeenCalledTimes(1)
    expect(load).toHaveBeenCalledTimes(1)
  })
})
