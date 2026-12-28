import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'
import { SettingsProvider } from '../../contexts/SettingsContext'

vi.mock('../../lib/useChatPacedBlocks', () => ({
  useChatPacedBlocks: (blocks: ContentBlock[]) => blocks,
}))

function summary(text: string, index: number): ContentBlock {
  return { type: 'tool_use_summary', summary: text, preceding_tool_use_ids: [`t${index}`] }
}

const common = {
  density: 'compact' as const,
  streaming: true,
  status: 'working' as const,
  finalAnswerStarted: false,
  runId: 'run-1',
}

describe('ChatFlowPresentation', () => {
  it('viser output-tokens i turhovedet — ikke i rundelinjen', () => {
    // RETTET 14/11-2026 (Bjørn): «du har blandet turhoved ind i rundelinjen i
    // stedet for at lade dem være adskilt». Tallet hører i hovedet — det er
    // turens RESULTAT. Rundelinjen siger hvad der sker nu; hovedet hvad turen
    // kostede. De skal ikke bære det samme.
    const arbejde: ContentBlock = { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done' }
    const { container } = render(<ChatFlowPresentation {...common} streaming={false}
      status="done" blocks={[arbejde]} tokens={321} varighedSekunder={12} />)
    expect(container.querySelector('.rv-turMeta .rullende')).toHaveAttribute('aria-label', '321')
    expect(container.querySelector('.rv-turMeta')).toHaveTextContent('output')
    expect(container.querySelector('.chat-flow-round-tokens')).toBeNull()
    expect(container.querySelector('.chat-flow-round-tid')).toBeNull()

    // Rækkefølgen ER kontrakten (Bjørn 14/11-2026: tallet «hørte til i enden af
    // turhoved»). Uret beskriver VARIGHEDEN og står derfor først; token-tallet
    // beskriver RESULTATET og står i enden. Stod det omvendt, læste linjen som
    // om tallet var en del af tiden.
    const tid = container.querySelector('.rv-turTid')
    const meta = container.querySelector('.rv-turMeta')
    expect(tid).not.toBeNull()
    expect(meta).not.toBeNull()
    expect(tid!.compareDocumentPosition(meta!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('shows the work disclosure before one final answer and keeps deliveries outside it', () => {
    const onWorkExpanded = vi.fn()
    const blocks: ContentBlock[] = [
      { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done' },
      // Leveringen er runtimes stempel på fladen — ikke dens placering før svarteksten.
      { type: 'image', src: 'data:image/png;base64,AA', alt: 'Rapport', delivery: 'terminal' },
      { type: 'text', text: 'Her er resultatet.', phase: 'final_answer' },
    ]
    render(<SettingsProvider><ChatFlowPresentation {...common} blocks={blocks}
      finalAnswerStarted status="working" onWorkExpanded={onWorkExpanded} /></SettingsProvider>)
    // VENDT 18/11-2026: hovedet står hele turen, så der ER en «Arbejdet»-knap
    // at folde ud under streamen — men folden er lukket indtil man trykker.
    // (Datid, fordi fixturen har `finalAnswerStarted`: svaret er begyndt, så
    // turen arbejder ikke længere.) Det der stadig skal holde: svaret og
    // leverancen hører UDEN FOR gruppen.
    expect(document.querySelector('.rv-tur')).toBeVisible()
    const gruppe = document.querySelector('.chat-flow-gruppe') as HTMLElement
    expect(gruppe).not.toBeNull()
    expect(within(gruppe).queryByText('Her er resultatet.')).not.toBeInTheDocument()
    expect(document.querySelector('.chat-flow-answer')).toHaveTextContent('Her er resultatet.')
    const delivery = screen.getByRole('img', { name: 'Rapport' })
    expect(delivery).toBeInTheDocument()
    expect(gruppe).not.toContainElement(delivery)
  })

  it('renders split stream blocks as one markdown answer without breaking a word', () => {
    render(<ChatFlowPresentation {...common} finalAnswerStarted blocks={[
      { type: 'text', text: 'L', phase: 'final_answer' },
      { type: 'text', text: 'ukket — du bekræftede selv leveringen.', phase: 'final_answer' },
    ]} />)

    const answer = document.querySelector('.chat-flow-answer') as HTMLElement
    expect(answer).toHaveTextContent('Lukket — du bekræftede selv leveringen.')
    expect(answer.querySelectorAll('p')).toHaveLength(1)
  })

  it('keeps confirmed answer text visible if the run returns to tool work', () => {
    const firstTool: ContentBlock = { type: 'tool_use', id: 't1', name: 'search', input: {}, status: 'done' }
    const firstAnswer: ContentBlock = { type: 'text', text: 'Første bekræftede svar.', phase: 'final_answer' }
    const view = render(<ChatFlowPresentation {...common}
      blocks={[firstTool, firstAnswer]} finalAnswerStarted />)
    expect(view.container.querySelector('.chat-flow-answer')).toHaveTextContent('Første bekræftede svar.')

    const secondTool: ContentBlock = { type: 'tool_use', id: 't2', name: 'read_file', input: {}, status: 'done' }
    const secondAnswer: ContentBlock = { type: 'text', text: 'Supplerende svar.', phase: 'final_answer' }
    view.rerender(<ChatFlowPresentation {...common}
      blocks={[firstTool, firstAnswer, secondTool, secondAnswer]} finalAnswerStarted />)

    const gruppe = document.querySelector('.chat-flow-gruppe') as HTMLElement
    // VENDT 14/11-2026: teksten må ikke stå som ARBEJDSDETALJE (foldet indhold)
    // — den hører i svar-lanen. Den kan stadig stå i den levende synteselinje,
    // som er turens ansigt mens den kører; det er en anden flade med en anden
    // rolle, og den forsvinder når turen slutter.
    //
    // 18/11-2026: under streaming er den levende fold ikke åbnet, og detaljerne
    // er bevidst ikke monteret (se gaten i komponenten) — så kravet er stadig
    // «findes ikke her».
    expect(gruppe.querySelector('.chat-flow-work-details')).toBeNull()
    expect(view.container.querySelector('.chat-flow-answer')).toHaveTextContent('Første bekræftede svar.')
    expect(view.container.querySelector('.chat-flow-answer')).toHaveTextContent('Supplerende svar.')
  })

  it.each([
    ['interrupted' as const, 'Afbrudt'],
    ['error' as const, 'Fejlede'],
  ])('preserves partial text and uses honest %s copy', (status, label) => {
    render(<ChatFlowPresentation {...common} status={status} streaming={false}
      blocks={[
        { type: 'thinking', thinking: 'arbejde' },
        { type: 'text', text: 'Et bevaret delsvar.' },
      ]} />)
    expect(screen.getByText(label)).toBeInTheDocument()
    expect(screen.getAllByText('Et bevaret delsvar.')).toHaveLength(1)
  })

  it('viser turens levende ur i hovedet — sekunder, og minutter efter et minut', () => {
    // Cifrene er delt i lodrette strimler, så den flade tekst læses fra
    // `aria-label` — det er også den skærmlæserne får.
    // RETTET 14/11-2026 (Bjørn): uret bor i hovedet, ikke i rundelinjen. Det
    // kan derfor kun måles på den afsluttede tur — som er præcis der hovedet
    // findes nu. Et værktøjskald sikrer at der er et hoved at måle på.
    const blokkeMedRunde: ContentBlock[] = [
      { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done' },
      summary('Fandt kilden', 1),
    ]
    const ur = () => document.querySelector('.rv-turTid')?.getAttribute('aria-label')
    const { rerender } = render(<ChatFlowPresentation {...common} streaming={false}
      status="done" turStart={Date.now() - 12_000} blocks={blokkeMedRunde} />)
    expect(ur()).toMatch(/^1[12]s$/)

    rerender(<ChatFlowPresentation {...common} streaming={false}
      status="done" turStart={Date.now() - 72_000} blocks={blokkeMedRunde} />)
    expect(ur()).toMatch(/^1m 1[12]s$/)
  })

  it('fjerner uret når strømmen er forbi — men beholder hovedet', () => {
    // VENDT IGEN 14/11-2026, tredje gang samme dag (Bjørn): «gem turhoved til
    // det foldes». Formiddagens regel var at tallet skulle forsvinde når turen
    // sluttede — den passede til en model hvor hovedet var en STATUS under
    // turen, og et stille tal derfor var et minde om noget forgangent. Med den
    // nye regel er hovedet turens RESULTAT: det findes først når turen er slut,
    // og tallet er dét resultatet koster. Fjernede vi det, ville hovedet stå
    // tomt i præcis den fase det ejer.
    //
    // Kontrasten er stadig pointen: hovedet bliver stående fordi der er et
    // værktøjskald at folde ud — og nu bærer det også sin varighed.
    const start = Date.now() - 95_000
    const { container } = render(<ChatFlowPresentation {...common} streaming={false} status="done"
      finalAnswerStarted turStart={start} turSlut={start + 95_000} blocks={[summary('Fandt kilden', 1)]} />)
    expect(container.querySelector('.rv-tur')).not.toBeNull()
    expect(container.querySelector('.rv-turTid')).not.toBeNull()
  })

  it('beholder indholdet i DOM\'en når folden lukker — blink 1', () => {
    // Bjørn 18/11-2026: «lad indholdet blive i DOM'en». Før var blokken
    // betinget af `aaben`, så den blev AFMONTERET i samme frame som rammen
    // begyndte at glide fra `1fr` til `0fr`. Der var da intet indhold tilbage
    // at animere, og folden blev et hop i stedet for en glidning — målt i
    // Chromium 18/11-2026: 24,78px → 0px i én frame.
    const blocks: ContentBlock[] = [
      { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done' },
      { type: 'text', text: 'Færdig.' },
    ]
    const view = render(<ChatFlowPresentation {...common} streaming
      status="working" blocks={blocks} rundeEtiketter={{ t1: 'Læste filen' }} />)
    expect(document.querySelector('.chat-flow-gruppe-ydre'))
      .toHaveAttribute('data-aaben', 'true')
    const aktivitet = document.querySelector('.chat-flow-work-details')
    expect(aktivitet).not.toBeNull()

    // Turen slutter → folden lukker.
    view.rerender(<ChatFlowPresentation {...common} streaming={false} status="done"
      finalAnswerStarted blocks={blocks} rundeEtiketter={{ t1: 'Læste filen' }} />)

    const lukket = document.querySelector('.chat-flow-gruppe-ydre') as HTMLElement
    expect(lukket).toHaveAttribute('data-aaben', 'false')
    // SAMME node, ikke en ny: indholdet blev ikke afmonteret og genmonteret.
    expect(document.querySelector('.chat-flow-work-details')).toBe(aktivitet)
    // Men det er erklæret utilgængeligt, så skjult arbejde hverken kan læses
    // af skærmlæsere eller nås med tab. Prisen for at fjerne blinket må ikke
    // være usynligt indhold der alligevel kan tilgås.
    expect(lukket).toHaveAttribute('inert')
    expect(lukket.querySelector('.chat-flow-gruppe')).toHaveAttribute('aria-hidden', 'true')
  })

  it('fjerner den levende syntese efter turen, men bevarer arbejdsdetaljerne', () => {
    render(<ChatFlowPresentation {...common} streaming={false} status="done"
      finalAnswerStarted blocks={[
        summary('Fandt kilden', 1),
        { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done' },
        { type: 'text', text: 'Svaret.' },
      ]} />)
    const hoved = document.querySelector('.rv-tur') as HTMLElement
    expect(hoved).toHaveAttribute('aria-expanded', 'false')

    fireEvent.click(hoved)
    const gruppe = document.querySelector('.chat-flow-gruppe') as HTMLElement
    expect(gruppe.closest('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
    expect(within(gruppe).queryByTestId('chat-flow-synthesis')).not.toBeInTheDocument()
    expect(gruppe.querySelector('.chat-flow-work-details')).not.toBeNull()

    // Og den afsluttede besked bærer den ikke som brødtekst.
    const svar = document.querySelector('.chat-flow-answer') as HTMLElement
    expect(within(svar).queryByText('Fandt kilden')).not.toBeInTheDocument()
  })

  it('holder syntesen ved dens runde i udfoldningen og ude af slutsvaret', () => {
    const blocks: ContentBlock[] = [
      { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done' },
      { type: 'text', text: 'Jeg fandt årsagen og går videre.' },
      { type: 'tool_use_summary', summary: 'Læste konfigurationen',
        preceding_tool_use_ids: ['t1'], thinking_summary: 'Mistænkte en gammel indstilling' },
      { type: 'tool_use', id: 't2', name: 'bash', input: { command: 'npm test' }, status: 'done' },
      { type: 'text', text: 'Alt er rettet.' },
    ]
    render(<ChatFlowPresentation {...common} blocks={blocks}
      streaming={false} status="done" finalAnswerStarted />)

    const hoved = document.querySelector('.rv-tur') as HTMLElement
    fireEvent.click(hoved)
    const gruppe = document.querySelector('.chat-flow-gruppe') as HTMLElement
    expect(within(gruppe).getByText('Jeg fandt årsagen og går videre.')).toBeInTheDocument()
    expect(within(gruppe).getByText('Læste konfigurationen')).toBeInTheDocument()
    // Opening a round only reveals user-facing work.
    expect(gruppe.querySelector('.rv-arbejdsrunde')).not.toBeNull()
    fireEvent.click(within(gruppe).getByRole('button', { name: 'Læste konfigurationen' }))
    expect(gruppe).not.toHaveTextContent('Mistænkte en gammel indstilling')
    expect(gruppe).toHaveTextContent('Læste konfigurationen')

    const svar = document.querySelector('.chat-flow-answer') as HTMLElement
    expect(within(svar).getByText('Alt er rettet.')).toBeInTheDocument()
    expect(within(svar).queryByText('Jeg fandt årsagen og går videre.')).not.toBeInTheDocument()
    expect(within(svar).queryByText('Læste konfigurationen')).not.toBeInTheDocument()
  })

  it('viser historiske synteser i folden selv om final_answer_start ikke genindlæses', () => {
    const blocks: ContentBlock[] = [
      { type: 'text', text: 'Jeg tjekker først repoet.' },
      { type: 'tool_use', id: 't1', name: 'bash', input: {}, status: 'done' },
      { type: 'text', text: 'Nu tjekker jeg visningen.' },
      { type: 'tool_use', id: 't2', name: 'bash', input: {}, status: 'done' },
      { type: 'tool_use_summary', summary: 'Genbyggede desk-web’en', preceding_tool_use_ids: ['t2'] },
      { type: 'text', text: 'Kørt to runder. Her er resultatet.' },
      { type: 'progress', tool_use_id: 't2', parent_tool_use_id: null,
        message: 'Kører kommando', tool: 'bash', hint: '', status: 'done' },
    ]
    render(<ChatFlowPresentation {...common} blocks={blocks}
      streaming={false} status="done" finalAnswerStarted={false} />)

    fireEvent.click(document.querySelector('.rv-tur') as HTMLElement)
    const gruppe = document.querySelector('.chat-flow-gruppe') as HTMLElement
    expect(within(gruppe).getByText('Jeg tjekker først repoet.')).toBeInTheDocument()
    expect(within(gruppe).getByText('Nu tjekker jeg visningen.')).toBeInTheDocument()

    const svar = document.querySelector('.chat-flow-answer') as HTMLElement
    expect(within(svar).getByText('Kørt to runder. Her er resultatet.')).toBeInTheDocument()
    expect(within(svar).queryByText('Jeg tjekker først repoet.')).not.toBeInTheDocument()
    expect(within(svar).queryByText('Nu tjekker jeg visningen.')).not.toBeInTheDocument()
  })

  it('marks its bounded activity viewport for motion-safe styling and one polite announcement', () => {
    render(<ChatFlowPresentation {...common} blocks={[]} />)
    const rail = screen.getByTestId('chat-flow-activity')
    expect(rail).toHaveClass('chat-flow-activity--motion-safe')
    expect(screen.getAllByRole('status')).toHaveLength(1)
  })
})

describe('ChatFlowPresentation — turhovedet fra første ord', () => {
  // VENDT 14/11-2026 (Bjørn): «turhoved skjules, og kun den aktive rundelinje
  // vises … og så når rundelinjen forsvinder morpher turhoved — som har kørt
  // hele tiden — ind». Den gamle regel (17/10-2026: «lige som i code mode
  // skal turhoved vises hele tiden før de første ord») satte hovedet først,
  // men dengang var der ingen rundelinje at give scenen til. Resultatet var
  // en død etiket over en puls der sagde præcis det samme.
  it('viser rundelinjen med det samme turen kører — hovedet står over den', async () => {
    // VENDT 18/11-2026: hovedet venter ikke længere. Det står fra første
    // frame og bærer «Tænker», mens rundelinjen bærer det samme ord som
    // status. To linjer, to opgaver — men ingen af dem ankommer senere.
    render(<ChatFlowPresentation {...common} blocks={[]} />)
    const hoved = document.querySelector('.rv-tur') as HTMLElement
    expect(hoved).not.toBeNull()
    expect(hoved).toHaveTextContent('Tænker')
    const runde = screen.getByTestId('chat-flow-round-line')
    await waitFor(() => expect(runde).toHaveTextContent('Tænker'))
  })

  it('holder skillelinjen slukket gennem hele chat-streamen', () => {
    // Modsat code mode, hvor stregen taendes af en gate. Chat mode har ingen
    // streg i nogen fase — så der er intet at animere og intet at glemme.
    // VENDT 18/11-2026: hovedet findes nu i ALLE faser, så testen måler det
    // der faktisk betyder noget — at der aldrig sættes en streg på det.
    const view = render(<ChatFlowPresentation {...common} blocks={[]} />)
    expect(document.querySelector('.rv-tur')).not.toBeNull()
    expect(document.querySelector('.rv-tur')).not.toHaveAttribute('data-skillelinje')

    view.rerender(<ChatFlowPresentation {...common} streaming status="working" blocks={[
      { type: 'text', text: 'Svaret', phase: 'final_answer' },
    ]} finalAnswerStarted />)
    expect(document.querySelector('.rv-tur')).not.toHaveAttribute('data-skillelinje')

    // Den afsluttede tur uden runder har intet hoved (målt: `harRunder` falsk
    // og ingen varighed) — så der er stadig intet at sætte en streg på.
    // `streaming` skal slås FRA her: `common` har den sat, og så kører turen
    // fortsat, hvor hovedet nu står (18/11-2026).
    view.rerender(<ChatFlowPresentation {...common} streaming={false} status="done" blocks={[
      { type: 'text', text: 'Svaret', phase: 'final_answer' },
    ]} finalAnswerStarted />)
    expect(document.querySelector('.rv-tur')).toBeNull()
  })

  it('viser intet hoved på en afsluttet tur uden værktøjskald', () => {
    // VENDT 14/11-2026 (Bjørn): «hvis ingen runder er kørt i turen bør
    // turhoved forsvinde når beskeden starter». Den tidligere test bekræftede
    // det modsatte (17/10-2026: «det skal være der osse uden tool kald») — men
    // dengang handlede det om at hovedet manglede MENS turen kørte. Her er
    // turen færdig, der er intet at folde ud, og et «Tænkte 12s» over et
    // direkte svar er en label uden indhold.
    //
    // Varigheden alene bærer den ikke: `varighedSekunder` er stadig sat, så
    // testen beviser at det er fraværet af runder — ikke fraværet af et ur —
    // der fjerner hovedet.
    const { container } = render(<ChatFlowPresentation {...common}
      blocks={[{ type: 'text', text: 'Et rent svar.' }]}
      streaming={false} status="done" finalAnswerStarted varighedSekunder={12} />)
    expect(container.querySelector('.rv-tur')).toBeNull()
  })

  it('beholder hovedet — men ikke uret — når turen HAR kaldt runder', () => {
    // Modstykket til testen ovenfor: samme afsluttede tur, men med ét
    // værktøjskald. Så er der noget at folde ud, og hovedet bliver stående.
    const { container } = render(<ChatFlowPresentation {...common}
      blocks={[
        { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done' },
        { type: 'text', text: 'Et rent svar.', phase: 'final_answer' },
      ]}
      streaming={false} status="done" finalAnswerStarted varighedSekunder={12} />)
    const hoved = container.querySelector('.rv-tur') as HTMLElement
    expect(hoved).not.toBeNull()
    // Intet at folde i denne fixture? Jo — `tool_use` gør den foldbar.
    expect(hoved.tagName).toBe('BUTTON')
    // Uret STÅR nu (VENDT 14/11-2026, Bjørn: «gem turhoved til det foldes»).
    // Hovedet er turens RESULTAT og findes først når turen er slut — netop dér
    // hvor `streaming` er falsk. Bandt vi tallet til streamen, ville hovedet
    // stå uden ur præcis i den fase det nu ejer. Den tidligere regel («sekunder
    // Xs skal forsvinde når turen er slut») hørte til den model hvor hovedet
    // var en status under turen; det er det ikke længere.
    expect(container.querySelector('.rv-turTid')).not.toBeNull()
  })

  it('tegner intet hoved når der hverken er arbejde, kørsel eller varighed', () => {
    render(<ChatFlowPresentation {...common} blocks={[]}
      streaming={false} status="done" finalAnswerStarted />)
    expect(document.querySelector('.rv-tur')).toBeNull()
  })

  it('melder først den afsluttede live-række klar til persisteret overtagelse', () => {
    const onAnswerPaced = vi.fn()
    render(<ChatFlowPresentation {...common}
      blocks={[
        { type: 'tool_use', id: 't1', name: 'bash', input: {}, status: 'done' },
        { type: 'text', text: 'Det færdige svar.' },
      ]}
      streaming={false} status="done" finalAnswerStarted paceFinalAnswer
      onAnswerPaced={onAnswerPaced} />)

    expect(onAnswerPaced).toHaveBeenCalledOnce()
  })

  it('lader arbejdsdetaljerne blive i DOM\'en når folden lukkes (blink 1)', () => {
    // Bjørn 18/11-2026: «lad indholdet blive i DOM'en». Detaljerne var de sidste
    // der blev afmonteret ved lukket fold — man foldede ud, klikkede luk, og i
    // samme frame som rækken begyndte at glide var indholdet væk: rækken gled
    // TOM i stedet for at glide sammen.
    const blokke: ContentBlock[] = [
      { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done' },
      { type: 'text', text: 'Det færdige svar.' },
    ]
    const { container } = render(<ChatFlowPresentation {...common}
      blocks={blokke} streaming={false} status="done" finalAnswerStarted />)

    const ydre = container.querySelector('.chat-flow-gruppe-ydre') as HTMLElement
    expect(ydre).toHaveAttribute('data-aaben', 'false')

    // Kernen: den LUKKEDE fold har stadig sit indhold.
    const detaljer = ydre.querySelector('.chat-flow-work-details')
    expect(detaljer).not.toBeNull()

    // Og det er SAMME node når folden åbnes. Er identiteten ny, er der sket en
    // af- og genmontering undervejs — og så er der intet at animere fra.
    fireEvent.click(container.querySelector('.rv-tur') as HTMLElement)
    expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
    expect(container.querySelector('.chat-flow-work-details')).toBe(detaljer)
  })
})
