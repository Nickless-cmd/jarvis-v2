/**
 * MÅLING, ikke en vagt: hvilke argumenter sender de to flader til `TurHoved` —
 * og hvor er de uenige?
 *
 * Bjørn 30/10-2026: «Sammenlign alle TurHoved-argumenter fra begge flader».
 * Baggrunden er at ÉN divergens (`koerer`) levede utestet i uger, indtil den
 * blev fundet ved en tilfældig gennemlæsning. Spørgsmålet er om der er flere.
 *
 * ## Kontrakten har ni argumenter
 *
 * `tekst` · `aaben` · `onToggle` · `koerer` · `sekunder` · `meta` ·
 * `levende` · `foldbar` · `knapRef`
 *
 * (`skillelinje` stod her indtil 15/11-2026 — stregen under hovedet er fjernet
 * helt, se `turhoved.css`. `levende` manglede i listen og er tilføjet.)
 *
 * ## Hvad målingen viser
 *
 * Fire af dem er reelt forskellige, og de er IKKE alle fejl:
 *
 * 1. `tekst` — chat: `model.hovedTekst` («Arbejder»/«Arbejdet»/«Tænker»).
 *    code: `turFortalt(...)` («Læste 3 filer · 42s»). TO SPROG, ikke en fejl:
 *    chat har ingen værktøjsliste at fortælle om, code har.
 *    **AFGJORT 30/10-2026: ensrettes IKKE.** Hver flade bærer sin egen
 *    eksplicitte instruks fra Bjørn — 17/10 («istedet for arbejdsorløb så
 *    bare arbejder under kørslen og arbejdet når den er færdig») og 22/9
 *    («Læste 3 filer · 42s»). `turFortalt` kræver desuden `familier` og
 *    `kald`, som kun findes i code-modens `opdel`-resultat; chat ville ikke
 *    kunne kalde den uden at opfinde data.
 * 2. `sekunder` — chat: `useTurSekunder(...) ?? varighedSekunder` (altid sat).
 *    code: `!streaming ? turSekunder : null`. **AFGJORT 30/10-2026:
 *    forskellen BLIVER — den er ikke en manglende visning.** Code mode viser
 *    nemlig uret mens turen kører, blot ET ANDET STED: `rv-rundeur` med
 *    `RullendeUr` i den aktive rundelinje (RaekkeTranskript.tsx:370-371).
 *    `turSekunder` beregnes live i begge flader (:441). Satte man den også i
 *    hovedet, ville code mode vise TO ure samtidig. Hovedets ur er
 *    efterspillets tal; rundelinjens er det levende.
 * 3. `skillelinje` — chat: bar prop (altid sand). code: `visSkillelinje`
 *    (sand når svaret er begyndt). **AFGJORT 30/10-2026: forskellen BLIVER.**
 *    Bjørn valgte «behold som nu — stregen glider ind ved turstart og bliver».
 *    `turhoved.css` er allerede bygget til netop det (`animation … both`,
 *    så `from` er den faktiske starttilstand uanset hvornår attributten
 *    sættes), og hans ord fra 22/10 står i CSS-kommentaren: «det burde komme
 *    fra starten og blive». Chat mode har ingen svar-lås at vente på, så
 *    code-modens gate ville fjerne stregen i præcis den fase hvor hovedet
 *    står og siger «Arbejder».
 *
 *    MÅLT 30/10-2026 i Chromium og RETTET samme dag (c1e2cfc57): fordi
 *    `data-skillelinje` er sand fra første render, fyrede `@keyframes` ved
 *    HVER mount — reload af 20 persisterede ture gav 20 animationer, og én
 *    React-remount gen-fyrede den midt i en samtale. Indglidningen er nu
 *    bundet til `data-levende` (prop `levende={streaming}`), så kun den
 *    streamende tur animerer og persisteret historik staar stille.
 * 4. `knapRef` — kun code sender den (`useFoldPosition` bruger den til at
 *    holde foldelinjen på skærmen). Chat har ingen scroll-anker.
 *
 * `aaben`, `onToggle`, `koerer`, `foldbar` og `meta` er ens i form (meta er
 * betinget begge steder, men af samme grund: kun når der er tokens).
 *
 * ## Hvorfor testen er en MÅLING
 *
 * Den låser ikke adfærden. Den dokumenterer hvad de to flader gør NU, så en
 * fremtidig ændring kan se om den flyttede en forskel — og så en beslutning
 * om at ensrette dem kan træffes på målte tal i stedet for på hukommelse.
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const RICH = resolve(__dirname)

function kilde(fil: string): string {
  return readFileSync(resolve(RICH, fil), 'utf8')
}

/** Træk argument-blokken ud af det FØRSTE `<TurHoved` i filen.
 *
 *  FÆLDE (målt 30/10-2026): den første `/>` i blokken er IKKE elementets
 *  afslutning — `meta` indeholder `<RullendeTokens … />`, så et naivt
 *  `indexOf('/>')` klipper blokken midt i `meta` og gør alt derefter
 *  usynligt. Vi tæller derfor klammer: elementet slutter ved den `/>` der
 *  står på klamme-niveau 0. */
