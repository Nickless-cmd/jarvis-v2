/** Scenarier til den visuelle prøve. Data, ikke kode: hændelsesforløb som `__spil` afspiller gennem produktionsvejen. */
const hurtig = (ord, pakMs = 100) => ({ text: { ord, pakOrd: 30, pakMs } })
const jaevn = (ord) => ({ text: { ord, pakOrd: 12, pakMs: 500 } }) // ~150 tegn/s: som en rigtig model skriver
const tanke = (ms) => ({ thinking: { ms, delta: 12, pakMs: 100 } })
const kald = (toolMs, steps) => ({ tool: { toolMs, ...(steps ? { steps } : {}) } })
const finale = (ord = 200) => ({ final: { ord, pakOrd: 15, pakMs: 500 } })
export const SCENARIER = {
  'kort-tur': { titel: 'Kort tur (3 runder)', script: [tanke(900), kald(1500, ['Læser filen', 'Finder fejlen']), jaevn(40), kald(1200), jaevn(30), finale(90)] },
  'lang-agentisk': {
    titel: 'Lang agentisk tur (9 runder, tænkning, korte og lange kald, mellemsynteser, fold)',
    script: [
      tanke(1400), kald(2500, ['Læser kildefilerne', 'Sammenligner med testen']), jaevn(45),
      tanke(900), kald(4500, ['Kører testsuiten', 'Samler fejlene', 'Ordner resultatet']), jaevn(70),
      kald(900), hurtig(120),
      tanke(1800), kald(2200, ['Søger efter kaldere']), jaevn(55),
      kald(5200, ['Bygger projektet', 'Tjekker typer', 'Kører lint', 'Samler målingerne']), jaevn(35),
      tanke(700), kald(1500), hurtig(160),
      tanke(2200), kald(3000, ['Retter rækkefølgen', 'Kører de berørte tests']), jaevn(60),
      kald(800), jaevn(25),
      tanke(1200), kald(2600, ['Verificerer i browseren', 'Sammenligner skærmbilleder']), jaevn(50),
      tanke(1600), finale(230),
    ],
  },
  'working-steps': {
    titel: 'Working steps: hurtige små skift, store skift og en lang vente-periode',
    script: [
      tanke(600),
      kald(3000, ['Læser fil 1', 'Læser fil 2', 'Læser fil 3', 'Læser fil 4', 'Læser fil 5', 'Læser fil 6']),
      jaevn(30),
      kald(7500, ['Kører testsuiten', 'Kører testsuiten (12 tests)', 'Samler fejlene', 'Bygger rapporten', 'Skriver resultatet']),
      jaevn(30),
      kald(3200, ['Søger efter kaldere', 'Søger efter kaldere i testene', 'Sammenligner resultaterne']),
      jaevn(25),
      finale(90),
    ],
  },
  'efterslaeb': { titel: 'Efterslæb: serveren er langt foran visningen', script: [tanke(300), hurtig(330), kald(300), hurtig(110), tanke(500), kald(600, ['Tjekker']), hurtig(120), finale(160)] },
}
