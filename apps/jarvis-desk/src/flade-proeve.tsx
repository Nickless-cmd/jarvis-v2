/// <reference types="vite/client" />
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

// Tokenet kommer fra miljøet (VITE_PROBE_TOKEN), udstedt af
// `core.runtime.jarvisx_auth.issue_token` mod samme hemmelighed som API'et
// verificerer med. Målt 9/12-2026: her stod den hardkodede streng `probe`, som
// API'et afviste med 401 — så persistens-testen målte en afvist skrivning og
// rapporterede den som «glemt». Et token der ikke kan verificere er ikke et
// token; harnessen skal nægte at starte uden et rigtigt et.
const probeToken = import.meta.env.VITE_PROBE_TOKEN as string | undefined
if (!probeToken) {
  throw new Error(
    'VITE_PROBE_TOKEN mangler — udsted et token med issue_token() og sæt det i miljøet',
  )
}

// API-adressen kommer fra miljøet (VITE_PROBE_API), så orkestratoren kan give
// hver kørsel en fri port. Fallback er den gamle faste port, så harnessen
// stadig kan køres manuelt.
const apiBaseUrl = (import.meta.env.VITE_PROBE_API as string | undefined) ?? 'http://127.0.0.1:8101'

const cfg = {
  apiBaseUrl,
  authToken: probeToken,
}

// Session-prefix fra URL'en (?session=desk / ?session=mobil / ?session=replay).
// Målt 9/12-2026: alle scenarier brugte «s1», så desktop-scenariet gemte 55 og
// mobil-scenariet arvede den historik og fejlede på «10, 70, 40». En accept der
// deler state med den forrige accept måler den forrige accept.
const SESSION = new URLSearchParams(location.search).get('session') ?? 's'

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
          <Flade sessionId={`${SESSION}-a`} beskedId="m1" instans="0" titel="Flade A" vaerdi={10} />
        </section>
        <section data-proeve="flade-b">
          <Flade sessionId={`${SESSION}-a`} beskedId="m1" instans="1" titel="Flade B" vaerdi={70} />
        </section>
        {/* Anden samtale: SKAL isoleres fra begge de to ovenfor. */}
        <section data-proeve="flade-c">
          <Flade sessionId={`${SESSION}-b`} beskedId="m1" instans="0" titel="Flade C" vaerdi={40} />
        </section>
      </div>
    </FladeKontrolContext.Provider>
  </FladeApiContext.Provider>,
)
