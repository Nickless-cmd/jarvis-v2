import { describe, expect, it } from 'vitest'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'

const læs = (n: string) => readFileSync(join(__dirname, n), 'utf8')
const tokens = læs('tokens.css')
const app = læs('app.css')
const rail = læs('message-rail.css')
const chatReading = læs('chat-reading.css')

const brugte = (css: string) =>
  new Set([...css.matchAll(/var\((--[a-z0-9-]+)/g)].map((m) => m[1]))
const definerede = (css: string) =>
  new Set([...css.matchAll(/^\s*(--[a-z0-9-]+)\s*:/gm)].map((m) => m[1]))

describe('design-tokens', () => {
  it('giver kun chat-mode den rolige 16/24-læserytme', () => {
    expect(chatReading).toMatch(/\.chatview \.jarvis-body,[\s\S]*font-size:\s*16px;[\s\S]*line-height:\s*1\.5;/)
    expect(chatReading).not.toMatch(/\.codeview \.jarvis-body/)
    expect(chatReading).toMatch(/\.chatview \.jarvis-body h2\s*\{\s*font-size:\s*1\.3em;/)
  })

  it('holder miljø- og inspector-stil ude af den store app.css', () => {
    const miljø = læs('environment-inspector.css')
    expect(app).not.toMatch(/\.env-panel\s*\{/)
    expect(miljø).toMatch(/\.env-panel\s*\{/)
    expect(miljø).toMatch(/\.git-add/)
    expect(miljø).toMatch(/\.git-del/)
  })

  // 17/9-2026: et heredoc-script i kommandoen gjorde godkendelseskortet højere
  // end vinduet, og Godkend/Afvis kunne ikke nås.
  it('lader godkendelseskortets kommandotekst rulle, så knapperne kan nås', () => {
    const regel = app.match(/\.approvalcard-action\s*\{([^}]*)\}/)?.[1] ?? ''
    expect(regel).toMatch(/max-height:/)
    expect(regel).toMatch(/overflow:\s*auto/)
  })

  it('inline-kode er teal, ikke guld (Bjørn 17/9-2026)', () => {
    const regel = app.match(/\.jarvis-body :not\(pre\) > code\s*\{([^}]*)\}/)?.[1] ?? ''
    expect(regel).toMatch(/var\(--accent\)/)
    expect(app).not.toMatch(/#d4b97a/i)
  })

  it('links og commit-hashes er klikbare uden understregning', () => {
    const link = app.match(/\.jarvis-body a\s*\{([^}]*)\}/)?.[1] ?? ''
    const hash = app.match(/\.jarvis-body a > code\s*\{([^}]*)\}/)?.[1] ?? ''
    expect(link).toMatch(/text-decoration:\s*none/)
    expect(link).toMatch(/cursor:\s*pointer/)
    expect(hash).toMatch(/text-decoration:\s*none/)
    expect(hash).not.toMatch(/border-bottom/)
  })

  it('composerens fokus-kant er teal (accent), ikke den blå #2c3e54', () => {
    const regel = app.match(/\.composer:focus-within\s*\{([^}]*)\}/)?.[1] ?? ''
    expect(regel).toMatch(/var\(--accent\)/)
    expect(regel).not.toMatch(/#2c3e54/i)
  })

  it('PWA composer bruger mindst 16px paa iPhone for at undgaa fokus-zoom', () => {
    const web = læs('web-sidebar.css')
    expect(web).toMatch(/@media \(max-width: 600px\)[\s\S]*\.web-sidebar-closed \.composer-input[\s\S]*font-size:\s*16px/)
    expect(web).toMatch(/\.web-sidebar-closed \.composer-ghost[\s\S]*font-size:\s*16px/)
  })

  // Et var(--x) uden definition er ikke en skønhedsfejl: uden fallback
  // bliver `background: var(--bg)` gennemsigtig og `color: var(--fg)` arvet.
  // Med fallback brænder den en literal ind, som ikke følger temaskift.
  it('bruger ingen tokens der ikke er defineret', () => {
    const def = new Set([...definerede(tokens), ...definerede(app)])
    const manglende = [...brugte(app), ...brugte(rail), ...brugte(tokens)].filter((t) => !def.has(t))
    expect([...new Set(manglende)].sort()).toEqual([])
  })

  // Hvert tema skal kunne stå alene: arver et tema en farve fra det mørke
  // :root, ender fx gul #ffd166 som tekst på hvid baggrund.
  it('definerer de semantiske farver i det lyse tema', () => {
    const semantiske = ['--accent', '--error-fg', '--warn-fg', '--ok', '--tint', '--fg-0']
    for (const tema of ['light']) {
      const blok = tokens.match(
        new RegExp(`:root\\[data-theme="${tema}"\\]\\s*\\{([\\s\\S]*?)\\n\\}`),
      )
      expect(blok, `tema ${tema} mangler`).toBeTruthy()
      const har = definerede(blok?.[1] ?? "")
      expect(semantiske.filter((t) => !har.has(t)), `tema ${tema}`).toEqual([])
    }
  })

  // Bjørn 16/9-2026: «alt for mørk og alt har den samme farve sort», og efter
  // første forsøg: «du ramte oik farverne … nu lige har den stadig den brune».
  //
  // Den gamle test krævede mindst 1,10 mellem hvert trin. Det tal var MIT, ikke
  // forlæggets — CC's egne trin er 1,03 og 1,05. Kravet er nu 1:1 med det han
  // peger på, så tærsklen er skiftet ud med selve målingen.
  const MAALT_I_CC: Record<string, string> = {
    '--bg-0': '#111111',   // sidebar
    '--bg-1': '#151515',   // chat/hovedflade
    '--bg-2': '#1a1a19',   // hævet panel (miljøfelt, jobs-rude)
    '--bg-3': '#252524',   // kort i panelet
    '--bg-4': '#343434',   // valgt række
    '--line': '#292929',
    '--user-bubble': '#14402f',
    '--field-bg': '#20201f',
  }

  // 18/10-2026: `--field-bg` blev kun defineret i det mørke tema, så det lyse
  // arvede #20201f — et mørkt felt på en lys flade. Teksten hentede `--fg-1`
  // (#111111), altså sort på mørk. Bjørn: «i det lyse tema skal teksten man
  // skriver i composer være hvid» — og derefter, da valget stod mellem at
  // lyse feltet op eller lade det være mørkt: «lyst felt i lyst tema, som
  // mobilen». Mobilens LIGHT_BASE har hvidt felt, og dette tema er 1:1 med den.
  //
  // Testen fanger BEGGE halvdele: at feltet er lyst, og at teksten ikke er
  // tilsidesat til hvid (som ville gøre den usynlig på det lyse felt).
  it('lyst tema har lyst inputfelt og mørk tekst i det', () => {
    const blok = tokens.match(/:root\[data-theme="light"\]\s*\{([\s\S]*?)\n\}/)?.[1] ?? ''
    expect(blok, 'lyst tema mangler').toBeTruthy()
    const felt = (blok.match(/--field-bg:\s*(#[0-9a-f]{6})/i) ?? [])[1]?.toLowerCase()
    expect(felt, 'lyst tema skal definere --field-bg selv').toBe('#ffffff')
    // Feltet skal være lysere end fladen under det, ellers ser det nedsænket ud.
    const bg0 = (blok.match(/--bg-0:\s*(#[0-9a-f]{6})/i) ?? [])[1]?.toLowerCase() ?? ''
    expect(felt).not.toBe(bg0)
    expect(app).not.toMatch(/data-theme="light"\][^{]*\.composer-input\s*\{[^}]*color:\s*#fff/i)
  })

  // 18/10-2026: fem ruder — miljøfeltet, ændrings-panelet, baggrundsjob,
  // side-opgave og browseren — stod MØRKE i lyst tema. De deler alle
  // `--overlay-bg`, som (ligesom `--field-bg`) kun var defineret i `:root`,
  // så lyst tema arvede #20201f.
  //
  // Vagten spørger ikke om tokenet FINDES — det gør det, i det mørke tema,
  // og derfor gik fejlen igennem `bruger ingen tokens der ikke er defineret`.
  // Den spørger om lyst tema svarer SELV, og om svaret er lyst.
  it('lyst tema har lyse svævende ruder', () => {
    const blok = tokens.match(/:root\[data-theme="light"\]\s*\{([\s\S]*?)\n\}/)?.[1] ?? ''
    expect(blok, 'lyst tema mangler').toBeTruthy()
    const vaerdi = (navn: string) =>
      (blok.match(new RegExp(`${navn}:\\s*(#[0-9a-f]{6})`, 'i')) ?? [])[1]?.toLowerCase() ?? ''
    const overlay = vaerdi('--overlay-bg')
    expect(overlay, 'lyst tema skal definere --overlay-bg selv').toBeTruthy()
    expect(overlay, 'lyst tema arver det mørke temas rude').not.toBe('#20201f')
    const lum = (h: string) => {
      const kanal = (i: number) => {
        const c = parseInt(h.substr(i, 2), 16) / 255
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
      }
      return 0.2126 * kanal(1) + 0.7152 * kanal(3) + 0.0722 * kanal(5)
    }
    expect(lum(overlay), 'ruden er mørk').toBeGreaterThan(0.7)
    expect(vaerdi('--overlay-line'), 'kanten skal også have en lys værdi').toBeTruthy()
    // Skyggerne var hardkodet pr. rude; 30–50 % sort over hvid er en grå halo.
    expect(blok, 'lyst tema skal svare på skyggen selv').toMatch(/--overlay-shadow:/)
    expect(blok, 'lyst tema skal svare på modal-skyggen selv').toMatch(/--modal-shadow:/)
  })

  it('de fire ruder der stadig staar alene henter deres flade fra --overlay-bg', () => {
    // Browseren er flyttet UD af denne gruppe 4/12-2026 (Bjoern: «ingen
    // svaever»): den er nu en sektion i hoejre-kolonnen, som leverer fladen.
    // Vagten kraevede foer --overlay-bg paa den og holdt dermed fast i praecis
    // det der blev fjernet — se testen nedenfor for den nye kontrakt.
    const ruder: Record<string, [string, RegExp]> = {
      miljøfeltet: ['environment-inspector.css', /^\.env-panel \{([\s\S]*?)\}/m],
      baggrundsjob: ['app.css', /^\.jobs-panel \{([\s\S]*?)\n\}/m],
      ændringer: ['app.css', /^\.changes-panel \{([\s\S]*?)\n\}/m],
      'side-opgave': ['side-tasks.css', /^\.sok \{([\s\S]*?)\n\}/m],
    }
    for (const [navn, [fil, moenster]] of Object.entries(ruder)) {
      const regel = læs(fil).match(moenster)?.[1] ?? ''
      expect(regel, `${navn} findes ikke i ${fil}`).toBeTruthy()
      expect(regel.match(/background:\s*var\((--[a-z0-9-]+)/)?.[1], navn).toBe('--overlay-bg')
    }
  })

  it('browseren har ingen egen flade — kolonnen leverer den', () => {
    const regel = læs('app.css').match(/^\.jbrowser \{([\s\S]*?)\n\}/m)?.[1] ?? ''
    expect(regel, 'browseren findes ikke i app.css').toBeTruthy()
    expect(regel, 'browseren maa ikke male sin egen baggrund').toMatch(/background:\s*transparent/)
    expect(regel, 'browseren maa ikke have sin egen kant').toMatch(/border:\s*0/)
  })

  it('det mørke tema er de MÅLTE pixels fra CC, ikke et skøn', () => {
    const blok = tokens.match(/^:root \{([\s\S]*?)\n\}/m)?.[1] ?? ''
    const v = (navn: string) =>
      (blok.match(new RegExp(`${navn}:\\s*(#[0-9a-f]{6})`, 'i')) ?? [])[1]?.toLowerCase() ?? ''
    for (const [navn, forventet] of Object.entries(MAALT_I_CC)) {
      expect(v(navn), `${navn} skal være ${forventet} (målt på hans venstre skærm)`).toBe(forventet)
    }
    expect(v('--bg-0')).not.toBe('#000000')
  })

  // Netop DET han kalder brunt: blå-kanalen under den røde. Første forsøg lå
  // 2-4 point under (#141413, #1e1e1b, #2a2926). Forlægget ligger højst 1 under.
  it('rampen er neutral — ikke brun', () => {
    const blok = tokens.match(/^:root \{([\s\S]*?)\n\}/m)?.[1] ?? ''
    for (const navn of ['--bg-0', '--bg-1', '--bg-2', '--bg-3', '--bg-4', '--line']) {
      const h = (blok.match(new RegExp(`${navn}:\\s*(#[0-9a-f]{6})`, 'i')) ?? [])[1] ?? '#000000'
      const [r, , b] = [1, 3, 5].map((i) => parseInt(h.substr(i, 2), 16)) as [number, number, number]
      expect(r - b, `${navn} (${h}) er ${r - b} point varmere end neutral`).toBeLessThanOrEqual(1)
    }
  })

  // Den egentlige fejl bag «alt har den samme farve»: sidebaren og hovedfladen
  // stod bogstaveligt på samme token. En farvetest alene ville ikke se det —
  // rampen kan være helt rigtig og begge flader stadig hente det samme trin.
  it('sidebar, hovedflade og panel står på HVER sin flade', () => {
    const bg = (vaelger: string) => {
      const regel = app.match(new RegExp(`^\\${vaelger} \\{([\\s\\S]*?)\\n\\}`, 'm'))?.[1] ?? ''
      return regel.match(/background:\s*var\((--[a-z0-9-]+)/)?.[1] ?? ''
    }
    const sidebar = bg('.sidebar')
    const main = bg('.main')
    expect(sidebar, 'sidebaren skal være den mørkeste flade').toBe('--bg-0')
    // 18/10-2026: hovedfladen flyttede fra --bg-1 til --page-bg. I mørkt tema
    // er de samme værdi, men i lyst tema skal den store flade kunne være
    // #FAFAFA mens kortene bliver hvide — se testen nedenfor.
    expect(main, 'hovedfladen skal stå på side-fladen, ikke på kort-farven').toBe('--page-bg')
    expect(sidebar).not.toBe(main)
  })

  // Bjørn 18/10-2026: «det lyse tema er meget hvid … i vores android apk er
  // temaet lidt bedre». Målt i mobil-appens lyse palet: chat-fladen er #FAFAFA,
  // og KUN de svævende flader er #FFFFFF. Desk gjorde det modsatte — #FFFFFF på
  // den største flade og hvide kort ovenpå — så lagdelingen druknede og hele
  // skærmen stod hvid. Tekstfarven er den samme i begge (#111111), så det er
  // fladerne og ikke teksten der gør det.
  it('lyst tema: den store flade er ikke rent hvid, de svævende er', () => {
    const m = tokens.match(/:root\[data-theme="light"\]\s*\{([\s\S]*?)\n\}/)
    const blok = m?.[1] ?? ''
    const side = (blok.match(/--page-bg:\s*(#[0-9a-f]{6})/i) ?? [])[1]?.toLowerCase() ?? ''
    const kort = (blok.match(/--bg-1:\s*(#[0-9a-f]{6})/i) ?? [])[1]?.toLowerCase() ?? ''
    expect(side, 'lyst tema skal definere --page-bg selv').toBeTruthy()
    expect(side, 'side-fladen må ikke være rent hvid — dét er blændingen').not.toBe('#ffffff')
    expect(side, 'side-fladen skal være mobilens bg0, målt').toBe('#fafafa')
    expect(kort, 'kort og svævende flader skal blive hvide').toBe('#ffffff')
    // Og den skal faktisk BRUGES — ellers er det bare en ubrugt variabel.
    for (const vaelger of ['.main', '.composer-wrap', '.statusbar']) {
      const regel = app.match(new RegExp(`^\\${vaelger} \\{([\\s\\S]*?)\\n\\}`, 'm'))?.[1] ?? ''
      expect(regel, `${vaelger} findes ikke`).toBeTruthy()
      expect(regel.match(/background:\s*var\((--[a-z0-9-]+)/)?.[1], vaelger).toBe('--page-bg')
    }
  })

  // Bjørn 16/9-2026: «fade i enden af sessionerne i venstre panel». «…» koster
  // tre tegn af netop den del af titlen der skiller to sessioner ad — og to
  // sessioner der begge hedder «Check system status and connecti…» er ikke til
  // at skelne. Fade'en lader tegnene stå.
  it('sessionstitlen fader i enden i stedet for at ende i «…»', () => {
    // Masken bor paa TITLEN, ikke paa knappen (20/9-2026). Flyttet fordi
    // aktivitets-maerket til hoejre sidder i praecis den zone fade'en rammer:
    // laa masken paa knappen, blev maerket klippet vaek.
    const regel = app.match(/^\.session-titel \{([\s\S]*?)\n\}/m)?.[1] ?? ''
    expect(regel, '.session-titel findes ikke').toBeTruthy()
    expect(regel).not.toContain('text-overflow: ellipsis')
    expect(regel).toMatch(/mask-image:\s*linear-gradient\(to right/)
    // Uden -webkit-praefiks fader den ikke i Electrons Chromium-udgave.
    expect(regel).toContain('-webkit-mask-image')
    // Overflow skal stadig klippes — ellers flyder titlen ud over kanten og
    // fade'en maskerer noget der alligevel ikke var klippet.
    expect(regel).toContain('overflow: hidden')

    // Og knappen maa IKKE baere masken — saa ville aktivitets-maerket forsvinde.
    const knap = app.match(/^\.session-item-label \{([\s\S]*?)\n\}/m)?.[1] ?? ''
    expect(knap, '.session-item-label findes ikke').toBeTruthy()
    expect(knap).not.toContain('mask-image')
  })

  // En menu der svæver over fladen i FLADENS egen farve har intet at løfte sig
  // fra — kun skyggen siger at den ligger ovenpå. Målt i CC: popups ligger på
  // #20201F med en lysere kant #363635.
  //
  // Bemærk hvad denne test IKKE kræver: at ALLE kort skiller sig ud. 18 kort i
  // app.css står i hovedfladens farve, og jeg var på vej til at «rette» dem
  // alle — indtil målingen viste at CC's eget «Edited 2 files»-kort står i
  // NØJAGTIG samme #151515 som chatten bag det. Inline-kort flugter med vilje;
  // det er kun de svævende der skal løfte sig.
  it('svævende menuer og dialoger løfter sig fra fladen', () => {
    for (const vaelger of ['.file-context-menu', '.connector-menu', '.mention-liste', '.pv-bekraeft']) {
      const regel = app.match(new RegExp(`\\${vaelger} \\{([\\s\\S]*?)\\n\\}`))?.[1] ?? ''
      expect(regel, `${vaelger} findes ikke`).toBeTruthy()
      const bg = regel.match(/background:\s*var\((--[a-z0-9-]+)/)?.[1]
      expect(bg, `${vaelger} svæver i hovedfladens egen farve`).toBe('--overlay-bg')
    }
  })

  // Miljoe-feltet flyttede til sin egen fil i samme uge som farven blev maalt.
  // Sammenfletningen ville have rullet farven tilbage i stilhed: den ene gren
  // SLETTEDE reglen i app.css, den anden RETTEDE den samme regel. Git kalder
  // det en konflikt ét sted og loeser det tavst det andet. Derfor maales
  // farven dér hvor reglen bor nu.
  it('miljø-feltet har panelfarven, uanset hvilken fil reglen bor i', () => {
    const miljø = læs('environment-inspector.css')
    const regel = miljø.match(/^\.env-panel \{([\s\S]*?)\}/m)?.[1] ?? ''
    expect(regel, '.env-panel findes ikke i environment-inspector.css').toBeTruthy()
    expect(regel.match(/background:\s*var\((--[a-z0-9-]+)/)?.[1]).toBe('--overlay-bg')
  })

  // Et kort der har samme farve som sin rude er usynligt. I CC er der to trin
  // mellem dem (#20201F → #252524) — det er sådan jobs-kortene træder frem.
  // 3/10-2026: panelet flyttede fra --bg-2 til --overlay-bg (Bjørn: sticky-
  // notens grå skal hele stakken have), så det øverste trin er nu #20201F.
  it('kort ligger over deres panel, ikke i det', () => {
    const kort = app.match(/^\.jobs-kort \{([\s\S]*?)\n\}/m)?.[1] ?? ''
    const panel = app.match(/^\.jobs-panel \{([\s\S]*?)\n\}/m)?.[1] ?? ''
    expect(kort.match(/background:\s*var\((--[a-z0-9-]+)/)?.[1]).toBe('--bg-3')
    expect(panel.match(/background:\s*var\((--[a-z0-9-]+)/)?.[1]).toBe('--overlay-bg')
  })

  it('holder tekst og accent læsbare i mørkt tema', () => {
    const blok = tokens.match(/^:root \{([\s\S]*?)\n\}/m)?.[1] ?? ''
    const v = (navn: string) => (blok.match(new RegExp(`${navn}:\\s*(#[0-9a-f]{6})`, 'i')) ?? [])[1] ?? '#000000'
    const lum = (h: string) =>
      [1, 3, 5].map((i) => parseInt(h.substr(i, 2), 16) / 255)
        .map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4))
        .reduce((a, c, i) => a + [0.2126, 0.7152, 0.0722][i]! * c, 0)
    const kontrast = (a: string, b: string) => {
      const par = [lum(a), lum(b)].sort((p, q) => q - p)
      return ((par[0] ?? 0) + 0.05) / ((par[1] ?? 0) + 0.05)
    }
    const panel = v('--bg-1')
    // `--accent` er FLADE-farven og maa gerne vaere maettet; `--accent-text` er
    // den der skal kunne laeses. Netop den forskel er grunden til at de er to.
    for (const navn of ['--fg-1', '--fg-2', '--fg-3', '--accent-text', '--error-fg', '--warn-fg', '--ok']) {
      const forhold = kontrast(v(navn), panel)
      expect(forhold, `${navn} mod ${panel} gav ${forhold.toFixed(2)}:1`).toBeGreaterThanOrEqual(4.5)
    }
  })

  // Lyst tema arvede før de mørke semantiske farver fra :root — gul #ffd166
  // på hvid gav 1,44:1. Kontrast er målbar, så den måles.
  it('holder de semantiske farver læsbare i lyst tema', () => {
    const m = tokens.match(/:root\[data-theme="light"\]\s*\{([\s\S]*?)\n\}/)
    expect(m).toBeTruthy()
    const blok = m?.[1] ?? ''
    const vaerdi = (navn: string) => {
      const t = blok.match(new RegExp(`${navn}:\\s*(#[0-9a-f]{6})`, 'i'))
      expect(t, `${navn} mangler i lyst tema`).toBeTruthy()
      return t?.[1] ?? '#000000'
    }
    const lum = (h: string) =>
      [1, 3, 5]
        .map((i) => parseInt(h.substr(i, 2), 16) / 255)
        .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
        .reduce((a, c, i) => a + [0.2126, 0.7152, 0.0722][i]! * c, 0)
    const kontrast = (a: string, b: string) => {
      const par = [lum(a), lum(b)].sort((p, q) => q - p)
      return ((par[0] ?? 0) + 0.05) / ((par[1] ?? 0) + 0.05)
    }
    const grund = vaerdi('--bg-0')
    for (const navn of ['--ok', '--error-fg', '--warn-fg']) {
      const forhold = kontrast(vaerdi(navn), grund)
      expect(forhold, `${navn} mod ${grund} gav ${forhold.toFixed(2)}:1`).toBeGreaterThanOrEqual(4.5)
    }
  })
})

/**
 * Klassenavne må ikke deles af to komponenter.
 *
 * `.central-badge` blev brugt af BÅDE status-mærket i headeren og en tælle-pille
 * inde i Central-panelet. Panelets regel stod ~1350 linjer senere i filen og
 * vandt derfor: headerens mærke stod som en fyldt accent-farvet pille med hvid
 * tekst uanset hvad dens egne regler sagde. Det lignede et designvalg.
 *
 * Testen er bevidst smal — den vogter de navne der ER stødt sammen, ikke alle
 * tænkelige. En regel der larmer om alt bliver slået fra.
 */
describe('klassenavne uden sammenfald', () => {
  const css = readFileSync(join(__dirname, 'app.css'), 'utf-8')

  it('.central-badge tilhører kun header-mærket', () => {
    // Base-reglen må kun stå ét sted. Flere `.central-badge {` betyder at en
    // anden komponent har taget navnet igen.
    const baser = css.match(/^\.central-badge \{/gm) || []
    expect(baser.length).toBe(1)
  })

  it('tælle-pillen har sit eget navn', () => {
    expect(css).toContain('.central-count-badge')
  })
})

/**
 * Fade'en i bunden af Kilder og Tool-kald må KUN sidde når listen er klippet.
 * Sad den altid, ville den sidste række i en komplet liste være dæmpet uden
 * grund — og så betyder fade'en ikke længere «her er mere».
 */
describe('miljø-feltets klippede lister', () => {
  const miljø = readFileSync(join(__dirname, 'environment-inspector.css'), 'utf8')

  it('masken hænger på er-klippet, ikke på listen selv', () => {
    expect(miljø).toMatch(/\.env-rows\.er-klippet[^{]*\{[^}]*mask-image/)
    // .env-rows uden modifier må ikke have en maske.
    const bar = miljø.match(/^\.env-rows \{([^}]*)\}/m)?.[1] ?? ''
    expect(bar).not.toContain('mask-image')
  })

  it('fader NEDAD — en vandret fade hører til titler, ikke til lister', () => {
    expect(miljø).toMatch(/\.env-rows\.er-klippet[\s\S]{0,200}linear-gradient\(to bottom/)
  })
})

/**
 * Titelbjælken har sin egen linje (Bjørn 16/9-2026). To ting skal holde
 * sammen, ellers ligger knapperne oven i appens header igen:
 * bjælken er 34 px høj, og .window starter 34 px nede.
 */
describe('vinduets egen titelbjælke', () => {
  const bjaelke = app.match(/body\.egen-ramme \.vinduesbjaelke \{([\s\S]*?)\n\}/)?.[1] ?? ''
  const hoved = app.match(/body\.egen-ramme \.main \{([^}]*)\}/)?.[1] ?? ''
  const vindue = app.match(/body\.egen-ramme \.window \{([^}]*)\}/)?.[1] ?? ''

  it('bjælken er altid der — også uden skallen', () => {
    // Uden OS-ramme er den den eneste måde at flytte vinduet på. Den må ikke
    // være betinget af at en bestemt flade er tegnet.
    expect(bjaelke, 'bjælken mangler').toBeTruthy()
    expect(bjaelke).toContain('-webkit-app-region: drag')
    expect(bjaelke).toContain('display: block')
  })

  it('sidebaren går HELT op — bjælken starter hvor den slutter', () => {
    // Bjørn 16/9-2026: «venstre panel skal gå helt op». Før lå bjælken henover
    // hele bredden, og sidebaren begyndte 34 px nede.
    expect(bjaelke).toContain('left: var(--sidebar-bredde)')
    expect(vindue).toContain('height: 100vh')
    expect(vindue).toContain('margin-top: 0')
  })

  it('uden skallen dækker bjælken hele bredden', () => {
    // På setup- og fejlskærmen findes sidebaren ikke. Lod vi bjælken starte
    // 260 px inde, kunne de første 260 px ikke trækkes — og så sidder et
    // vindue uden OS-ramme fast.
    const uden = app.match(/body\.egen-ramme:not\(:has\(\.window\)\) \.vinduesbjaelke \{([^}]*)\}/)?.[1] ?? ''
    expect(uden, 'reglen for skærme uden skal mangler').toBeTruthy()
    expect(uden).toContain('left: 0')
  })

  it('hovedfladen starter PRÆCIS under bjælken', () => {
    const hoejde = bjaelke.match(/height:\s*(\d+)px/)?.[1]
    expect(hoejde, 'bjælken har ingen højde').toBeTruthy()
    expect(hoved).toContain(`padding-top: ${hoejde}px`)
  })

  it('bredden står ÉT sted — bjælken er søskende til .window', () => {
    // Custom properties arver nedad, ikke sidelæns. Defineret på .window ville
    // variablen aldrig nå bjælken; den ville falde tavst tilbage på en
    // fallback, og de to tal kunne komme i utakt uden at nogen så det.
    expect(tokens).toMatch(/--sidebar-bredde:\s*\d+px/)
    const vindueRegel = app.match(/^\.window \{([^}]*)\}/m)?.[1] ?? ''
    expect(vindueRegel).toContain('var(--sidebar-bredde)')
    expect(vindueRegel).not.toMatch(/--sidebar-bredde:/)
  })

  it('samtalen gør plads til skinnen — headeren står stille', () => {
    // Bjørn 3/10-2026: «når de åbner flytter de ikonerne i header til venstre,
    // det skal de ikk.. det skal være som når miljø panelet er åben». Headeren
    // er en titellinje over stakken og skal ikke rykke sig. Fladerne nedenfor
    // skal STADIG gøre plads — uden dem lå skinnen oven på samtalen
    // («Redigerede 2 filer»-kortet blev klippet midt over af jobs-ruden).
    // Find den regel der FAKTISK gør plads — ikke en kommentar der nævner
    // klassen. Uden det matchede regexen kommentaren lige over reglen.
    // Kommentarerne fjernes FØRST: regexen kan ikke skelne en selektor fra en
    // kommentar der nævner klassen — den fælde stod her selv, for kommentaren
    // ovenfor nævner .chatview-head netop for at forklare hvorfor den IKKE er
    // med i reglen.
    // 4/12-2026: Pladsen til panelerne laves nu via ægte flex-layout i
    // `.desk-workspace-body` (`.desk-conversation-col` + `.desk-dock`), ikke via
    // lokale `padding-right`-offsets. Headeren står over `.desk-workspace-body`
    // og rykker sig aldrig.
    const deskPanels = læs('desk-panels.css').replace(/\/\*[\s\S]*?\*\//g, '')
    expect(deskPanels).toMatch(/\.desk-workspace-body\s*\{[^}]*display:\s*flex/)
    expect(deskPanels).toMatch(/\.desk-conversation-col\s*\{[^}]*flex:\s*1 1 0/)
    expect(deskPanels).toMatch(/\.code-right-stack\.desk-dock\s*\{[^}]*position:\s*relative/)
    const udenKommentar = app.replace(/\/\*[\s\S]*?\*\//g, '')
    expect(udenKommentar, 'gamle padding-right-offsets på .har-skinne skal være væk').not.toMatch(/\.har-skinne[^}]*padding-right:\s*calc\(var\(--skinne-bredde\)/)
    expect(deskPanels, 'headeren skal IKKE gøre plads — så rykker ikonerne sig').not.toMatch(/\.har-skinne[^}]*\.chatview-head/)
  })

  it('headeren ER titellinjen — pladsen til knapperne regnes ÉT sted', () => {
    // 16/9: knapperne fik deres egen linje over headeren. 19/9 (Jarvis' maaling
    // af CC Desktop 2.110.0, Bjoern: «byg den som cc desktop»): header og
    // knapper paa SAMME linje. Den gamle fejl var 152 px skrevet i headeren
    // som en usynlig aftale med knappernes stoerrelse. Nu regnes pladsen af
    // de samme variabler knapperne selv bruger.
    // Alle regler med præcis den selektor — der er to (træk + plads).
    const head = [...app.matchAll(/body\.egen-ramme \.chatview-head \{([^}]*)\}/g)].map((m) => m[1]).join(' ')
    expect(head).toContain('padding-right: var(--vk-plads)')
    expect(app).toMatch(/--vk-plads:\s*calc\(3 \* var\(--vk-str\) \+ 2 \* var\(--vk-mellemrum\) \+ var\(--vk-hoejre\)/)
    const knapper = app.match(/^\.vinduesknapper \{([^}]*)\}/m)?.[1] ?? ''
    expect(knapper).toContain('right: var(--vk-hoejre)')
    expect(knapper).toContain('gap: var(--vk-mellemrum)')
  })

  it('CC-maalene: 24 px cirkler, 13 px imellem, 10 px til kanten', () => {
    expect(app).toMatch(/--vk-str:\s*24px/)
    expect(app).toMatch(/--vk-mellemrum:\s*13px/)
    expect(app).toMatch(/--vk-hoejre:\s*10px/)
    const knap = app.match(/^\.vinduesknapper button \{([^}]*)\}/m)?.[1] ?? ''
    // Cirklen er en FORM, ikke et trin i skalaen: 50 % uanset knappens
    // stoerrelse. Den skal derfor laese `--radius-cirkel` — en hardkodet
    // px-vaerdi ville goere knappen firkantet, og et skala-trin (fx 12px)
    // ville goere den til en pille. Kravet er strammet 9/11-2026: foer stod
    // der `50%` som literal, saa en fremtidig px-vaerdi slap igennem.
    expect(knap).toContain('border-radius: var(--radius-cirkel)')
  })

  it('headeren gør IKKE plads til skinnen — kun til vinduesknapperne', () => {
    // 3/10-2026: undtagelsen der gav headeren skinnens bredde er fjernet, så
    // ikonerne står stille når en rude åbner. Vinduesknapperne beholder deres
    // plads gennem den almindelige egen-ramme-regel.
    expect(app).not.toMatch(/body\.egen-ramme \.har-skinne \.chatview-head \{/)
    const head = [...app.matchAll(/body\.egen-ramme \.chatview-head \{([^}]*)\}/g)].map((m) => m[1]).join(' ')
    expect(head).toContain('padding-right: var(--vk-plads)')
  })

  it('en flade med header har ingen ekstra bjaelke og intet skub', () => {
    expect(app).toMatch(/body\.egen-ramme:has\(\.main \.chatview-head\) \.vinduesbjaelke \{ display: none; \}/)
    expect(app).toMatch(/body\.egen-ramme \.main:has\(\.chatview-head\) \{ padding-top: 0; \}/)
  })
})

/**
 * Tekst OVENPÅ accent-fladen.
 *
 * Accenten skiftede fra ler-orange til teal 16/9-2026. Tre regler satte
 * `color: #fff` på en accent-flade. Det gik an på den mørke orange (4,0:1 —
 * stadig lavt); på teal #3FC7B4 er hvid 2,1:1 og reelt ulæselig.
 *
 * Kontrasten mod accenten kan ikke måles ud fra tokens alene, for `#fff` er
 * en literal i app.css. Derfor måles REGLEN: en accent-flade må ikke bære lys
 * tekst. Accenten er lys — teksten på den skal være mørk.
 */
describe('tekst på accent-flader', () => {
  const regler = [...app.matchAll(/([^{}]+)\{([^{}]*background:\s*var\(--accent\)[^{}]*)\}/g)]

  it('findes overhovedet nogle accent-flader at måle', () => {
    expect(regler.length).toBeGreaterThan(0)
  })

  it('ingen accent-flade bærer lys tekst', () => {
    const lyse = /color:\s*(#fff\b|#ffffff\b|white\b|var\(--fg-0\)|var\(--fg-1\))/i
    const syndere = regler
      .filter(([, , krop]) => lyse.test(krop!))
      .map(([, vaelger]) => vaelger!.trim().split('\n').pop()!.trim())
    expect(syndere, 'lys tekst på lys accent er ulæselig').toEqual([])
  })
})

/**
 * Højre skinne: hvem strækkes, og hvem gør ikke?
 *
 * Jobs og Ændringer er lister der vokser — de skal dele højden. Miljø-feltet
 * er en oversigt på få rækker; strakt ud over en hel skærm ville det være en
 * halv meter luft under fem linjer tekst (Bjørn 16/9-2026).
 */
describe('højre skinne', () => {
  const stak = app.match(/\.code-right-stack \{([^}]*)\}/)?.[1] ?? ''
  const boern = app.match(/\.code-right-stack > \* \{([^}]*)\}/)?.[1] ?? ''
  const miljoe = læs('environment-inspector.css').match(/\.code-right-stack > \.env-panel \{([^}]*)\}/)?.[1] ?? ''

  it('skinnen går fra top til bund', () => {
    expect(stak).toContain('bottom:')
    // top: 0, ikke 34. Beholderen starter allerede under titelbjælken; 34 px
    // oveni skød ruderne ned i headerens underkant (Bjørn 16/9-2026:
    // «baggrundjob og changes paneler skal gå længere op»).
    expect(stak).toMatch(/top:\s*0(;|\s)/)
  })

  it('ruderne deler højden LIGELIGT — ikke efter indhold', () => {
    // flex: 1 1 auto ville lade ruden med flest job tage det hele og den
    // anden blive en stribe.
    expect(boern).toMatch(/flex:\s*1 1 0/)
  })

  it('miljø-feltet strækkes IKKE', () => {
    expect(miljoe, 'undtagelsen for miljø-feltet mangler').toBeTruthy()
    expect(miljoe).toMatch(/flex:\s*0 0 auto/)
  })

  it('miljø-feltet ligger UNDER headeren, ikke oven i den', () => {
    // Målt 16/9-2026: headeren fylder 34-76 px og skinnen starter ved 68, så
    // feltet lå oven i dens sidste 8 px. Uden en top-margen havner det dér
    // igen, næste gang nogen flytter skinnen.
    const m = Number(miljoe.match(/margin-top:\s*(\d+)px/)?.[1] ?? 0)
    expect(m, 'for lidt til at rydde headeren').toBeGreaterThanOrEqual(8)
  })

  it('miljø-feltet er smallere end skinnen — og flugter til højre', () => {
    const bredde = Number(miljoe.match(/width:\s*(\d+)px/)?.[1] ?? 0)
    expect(bredde, 'miljø-feltet har ingen egen bredde').toBeGreaterThan(0)
    expect(bredde).toBeLessThan(360)          // skinnens bredde
    expect(miljoe).toContain('align-self: flex-end')
  })
})

/**
 * DØDE SELEKTORER i skinne-reglen.
 *
 * Tre gange 16/9-2026 skrev jeg en regel mod en klasse ingen komponent
 * bruger: `.codeview-head` (Code-visningen bruger .chatview-head) og
 * `.composer-wrap` (begge views bruger .composer-area). Den sidste var den
 * Bjørn så: «chatview rykker sig men composer gør ikke».
 *
 * En regel der peger på ingenting ser rigtig ud i en diff, består enhver
 * test der læser CSS'en, og gør intet på skærmen. Derfor måles klasserne
 * mod det der faktisk RENDERES.
 */
describe('skinne-reglen rammer klasser der findes', () => {
  const kilder = (() => {
    const ud: string[] = []
    const gaa = (mappe: string) => {
      for (const navn of readdirSync(mappe)) {
        const sti = join(mappe, navn)
        if (statSync(sti).isDirectory()) gaa(sti)
        else if (/\.tsx?$/.test(navn) && !/\.test\./.test(navn)) ud.push(readFileSync(sti, 'utf8'))
      }
    }
    gaa(join(__dirname, '..'))
    return ud.join('\n')
  })()

  it('hver klasse i det integrerede dock-layout bruges af en komponent', () => {
    const deskPanels = læs('desk-panels.css')
    for (const k of ['desk-workspace-body', 'desk-conversation-col', 'desk-dock', 'desk-env-col', 'desk-tools-col']) {
      expect(deskPanels, `${k} mangler i desk-panels.css`).toContain(`.${k}`)
      expect(kilder.includes(k), `${k} bruges ikke af nogen komponent`).toBe(true)
    }
  })
})

/**
 * Skinnen må ikke fange klik hvor den er tom.
 *
 * Den er en beholder i FULD HØJDE, også når den kun indeholder miljø-feltet
 * på få rækker. Et element uden baggrund modtager stadig museklik, så hele
 * højre kolonne var død: header-ikonerne kunne ikke trykkes, og det så ud som
 * om appen var gået i stå (Bjørn 16/9-2026: «nu kan jeg slet ikk trykke på
 * nogen af ikonerne … det er miljø feltet der skaber problemer»).
 *
 * HVAD DENNE TEST KAN OG IKKE KAN: den læser CSS'en. Den kan se at reglen er
 * væk, men den kan ikke se om noget ANDET lægger sig oven på headeren — det
 * kræver layout, og jsdom regner ikke layout. Den del blev målt i browseren
 * med elementFromPoint.
 */
describe('skinnen fanger ikke klik hvor den er tom', () => {
  const stak = app.match(/\.code-right-stack \{([^}]*)\}/)?.[1] ?? ''
  const boern = app.match(/\.code-right-stack > \* \{([^}]*)\}/)?.[1] ?? ''

  it('selve skinnen er klik-gennemsigtig', () => {
    expect(stak).toMatch(/pointer-events:\s*none/)
  })

  it('men ruderne i den tager imod', () => {
    // Uden denne ville rettelsen gøre panelerne ubrugelige i stedet for
    // headeren — samme fejl, flyttet et skridt.
    expect(boern).toMatch(/pointer-events:\s*auto/)
  })
})

describe('animationer under streaming maler ikke hele samtalen (19/9-2026)', () => {
  it('dot-wave animerer kun opacity — ikke box-shadow', () => {
    const kf = app.match(/@keyframes dot-wave \{([\s\S]*?)\n\}/)?.[1] ?? ''
    expect(kf).toContain('opacity')
    expect(kf).not.toMatch(/box-shadow|background|width|height|filter/)
  })
  it('shimmer har sit eget lag, og kører DSH-rytmen', () => {
    // 2,25 s var Claude Desktops tal, målt 1:1. Bjørn valgte DSH's rytme
    // 30/9-2026 — «jeg vil gerne have der shimmer» — så pinnen flytter med
    // vilje, ikke ved drift: 300 ms opstart, 1 s sweep, 500 ms hvile.
    const r = app.match(/^\.shimmer \{([^}]*)\}/m)?.[1] ?? ''
    expect(r).toContain('will-change: transform')
    expect(r).toContain('contain: paint')
    expect(r).toContain('shimmer-sweep 1.5s linear infinite 300ms')
    // 15° fra lodret. Båndene står vinkelret på gradientens retning, så
    // 90deg er lodret og 105deg er de 15°.
    expect(r).toMatch(/linear-gradient\(105deg/)
  })
})

describe('headerens menuer ligger over højre-ruderne (19/9-2026)', () => {
  it('z-index over Miljø-stakken (50) og sideopgave-kortet (30)', async () => {
    const fs = await import('node:fs'); const path = await import('node:path')
    const css = fs.readFileSync(path.resolve(__dirname, 'transcript-ydelse.css'), 'utf8')
    const z = Number(css.match(/\.chatview-head \.mode-dd-menu \{ z-index: (\d+); \}/)?.[1] ?? 0)
    const stak = Number(app.match(/\.code-right-stack \{[\s\S]*?z-index: (\d+);/)?.[1] ?? 999)
    expect(z).toBeGreaterThan(stak)
    expect(z).toBeGreaterThan(30)
  })
})

/**
 * Diff-tallene i runde-linjerne (3/10-2026).
 *
 * Bjørn: «diff +/- plus tal skal være større det er meget småt og så kraftigere
 * grøn/rød farve altså i runde linjerne».
 *
 * To ting gjorde dem svage, og de skal måles hver for sig:
 *   1. `opacity: .82` på `.rv-diffstat` vaskede farven ud uanset hvilken
 *      grøn/rød der blev sat — den sad på FORÆLDREN.
 *   2. Farven kom fra `--ok`/`--error-fg`, som er dæmpede.
 *
 * Testen låser at farven sættes på BØRNENE og ikke på forælderen. Sætter man
 * `color` på `.rv-diffstat` selv, overskriver den ikke børnenes — og så ser
 * reglen rigtig ud i en diff og gør ingenting på skærmen.
 */
describe('diff-tal i runde-linjerne er store og kraftigt farvede (3/10-2026)', () => {
  const rv = læs('raekkevisning.css')
  const regel = rv.match(/\.raekkevisning \.rv-diffstat \{([^}]*)\}/)?.[1] ?? ''

  it('findes overhovedet', () => {
    expect(regel, '.rv-diffstat-reglen blev ikke fundet').toBeTruthy()
  })

  it('tallene er større end de 12px de var', () => {
    const px = Number(regel.match(/font-size:\s*([\d.]+)px/)?.[1] ?? 0)
    expect(px, `font-size er ${px}px`).toBeGreaterThanOrEqual(13)
  })

  it('opaciteten vasker ikke farven ud', () => {
    expect(regel).toMatch(/opacity:\s*1\b/)
    expect(regel).not.toMatch(/opacity:\s*\.8/)
  })

  it('grøn og rød sættes på BØRNENE — ikke på forælderen', () => {
    expect(rv).toMatch(/\.raekkevisning \.rv-diffstat \.git-add \{ color: var\(--rv-tilf\)/)
    expect(rv).toMatch(/\.raekkevisning \.rv-diffstat \.git-del \{ color: var\(--rv-fjern\)/)
    // En color på forælderen ville ikke slå børnenes, og så stod der to steder
    // der bestemte. Den må ikke snige sig ind.
    expect(regel).not.toMatch(/^\s*color:/m)
  })

  it('farverne bor ét sted og er defineret i BEGGE temaer (4/10-2026)', () => {
    // 4/10: `--rv-tilf`/`--rv-fjern` blev ALIASER, så miljø-feltet og
    // «Redigerede N filer» kan læse samme grønne/røde (Bjørn). Værdien skal
    // derfor findes som hex i tokens.css — i begge temaer — og aliaset skal
    // pege derhen. Stod hex'en tilbage her, kunne de to drive fra hinanden.
    const moerk = rv.match(/\.raekkevisning \{([\s\S]*?)\n\}/)?.[1] ?? ''
    const lys = rv.match(/:root\[data-theme='light'\] \.raekkevisning,[\s\S]*?\{([\s\S]*?)\n\}/)?.[1] ?? ''
    for (const [navn, blok] of [['mørkt', moerk], ['lyst', lys]] as const) {
      expect(blok, `${navn} tema-blok mangler`).toBeTruthy()
      expect(blok, `--rv-tilf mangler i ${navn} tema`).toMatch(/--rv-tilf:\s*var\(--diff-add\)/)
      expect(blok, `--rv-fjern mangler i ${navn} tema`).toMatch(/--rv-fjern:\s*var\(--diff-del\)/)
    }
    const tokens = læs('tokens.css')
    for (const v of ['--diff-add', '--diff-del']) {
      const antal = [...tokens.matchAll(new RegExp(`^\\s*${v}:\\s*#[0-9a-f]{6}`, 'gmi'))].length
      expect(antal, `${v} skal være en hex-værdi i mindst to temaer`).toBeGreaterThanOrEqual(2)
    }
  })

  // 3/10 blev overstyringen scopet, så miljø-panelet beholdt de dæmpede
  // `--ok`/`--error-fg`. 4/10-2026 vendte Bjørn det: «diff visning i miljø
  // feltet skal have samme rød og græn som i rundelinjerne». Nu skal BEGGE
  // læse samme token — det er præcis det vagten holder fast, så de ikke
  // glider fra hinanden igen ved en senere rettelse.
  it('miljø-panelet og runde-linjerne deler farven (4/10-2026)', () => {
    expect(rv).not.toMatch(/^\.git-add/m)
    expect(læs('environment-inspector.css')).toMatch(/\.git-add \{ color: var\(--diff-add\)/)
    expect(læs('environment-inspector.css')).toMatch(/\.git-del \{ color: var\(--diff-del\)/)
  })

  it('alle fire visninger læser den samme grønne og røde (4/10-2026)', () => {
    // Bjørn pegede på tre steder (miljø-feltet, «Redigerede N filer», chatten)
    // og DiffView er det fjerde der tegner en diff. Alle fire skal læse
    // `--diff-add`/`--diff-del`: de ses aldrig side om side, så en der sakker
    // bagud bliver først synlig når nogen kigger efter.
    const cssApp = læs('app.css')
    const miljø = læs('environment-inspector.css')
    expect(cssApp, 'DiffView-tallet').toMatch(/\.diffview-add \{ color: var\(--diff-add\)/)
    expect(cssApp, 'DiffView-tallet').toMatch(/\.diffview-del \{ color: var\(--diff-del\)/)
    expect(cssApp, 'diff-linjens baggrund').toMatch(/\.diffline-add \{ background: color-mix\(in srgb, var\(--diff-add\)/)
    expect(cssApp, 'diff-linjens baggrund').toMatch(/\.diffline-del \{ background: color-mix\(in srgb, var\(--diff-del\)/)
    expect(miljø).toMatch(/\.git-add \{ color: var\(--diff-add\)/)
    expect(miljø).toMatch(/\.git-del \{ color: var\(--diff-del\)/)
    expect(rv).toMatch(/--rv-tilf:\s*var\(--diff-add\)/)
    expect(rv).toMatch(/--rv-fjern:\s*var\(--diff-del\)/)
  })
})

describe('railens streger — hvile, hover og den nederste (4/10-2026)', () => {
  // VÆRNET ER VENDT, og det er med vilje.
  //
  // 3/10-2026 lød beslutningen: «den nederste pind er den der er igang — kan du
  // lave den lidt længere end de andre over?» Dengang var den aktive markør en
  // teal streg på 17px, og værnet målte at den nederste var mindst 8px bredere
  // end DEN. Forskellen var pointen: i hvile skulle man kunne se hvor samtalen
  // sluttede.
  //
  // 4/10-2026 sendte Bjørn fem skærmbilleder og sagde «1:1». Designet vendte:
  // den aktive markør er ikke længere teal og ikke længere lang — den er hvid
  // og 13px som de andre, og skiller sig ud ved LYS. Den nederste er 18px:
  // længere end en almindelig (13), kortere end hover (26), så den ikke
  // konkurrerer med den markering der følger musen. Målt mod den AKTIVE giver
  // den gamle sætning ingen mening længere — den ville kræve at den nederste
  // var bredere end noget der ikke er bredt.
  //
  // Værnet måler derfor de tre ting der stadig gælder: man skal kunne SE den i
  // hvile, den må ikke forveksles med hover, og den må ikke kunne flytte sig.
  const af = (re: RegExp) => Number(rail.match(re)?.[1] ?? 0)
  const sidste = af(/^\.msg-rail-row\.er-sidste \.msg-rail-dash \{[^}]*width:\s*([\d.]+)px/m)
  const hover = af(/^\.msg-rail-row:hover \.msg-rail-dash,[^}]*width:\s*([\d.]+)px/m)
  const almindelig = af(/^\.msg-rail-dash \{[^}]*width:\s*([\d.]+)px/m)
  const sidsteHover = af(/^\.msg-rail-row\.er-sidste:hover \.msg-rail-dash,[^}]*width:\s*([\d.]+)px/m)

  it('reglerne findes', () => {
    expect(sidste, 'er-sidste-reglen mangler i message-rail.css').toBeGreaterThan(0)
    expect(hover, 'hover-reglen mangler i message-rail.css').toBeGreaterThan(0)
    expect(almindelig, 'den almindelige streg mangler i message-rail.css').toBeGreaterThan(0)
  })

  it('bruger hele chatfladens højde uden den gamle cirka 14-rækkers grænse', () => {
    const panel = rail.match(/\.msg-rail-panel\s*\{([^}]*)\}/)?.[1] ?? ''
    const række = rail.match(/\.msg-rail-row\s*\{([^}]*)\}/)?.[1] ?? ''
    expect(panel).toMatch(/max-height:\s*calc\(100vh - 200px\)/)
    expect(panel).not.toMatch(/240px/)
    expect(række).toMatch(/min-height:\s*8px/)
    expect(række).not.toMatch(/flex:\s*0 0 16px/)
  })

  it('har én indlæst rail-stil som sandhedskilde', () => {
    const appTsx = readFileSync(join(__dirname, '../App.tsx'), 'utf8')
    expect(appTsx).toContain("import './styles/message-rail.css'")
    expect(app).not.toMatch(/^\.msg-rail(?:-|\s|\{)/m)
  })

  it('den nederste er længere end en almindelig streg — den skal ses i hvile', () => {
    expect(sidste).toBeGreaterThan(almindelig)
  })

  it('men kortere end hover-markeringen — de to må ikke forveksles', () => {
    expect(hover, 'hover-reglen skal være den længste').toBeGreaterThan(sidste)
  })

  it('og den nederste VOKSER ikke når musen er over den', () => {
    // Bjørn 4/10-2026: «den nederste grønne streg skal ikke kunne flytte sig».
    // Den stod på 26px = samme mål som hover, så man kunne ikke se forskel.
    expect(sidsteHover, 'er-sidste:hover-override mangler').toBe(sidste)
  })
})

/**
 * Bevaegelsen skal blive i tokens.
 *
 * Maalt 9/11-2026: 58 transition-regler bar 12 forskellige varigheder og 9
 * kurver — .13s og .15s laa ved siden af hinanden i samme fil uden at betyde
 * noget bestemt. De blev migreret til fem varigheder og fire kurver. Uden en
 * vagt her driver de tilbage: den naeste der skriver `transition: .15s ease`
 * maerker ingen fejl, og om tre maaneder er der tolv tal igen.
 */
describe('bevaegelses-tokens', () => {
  const FILER = (() => {
    const ud: string[] = []
    const gaa = (d: string) => {
      for (const n of readdirSync(d)) {
        const p = join(d, n)
        if (statSync(p).isDirectory()) gaa(p)
        else if (n.endsWith('.css') && n !== 'tokens.css') ud.push(p)
      }
    }
    gaa(__dirname)
    gaa(join(__dirname, '..'))
    return [...new Set(ud)]
  })()

  it('definerer fem varigheder og fire kurver', () => {
    for (const t of ['--dur-snap', '--dur-fast', '--dur-base', '--dur-sheet', '--dur-slow'])
      expect(tokens, `${t} mangler`).toMatch(new RegExp(`${t}:\\s*\\d+ms`))
    for (const t of ['--ease-out', '--ease-snap', '--ease-soft', '--ease-overshoot'])
      expect(tokens, `${t} mangler`).toMatch(new RegExp(`${t}:\\s*cubic-bezier\\(`))
  })

  it('ingen transition maa baere en hardkodet varighed eller kurve', () => {
    const synder: string[] = []
    for (const f of FILER) {
      const css = readFileSync(f, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
      for (const m of css.matchAll(/transition:\s*([^;}]+)/g)) {
        const b = (m[1] ?? '').trim()
        const hvor = f.slice(f.indexOf('src/'))
        if (/(?<![\w.])[\d.]+m?s(?![\w])/.test(b)) synder.push(`${hvor}: varighed i «${b}»`)
        if (/cubic-bezier\(/.test(b)) synder.push(`${hvor}: kurve-literal i «${b}»`)
        if (/(?<![-\w])ease(-in-out|-out|-in)?(?![-\w])/.test(b)) synder.push(`${hvor}: ease-noegleord i «${b}»`)
      }
    }
    expect(synder).toEqual([])
  })

  it('definerer fem radius-trin og to former', () => {
    for (const t of ['--radius-xs', '--radius-sm', '--radius-md', '--radius-lg', '--radius-xl'])
      expect(tokens, `${t} mangler`).toMatch(new RegExp(`${t}:\\s*\\d+px`))
    // Formerne er ikke trin: pillen er uendeligt rund, cirklen er 50 %.
    expect(tokens).toMatch(/--radius-pill:\s*999px/)
    expect(tokens).toMatch(/--radius-cirkel:\s*50%/)
  })

  // Uden denne vagt driver de 453 migrerede regler tilbage til spredte tal,
  // praecis som varighederne gjorde foer 9/11-2026. Undtagelsen er 1px: den
  // bruges paa en 2x2 px prik, hvor intet trin i skalaen giver mening — en
  // 4 px-radius paa en 2 px prik er ikke en afrunding, det er en cirkel.
  it('ingen border-radius maa baere en hardkodet vaerdi', () => {
    const synder: string[] = []
    for (const f of FILER) {
      const css = readFileSync(f, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
      for (const m of css.matchAll(/border-radius:\s*([^;}]+)/g)) {
        const b = (m[1] ?? '').trim()
        const hvor = f.slice(f.indexOf('src/'))
        // Fjern de tilladte former foer der ledes efter tal.
        const rest = b.replace(/var\(--radius-[a-z]+\)/g, '').replace(/\b0\b/g, '').replace(/\binherit\b/g, '')
        if (/(?<![\w.])\d+px(?![\w])/.test(rest) && !/^\s*1px\s*$/.test(rest.trim()))
          synder.push(`${hvor}: px-vaerdi i «${b}»`)
        if (/(?<![\w.])50%(?![\w])/.test(rest)) synder.push(`${hvor}: 50% i «${b}» — brug --radius-cirkel`)
        if (/(?<![\w.])999px(?![\w])/.test(rest)) synder.push(`${hvor}: 999px i «${b}» — brug --radius-pill`)
      }
    }
    expect(synder).toEqual([])
  })
})
