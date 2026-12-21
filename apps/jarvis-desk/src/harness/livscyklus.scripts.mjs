/**
 * REPRODUKTIONSMATRIX for den aktive rundelinjes livscyklus (2/12-2026). Hvert scenarie er et hændelsesforløb til `kontinuitet.tsx` (`__spil`), kørt med
 * autoritativ rundeidentitet (`rk`) og produktions-pacen (h80). Bogstaverne følger Bjørns matrix (A-M); K (reconnect) og L (historikvirtualisering) kan ikke
 * udtrykkes i harnessen og måles i den rigtige app.
 */
const tanke = (ms, navn) => ({ thinking: { ms, delta: 12, pakMs: 100, ...(navn ? { navn } : {}) } })
const vaerktoej = (toolMs = 500, extra = {}) => ({ tool: { toolMs, ...extra } })
const hurtig = (ord) => ({ text: { ord, pakOrd: 30, pakMs: 100 } })          // serveren langt foran paceren (~300 ord/s)
const finale = { final: { ord: 120, pakOrd: 40, pakMs: 100 } }
const runde = (taenkMs = 5000, ord = 40, toolMs = 500) => ({ runde: { taenkMs, ord, pakOrd: 6, pakMs: 100, toolMs } })
// 21/12-2026: efterligner Bjørns live-test i desk (ny session, «kør bash date, skriv 1-25»): tænkning, en kort indledende sætning, ét værktøjskald, en pause mens
// modellen svarer igen, og et slutsvar som nummereret liste streamet i token-store klumper (~2-4 tegn, ~8 ms). Målt serverside: første blok +11 s, slutsvar +17,7 s.
const TAL = ['Første', 'Andet', 'Tredje', 'Fjerde', 'Femte', 'Sjette', 'Syvende', 'Ottende', 'Niende', 'Tiende', 'Ellevte', 'Tolvte', 'Trettende', 'Fjortende', 'Femtende', 'Sekstende', 'Syttende', 'Attende', 'Nittende', 'Tyvende', 'Enogtyvende', 'Toogtyvende', 'Treogtyvende', 'Fireogtyvende', 'Femogtyvende']
const LISTE = TAL.map((t, i) => `${i + 1}. ${t} tal er på plads.`).join('\n')
export const SCENARIER_LIVE = {
  'N-live-21-12': [tanke(2500), { text: { ord: 9, pakOrd: 3, pakMs: 120 } }, vaerktoej(400), { sleep: 3500 }, { finalMd: { tekst: LISTE.trim(), pakTegn: 3, pakMs: 9 } }],
}
export const SCENARIER = {
  // Som den rigtige strøm (baseline 2/12-2026): første runde tool, så runder der åbner teksten, tænker og så skriver syntesen.
  'R-realistisk-straem': [vaerktoej(500), runde(), runde(), runde(), runde(), finale],
  'R2-realistisk-kort-taenkning': [vaerktoej(500), runde(2000), runde(2000), runde(2000), finale],
  'R3-realistisk-lang-taenkning': [vaerktoej(500), runde(9000), runde(9000), finale],
  'A-en-runde-flere-steps': [tanke(1200), vaerktoej(4000, { steps: ['Læser filen', 'Kører testen', 'Retter fejlen'] }), hurtig(90), finale],
  'B-runder-uden-syntese': [vaerktoej(600), vaerktoej(600), vaerktoej(600), hurtig(90), finale],
  'C-runder-med-synteser': [vaerktoej(600), hurtig(90), vaerktoej(600), hurtig(90), vaerktoej(600), hurtig(90), finale],
  'D-ny-straekning-med-lang-taenkning': [vaerktoej(600), hurtig(90), tanke(9000), vaerktoej(600), hurtig(90), finale],
  'E-sent-vaerktoejskald': [vaerktoej(600), hurtig(90), tanke(2000), { sleep: 8000 }, vaerktoej(600), hurtig(90), finale],
  'F-runtime-foer-den-visuelle-front': [hurtig(260), vaerktoej(300), hurtig(60), vaerktoej(300), hurtig(60), finale],
  'G-flere-runder-mens-lang-syntese-pacer': [vaerktoej(300), hurtig(300), vaerktoej(200), vaerktoej(200), vaerktoej(200), hurtig(90), finale],
  'H-kunstig-pause-10-30s': [vaerktoej(600), { sleep: 15000 }, hurtig(90), finale],
  'I-stroemmen-slutter-med-efterslaeb': [vaerktoej(300), hurtig(400), vaerktoej(300), hurtig(400), { final: { ord: 200, pakOrd: 60, pakMs: 100 } }],
  'M-runde-uden-foerste-blok': [vaerktoej(600), hurtig(90), { sleep: 8000 }, vaerktoej(600), hurtig(90), finale],
}
