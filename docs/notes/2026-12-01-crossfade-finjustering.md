# Finjustering af working-step-crossfaden (1/12-2026)

**Baseline:** `c17f02ecf` (tag `accept-kandidat-rundeidentitet`) er uændret og frosset. Dette ligger på `claude/crossfade-finjustering`, oven på prøvesiden (`claude/visuel-proeve`), som ligger oven på kandidaten.

## Hvordan den eksisterende `TitelCrossfade` virker
Hvert nyt servertrin skifter teksten STRAKS og remounter titelnoden (`key` = tæller), som kører `rv-titel-crossfade` (opacity .72 → 1, 180 ms). Der er ingen skelnen mellem et tal der ændrer sig og et nyt arbejde, og hver opdatering genstarter animationen. Det forklarer «konsekvent og mekanisk»: i scenariet `working-steps` gav 21 tekstskift 21 animationer og 20 nodeudskiftninger.

## Hvad der er ændret (genbrug, ingen ny mekanisme)
Samme komponent, samme node, samme `data-`-baserede CSS-animation. Ny valgfri `variant="organisk"` (standard `original` = uændret; Chat Mode og alle andre flader bruger originalen):
1. **Lille skifte** (`lib/titelSkift.ts`: ordoverlap ≥ 0,5 eller den ene tekst er en forlængelse af den anden, fx «Læser fil 2» → «Læser fil 3») opdaterer teksten **på samme node uden animation**: næsten umærkeligt.
2. **Stort skifte** (nyt arbejde) får en blødere crossfade: 380 ms `cubic-bezier(.4,0,.2,1)`, opacity .3 → 1 (`data-titel-skift="stor"`).
3. **Hurtige opdateringer** (< 700 ms efter forrige animations start) slås sammen: teksten opdateres på stedet, animationen genstartes ikke. Der er **ingen kø**: titlen viser altid det nyeste trin.
4. Intet loft-ur i den finjusterede variant (loftet var et værn for originalens genstart).
Ikon, ur og rundelinjens node/identitet er uberørt (ændringen ligger kun i titelnoden). Nutid → datid ved den visuelle overdragelse er uændret: `beskrivelse` og `codeClosing` er ikke rørt.
**Tilvalg:** `RaekkeTranskript` vælger varianten for code-rundelinjen via `localStorage['jarvis-desk:titel-crossfade']` (`laesTitelVariant`); uden tilvalg er den `original`. Prøvesiden har en vælger «Crossfade: original / finjusteret» og et scenarie `working-steps`; hver variant afprøves i normal samtalebredde, ingen side-by-side.

## Målt (Chromium, H 80 %, scenarie `working-steps`, `docs/audits/data/2026-12-01-titel-crossfade/`)
| | original | finjusteret |
|---|---|---|
| tekstskift | 21 | 21 (teksten følger altid serveren) |
| animationer der starter | 21 | **10** (kun store skift) |
| nodeudskiftninger | 20 | **12** |
| dybeste nedtoning | .72 | .30 (blødere, 380 ms, men kun ved store skift) |
| titel mod ikon, y / x | −1 px / 25 px | −1 px / 25 px |
| titel mod ur, y | 2 px | 2 px |
Titel, ikon og ur holder deres indbyrdes position i begge varianter (absolut flytning skyldes nyt indhold over linjen og er ens). Antallet af nedtonede frames er omtrent ens (111 mod 117): færre, men længere og dybere overgange.
**Regression:** Jarvis' 23 working-step-kontroller er grønne med begge varianter; overdragelsens timing er uændret (aktiv-foer-syntese 2203/2183, egen-tekst-efterslaeb h80 6665 = efterfølgerens første tegn); fuld Desk-suite 509 filer/3911 tests grønne, `tsc` og `eslint` rene. Mutationskontrol: uden sammenlægning og med «alle skift store» røde-markeres testene; originalen genstarter stadig ved hvert skifte (negativ kontrol).
## Ikke ændret
H 80 %, ordanimation, rundeidentitet og livscyklus, overdragelsens timing, fold, Chat Mode, backend og SSE-kontrakten.
