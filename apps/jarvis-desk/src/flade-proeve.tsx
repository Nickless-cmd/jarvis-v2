/**
 * Browser-harness for G5: den FAKTISKE `NativeRichBlock` i en rigtig browser.
 *
 * Komponenttests beviser at koden kalder det rigtige — ikke at brugeren ser
 * fladen. Denne harness monterer samme komponent gennem samme contexts som
 * `ChatFlowPresentation` gør, så en fejl i CSS, hooks-rækkefølge eller
 * identitetskæden ville vise sig her og ikke i en grøn test.
 *
 * To flader med IDENTISK struktur står side om side: de skal have hver sin
 * historik, og det er synligt som to forskellige slider-værdier.
 *
 * Serveres kun af vite dev-server. Bygges aldrig ind i dist-web.
 */
import { createRoot } from 'react-dom/client'
import './styles/tokens.css'
import './styles/chat-flow.css'
import './styles/app.css'
import {
  FladeApiContext,
  FladeKontrolContext,
  FladePraesentationContext,
  NativeRichBlock,
} from './components/rich/NativeRichBlock'

const spec = (titel: string, vaerdi: number) =>
  JSON.stringify({
    type: 'control',
    title: titel,
    fields: [
      { kind: 'slider', bind: 'antal', label: 'Antal', min: 0, max: 100, step: 1, value: vaerdi },
      { kind: 'text', text: `Dette er ${titel.toLowerCase()} — to flader med identisk struktur.` },
    ],
  })

const cfg = {
  apiBaseUrl: 'http://127.0.0.1:8101',
  authToken: 'probe', // noqa: literal-credential — dev-only harness, ingen rigtig konto
}

function Flade({ sessionId, beskedId, instans, titel, vaerdi }: {
  sessionId: string; beskedId: string; instans: string; titel: string; vaerdi: number
}) {
  return (
    <FladePraesentationContext.Provider value={{ sessionId, beskedId, instans }}>
      <NativeRichBlock code={spec(titel, vaerdi)} />
    </FladePraesentationContext.Provider>
  )
}

createRoot(document.getElementById('root')!).render(
  <FladeApiContext.Provider value={cfg}>
    <FladeKontrolContext.Provider value>
      <div style={{ maxWidth: 720, margin: '24px auto', display: 'grid', gap: 24 }}>
        {/* Samme samtale, samme besked, forskellig plads: SKAL isoleres. */}
        <section data-proeve="flade-a">
          <Flade sessionId="s1" beskedId="m1" instans="0" titel="Flade A" vaerdi={10} />
        </section>
        <section data-proeve="flade-b">
          <Flade sessionId="s1" beskedId="m1" instans="1" titel="Flade B" vaerdi={70} />
        </section>
        {/* Anden samtale: SKAL isoleres fra begge de to ovenfor. */}
        <section data-proeve="flade-c">
          <Flade sessionId="s2" beskedId="m1" instans="0" titel="Flade C" vaerdi={40} />
        </section>
      </div>
    </FladeKontrolContext.Provider>
  </FladeApiContext.Provider>,
)
