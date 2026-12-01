# turhoved-harness — acceptmålingen af oplevelsen

jsdom har ingen layout-motor. En test der læser `chat-flow.css` som tekst
beviser at en egenskab **står** i filen — ikke at containeren mister sin højde,
og slet ikke at besvarelserne glider sammen.

Denne harness monterer den **uændrede** `ChatFlowPresentation` i rigtig Chromium
og måler hvad brugeren faktisk ser. Bjørn 27/11-2026: «Bevar denne
browser-harness. Den skal være acceptmålingen for oplevelsen, ikke blot
dokumentation af enkelte CSS-egenskaber.»

## Kør

```bash
cd apps/jarvis-desk
npx vite --port 5199 --strictPort &
node src/harness/maal-oplevelse.mjs   # ACCEPTMÅLINGEN — exit 1 hvis et krav brydes
```

`src/styles/tokens.css` SKAL importeres i harnessen: `--fold-varighed` peger på
`var(--dur-sheet)` (300 ms) der bor der. Uden den er transitionen ugyldig og
falder tilbage til øjeblikkelig — så ville harnessen vise et hårdt kollaps der
ikke findes i app'en, og målingen ville lyve i den modsatte retning.

## Hvad acceptmålingen kræver

Den måler **afstanden mellem besvarelse A og B** med rundecontaineren imellem —
ikke containerens egen højde. Det er den afstand brugeren ser, og den består af
tre ting: containerens højde, dens opacity, og det grid-gap den efterlader selv
når den er 0 px høj (`.chat-flow-segmenter` har `gap: inherit`).

Fem krav, ved **to** containerhøjder (lav = 1 kald, høj = 6 kald):

1. Afstanden falder **kontinuerligt** — ingen frame må vokse.
2. Intet enkelt spring over 25 % af den samlede ændring.
3. Synlighed og plads følges ad: når opacity < 0,5, må højden ikke være på max.
4. Slutafstanden = afstanden uden runde → gap'et er neutraliseret, ikke skjult.
5. Afmonteringen giver **intet layout-hop**, og noden er væk bagefter.

## Målt 27/11-2026 (efter grid-wrapperen)

```
LAV  (74 px):  74.39 → 22.13 → 0.06 → 0     opacity 1 → 0.38 → 0.12 → 0
HØJ  (446 px): 446.34 → 201.61 → 63.06 → 2.34 → 0
```

Alle fem krav opfyldt ved begge højder. Afmonteringen sker først når rækken er
0fr og gap'et neutraliseret, så fjernelsen kan ikke ses.

### Modprøven bærer

Kørt mod den gamle `max-height`-kode fejler målingen på præcis de to defekter:

- **HUL:** opacity 0,46 mens højden står på fuld 74,4 px i 11 frames.
- **SPRING:** 30 og 21 px i to hak ved slutningen.

Målingen kan altså skelne. Den er ikke grøn af den forkerte grund.

## Fælder målt undervejs

**`grid-template-rows: 1fr` gælder kun den FØRSTE række.** `BlocksRenderer`
giver flere søskende — seks værktøjskald blev seks grid-børn, og de fem
implicitte rækker arvede ikke `1fr`. Målt: `0px 74.8px 74.8px 74.8px 74.8px
74.8px` — kun 1/6 af højden animerede, resten forsvandt ved afmonteringen med et
spring på 361 px. Løsningen er én indre wrapper (`.chat-flow-runde-indhold`).

**`.chat-flow-answer` rammer også det nestede svar.** Fælden blev målt mens den
flade gren fandtes: en simpel klasse-query gav A og B i forkert rækkefølge
(negativ afstand), fordi grenen lagde endnu en `.chat-flow-answer` inde i den
ydre. Grenen er aflyst 27/11-2026, men reglen gælder stadig — brug
`[data-segment="besvarelse"]` når rækkefølgen skal måles, ikke en klasse-query.

**`gap: inherit` koster plads selv ved 0 px højde.** `.chat-flow` har
`gap: 0.65rem`; en kollapset container efterlod 10,4 px tom luft mellem A og B.
Neutraliseres med `margin-bottom: -0.65rem` der animerer sammen med rækken.

## Afmonteringen følger transitionen, ikke et gæt

GPT 27/11-2026: «Afmonteringens ur er hardcodet … CSS og JavaScript har stadig
hver deres ur.» Det var rigtigt — der stod `setTimeout(…, 300)`, et JS-tal der
spejlede `--dur-sheet`. To ure der beskriver samme varighed divergerer den dag
nogen justerer tokenet, og fejlen ville være usynlig.

Nu lytter komponenten på den **faktiske** `transitionend` fra
kollaps-wrapperen. Målt i Chromium:

| Tilstand | Afmonteret efter |
|---|---|
| Normal | **336 ms** (transitionens 300 ms + en frame) |
| `prefers-reduced-motion` | **1215 ms** (loftet — `transitionend` fyrer aldrig) |

Loftet på 1200 ms er kun et sikkerhedsnet for afbrudte transitions. Uden det
ville containeren hænge for evigt når transitionen er slået fra.

## Referencen måles uafhængigt

GPT 27/11-2026: «Referencemålingen for gap'et er stadig cirkulær … han
sammenligner i praksis sluttilstanden med sig selv.» Det var rigtigt: referencen
blev målt på en allerede afmonteret runde.

En `uden-runde`-blokliste duer heller ikke — to `final_answer`-tekstblokke i
træk smelter sammen til ÉT segment (målt: 0 besvarelser). Referencen måles
derfor i et **rent gennemløb efter** forløbet: runden sættes ind, indgangen
ventes ud (900 ms — ellers samples kurven oven i en `chat-flow-enter` der
starter forfra, målt: opacity 0,84), og runden tages ud af flowet med
`display: none`. Det er definitionen på «optager nul plads».

Målt: reference **0 px** ved begge højder = slutafstanden. Gap'et er
neutraliseret, ikke skjult.

## Lukket 27/11-2026 — blinket ved renderer-skiftet

**Problemet:** besvarelsens ydre `.chat-flow-answer` bestod, men dens direkte
barn skiftede fra `BlocksRenderer`s rod til `.chat-flow-segmenter` når
`fladtFlow` blev sand — så hele besvarelsen remountede. Det var kontrakt 1 i
`ChatFlowPresentation.accept.test.tsx`, som stod som `it.fails`.

**Løsningen var ikke en animation.** Bjørn 27/11-2026: «Stop med at kompensere
for strukturskiftet gennem animationer … hver deres uafhængige visuelle
livscyklus i én stabil dokumentstruktur.» Grenen er derfor slettet, ikke
dæmpet. `plassering` bar allerede sondringen (`'foer' | 'foerste' | 'efter'`),
så der var ingen grund til en boolean der valgte struktur.

Nu har tre containere hver sin livscyklus i én stabil struktur: turhovedet,
besvarelsen og `[data-runder-efter]`. En hale-runde **tilføjes under**
besvarelsen; den flytter intet.

**Målt i Chromium** (`maal-ekstra-runde.mjs`, forløbet `[slutsvar]` → `[slutsvar, runde]`):

| Mål | Resultat |
|---|---|
| `svarSammeNode` | **true** gennem hele forløbet |
| `svarBarnSammeNode` | **true** gennem hele forløbet |
| `gruppeHoejde` mens runden ankommer | **27,98 px uændret** |
| `haleEfterSvar` | **true** — containeren står efter besvarelsen |
| hale-højde ved indgang | `0 → 27,1 → 47,7 → 57,0 → 66,6 → 72,0 → 74,3 → 74,4` |
| `gruppeHarTrin` | **false** — intet dobbelt ejerskab |
| hale-højde ved terminal | `74,4 → 46,5 → 22,1 → 6,9 → 0`, derefter afmonteret |

Kontrakt 1 er grøn. Kontrakt 1b måler nu **forekomster af indhold** i stedet for
antal containere — to containere i forskellige livscyklusfaser er ikke en fejl;
dobbelt ejerskab af samme blok er.

### Code mode: terminal merge and pacing backlog

`fold-audit.html` exercises a final answer followed by two tool rounds and two
syntheses, stream stop, and the saved-message phase layout. It also exercises
`MessageRow` with its actual pacing hooks while the server is ahead of the reader.

Start Vite on port 5199, then run `python src/harness/verify-code-fold.py`.
Requires Python Playwright and Chromium. The probe checks that the answer
container survives, only work rows fade and collapse, later work waits for the
text cursor, and saved code-boundary metadata survives legacy phase changes.
It writes `/tmp/jarvis-fold-fixed.png`; stdout contains geometry measurements.
This is a component harness, not a captured production SSE replay.


## Desktop (Electron) runs and Markdown integrity

The Electron fixture's main process must load the API with the bare specifier
`require('electron')`. Requiring the resolved `node_modules/electron` path
returns the launcher **path string**, not the API, so `app` is `undefined` and
the main process dies before any window exists — which surfaces only as
`electronApplication.firstWindow: Timeout 30000ms`. That was the measured cause
of the Desk harness blocking (30/11-2026); the display server was not involved.