function argumenter(fil: string): Map<string, string> {
  const tekst = kilde(fil)
  const start = tekst.indexOf('<TurHoved')
  expect(start, `${fil} kalder ikke TurHoved`).toBeGreaterThan(-1)

  let dybde = 0
  let slut = -1
  for (let i = start; i < tekst.length - 1; i++) {
    const c = tekst[i]
    if (c === '{') dybde++
    else if (c === '}') dybde--
    else if (c === '/' && tekst[i + 1] === '>' && dybde === 0) {
      slut = i
      break
    }
  }
  expect(slut, `${fil}: fandt ikke TurHoved-elementets afslutning`).toBeGreaterThan(-1)
  const blok = tekst.slice(start, slut)

  const ud = new Map<string, string>()
  // Hvert argument står som `navn={...}` eller `navn` (bar prop). Vi tager
  // kun topniveau: en linje der starter med whitespace og et navn.
  //
  // FÆLDE (målt 30/10-2026): `onToggle` har en flerlinjet arrow-body, så
  // klamme-tællingen ikke stopper ved elementets slutning — `const` og `if`
  // fra dens body blev læst som argumenter. Vi accepterer derfor KUN navne
  // fra kontrakten; alt andet er indhold, ikke props.
  const KONTRAKT = new Set([
    'tekst', 'aaben', 'onToggle', 'koerer', 'sekunder', 'meta',
    'levende', 'foldbar', 'knapRef',
  ])
  for (const linje of blok.split('\n')) {
    const m = /^\s{2,}([a-zA-Z][a-zA-Z0-9]*)(=\{|\s|$)/.exec(linje)
    const navn = m?.[1]
    if (!navn) continue
    if (!KONTRAKT.has(navn)) continue
    ud.set(navn, linje.trim())
  }
  return ud
}

describe('TurHoved-argumenter — de to flader sammenlignet', () => {
  const chat = argumenter('ChatFlowPresentation.tsx')
  const code = argumenter('RaekkeTranskript.tsx')

  it('begge flader sender de samme ni argumenter fra kontrakten', () => {
    const kontrakt = [
      'tekst', 'aaben', 'onToggle', 'koerer', 'sekunder', 'meta',
      'levende', 'foldbar', 'knapRef',
    ]
    const chatNavne = [...chat.keys()].sort()
    const codeNavne = [...code.keys()].sort()

    // MÅLT: chat sender otte (ingen knapRef), code sender ni.
    expect(chatNavne).toEqual(
      kontrakt.filter((n) => n !== 'knapRef').sort(),
    )
    expect(codeNavne).toEqual([...kontrakt].sort())
  })

  it('koerer er ensrettet — begge sender arbejdeKoerer uden guard', () => {
    // Dette er den divergens der blev rettet 30/10-2026 (c608b89a5f31).
    // Testen står her som kontrast: den var FORSKELLIG før.
    expect(chat.get('koerer')).toBe('koerer={arbejdeKoerer}')
    expect(code.get('koerer')).toBe('koerer={arbejdeKoerer}')
  })

  it('levende er ens i begge flader — og driver indglidningen', () => {
    // Tilføjet 30/10-2026 sammen med rettelsen (c1e2cfc57) for at styre
    // stregens indglidning. Stregen er væk 15/11-2026, men `data-levende`
    // bliver: den driver nu morph-animationen `chat-flow-hoved-ind` i
    // `chat-flow.css`, så kun en tur der faktisk er levende animerer ind.
    expect(chat.get('levende')).toBe('levende={streaming}')
    expect(code.get('levende')).toBe('levende={streaming}')
  })

  it('tekst er to sprog — og det er tilsigtet, ikke en divergens', () => {
    // chat: hovedTekst («Arbejder»/«Arbejdet»/«Tænker»/«Tænkte»)
    // code: turFortalt («Læste 3 filer · 42s»)
    expect(chat.get('tekst')).toContain('model.hovedTekst')
    expect(code.get('tekst')).toContain('turFortalt')
  })

  it('sekunder er SPEJLVENDT forskellig — chat viser det levende ur i hovedet', () => {
    // VENDT 14/11-2026 (Bjørn): «sekunder Xs i turhoved skal forsvinde når
    // turen er slut. og vises mens turen køre».
    //
    // Før 14/11 var forskellen den modsatte: chat viste det FROSNE tal i
    // hovedet, code viste det levende i rundelinjen. Den aftale holdt kun så
    // længe chat mode ikke havde noget levende sted at sætte uret — chat mode
    // har ingen `rv-rundeur`. Nu bærer hovedet det levende ur og slipper det
    // ved turens slutning; code er urørt.
    // VENDT 14/11-2026 (Bjørn): «gem turhoved til det foldes». Hovedet er nu
    // turens RESULTAT og findes først når turen er slut — netop hvor
    // `streaming` er falsk. Bandt vi tallet til streamen, stod hovedet uden ur
    // i præcis den fase det ejer. Chat bærer derfor tallet ubetinget.
    expect(chat.get('sekunder')).toBe('sekunder={sekunder}')
    expect(code.get('sekunder')).toContain('!streaming')
  })

  it('code mode viser uret LIVE i rundelinjen — derfor er hovedets gate ikke en mangel', () => {
    // Afgørelsens BÆRENDE faktum (30/10-2026). Hvis denne linje forsvinder,
    // er begrundelsen for `sekunder`-forskellen ikke længere sand: så viser
    // code mode INTET ur mens turen kører, og hovedet burde tage over.
    // Vagten findes fordi en afgørelse der hviler på en mekanisme ingen
    // vogter, er en afgørelse der stille kan blive forkert.
    //
    // FÆLDE (målt 30/10-2026): første udgave brugte `toContain('rv-rundeur')`,
    // og den blev GRØN da jeg muterede klassen til `rv-rundeur-MUTERET` —
    // mutationsstrengen indeholder jo stadig originalen. En delstreng-vagt
    // måler næsten intet. Der matches derfor på den præcise attribut.
    const tekst = kilde('RaekkeTranskript.tsx')
    expect(tekst).toContain('className="rv-rundeur"')
    // 30/11-2026: udtrykket blev `(codeLifecycle ? frozenSeconds.current : turSekunder)`.
    // `frozenSeconds.current` sættes til `turSekunder` mens runden er mekanisk
    // aktiv, så uret TÆLLER stadig i den aktive runde — og fryser først når
    // kaldene er færdige. Præmissen («code mode viser uret LIVE i rundelinjen»)
    // holder derfor; vagten matcher nu den faktiske form i stedet for den gamle.
    // Unified Round: `codeLifecycle` er ikke længere et flag; uret følger altid `frozenSeconds`.
    expect(tekst).toContain('<RullendeUr sek={frozenSeconds.current!} />')
  })

  it('skillelinjen er VÆK fra begge flader — ikke længere en forskel', () => {
    // 30/10-2026 valgte Bjørn at chat skulle BEHOLDE stregen. 14/11 ombestemte
    // han sig for chat («fjern skill linjen mellem hoved og besked»), og 15/11
    // for code mode. Forskellen er dermed ikke «afgjort» længere — den findes
    // ikke.
    //
    // Stregen er fjernet HELT: prop, `@keyframes rv-skillelinje-ind` og
    // `::after`-reglen. En prop hvis to værdier begge betød «slukket» er død
    // kode, så den er ikke sat til `false` — den er ude af kontrakten.
    expect(chat.has('skillelinje')).toBe(false)
    expect(code.has('skillelinje')).toBe(false)

    // Og CSS'en må ikke genindføre den ad bagdøren. Vagten måler REGLERNE,
    // ikke ordet: en kommentar der forklarer hvad der blev fjernet skal kunne
    // nævne navnet uden at vælte testen — ellers tvinger vagten dokumentationen
    // til at være upræcis.
    const css = readFileSync(resolve(RICH, '../../styles/turhoved.css'), 'utf8')
    expect(css).not.toMatch(/@keyframes\s+rv-skillelinje-ind\s*\{/)
    expect(css).not.toMatch(/\[data-skillelinje\]/)
    expect(css).not.toMatch(/\.rv-tur::after/)
    expect(css).not.toContain('var(--rv-skillelinje')
  })

  it('kun code sender knapRef — chat har intet scroll-anker', () => {
    expect(chat.has('knapRef')).toBe(false)
    expect(code.get('knapRef')).toBe('knapRef={turRef}')
  })

  it('foldbar er ens i form: begge gater på om der ER arbejde', () => {
    expect(chat.get('foldbar')).toBe('foldbar={harArbejde || harUafsluttetArbejde}')
    expect(code.get('foldbar')).toBe('foldbar={arbejdeTilHoved.length > 0}')
  })
})