`delIBlokke` keeps parsing per block after streaming ends (`bevarBlokke`). Two
constructs are document-global in remark and had to be handled explicitly:
reference definitions (`[a]: url`) are prefixed onto every block, because they
render nothing themselves; documents containing footnote definitions
(`[^1]: text`) are parsed as a single block, because a footnote definition
renders a section and would otherwise duplicate per block.
`src/lib/markdownIntegritet.test.ts` asserts that block-split rendering equals
whole-document rendering across lists, tables, fences, blockquotes, HTML blocks,
indented code, thematic breaks, reference definitions and footnotes.


## Kontinuitets-baseline (1/12-2026) — ikke en accepttest

`kontinuitet.tsx` + `kontinuitet.kor.mjs` + `kontinuitet.analyse.mjs` + `kontinuitet.rytme.mjs`
optager hele den visuelle sekvens (runde → syntese → ny runde → svar → fold) gennem
produktionsvejen. De har **ingen assertions** og skal ikke bruges som gate: de producerer en
baseline, der sammenlignes mellem to commits. Metode, scenarier, resultater og begrænsninger:
`docs/audits/2026-12-01-code-kontinuitet-baseline.md`.

## Pacer-isolering (1/12-2026) — `pacer-isolation/`

Måler hvert fremvisningsurs rytme, adskiller mekanismerne (gulv, backlog, kilde-estimat, glidning) og undersøger
ratchetens hukommelse. `soft.sim.mjs` simulerer Soft-pacerens rene ur (kører først et fidelitetstjek af sin egen kopi),
`reference.maaling.test.tsx` kører Chat og Code-standard gennem de rigtige hooks (springes over uden `PACER_OUT`), og
`rapport.mjs` samler tabellerne. Resultater og begrænsninger: `docs/audits/2026-12-01-pacer-isolation.md`.

### Kandidat-forsøg og pacer-lab (1/12-2026)

`candidates.mjs` er Soft-urets motor med hypoteserne som flag (kører i Node og browser; med alle flag fra bit-identisk med originalen),
`kandidater.sim.mjs` kører 168 konfigurationer × 11 planer og tidskonstant-sweep, `kandidater.rapport.mjs` laver tabellerne med Chat som
responsivitetsbudget, og `pacer-lab.html` viser kontrol, kandidater og den rigtige Chat-hook side om side på samme leveringsplan.
Rapport: `docs/audits/2026-12-01-pacer-kandidater.md`.

### Pacer-lab, fem varianter (1/12-2026)

`pacer-lab.html` sammenligner Chat Mode, Main Code-standard, Soft (original) og SP10+R1+G06 / SP10+R2+G06 med samme tekst, leveringsplan, typografi og den faktiske
`MarkdownRenderer`; standard er blind. `lab.mjs` bygger scenarier og tekst, `pacer-lab.verify.mjs` verificerer værktøjet i en rigtig browser. Dokument: `docs/audits/2026-12-01-pacer-lab.md`.

### Fart-lab (1/12-2026)

`fart-lab.html` viser **én** tekststrøm i samtalebredde for D (SP10+R2+G06) og E (Soft, original) ved 100/80/65 % hastighed, med regulering uændret eller afdæmpet og valgfri blind hastighed.
`fart.sim.mjs` måler om reguleringen modarbejder den lavere hastighed; `fart-lab.verify.mjs` verificerer værktøjet. Dokument: `docs/audits/2026-12-01-pacer-fart.md`.

### Code Mode-prøven (1/12-2026)

`vite.proeve.config.ts` (port 5392) erstatter kun i prøve-serveren `lib/usePacedBlocks` med `pacer-isolation/usePacedBlocksProeve.ts`; `kontinuitet.html?pace=code|h80|chat` kører så hele turen gennem produktionsvejen. `kontinuitet.kor.mjs` har scenariet `traengt` (efterslæb).
`proeve.analyse.mjs` (rate, skridt, milepæle) og `proeve.motor.mjs` (genafspilning gennem motoren) analyserer; `valgt.mjs --tjek` vogter den frosne H 80 %-konfiguration. Dokumenter: `docs/audits/2026-12-01-pacer-valgt-h80.md`, `...-pacer-kode-proeve.md`.

### Rundens livscyklus mod fremkomst (1/12-2026)

`kontinuitet.tsx: __spil(script)` kører eksplicitte hændelsesforløb (tænkning, kald, tekst); `rundeliv.kor.mjs` har scripts og fire varianter (`pace=ingen|code|h80|chat`, `ingen` = ingen pacing som reference). `rundeliv.analyse.mjs` (sandhed mod DOM-rundenoder), `pacer-isolation/rundeliv.tilbageholdt.mjs` (hvornår når hver blok transkriptet) og `rundeliv.oversigt.mjs` (markdown). Dokument: `docs/audits/2026-12-01-rundeliv-maaling.md`.
