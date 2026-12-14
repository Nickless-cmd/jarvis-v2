# Rundens livscyklus, identitet, indhold og visuelle fremkomst (1/12-2026)

**Status: måling, ingen rettelse.** H 80 % er uændret. Ingen produktionsfil er ændret (`src/lib`, `src/components`), Chat Mode er urørt, paceren accelereres ikke, og der er ingen kunstige delays.
Spørgsmålet: paceren er uafhængig af rundelinjen (`2026-12-01-pacer-kode-proeve.md`), men er rundelinjen uafhængig af paceren? Og hvad betyder thinking-blokke?

## 1. Opstilling

Samme produktionsvej som tidligere (`kontinuitet.tsx` → reducer → `MessageRow presentation="code"` → `RaekkeTranskript`), men drevet af eksplicitte hændelsesscripts (`kontinuitet.tsx: __spil`, `rundeliv.kor.mjs`) med thinking-blokke og kald i bestemte rækkefølger.
Fire varianter: **ingen** (ny reference: ingen pacing, så runtime-livscyklussen ses uden pacerens projektion), **code** (main Code-standard), **h80**, **chat** (Chat Mode, uændret). Syv scripts: tænkning før kald, mellem kald og syntese, mellem syntese og kald, efter sidste kald før svaret, to kald uden tekst imellem, kald der afsluttes mekanisk mens den foregående syntese rulles ind, og tænkning uden værktøj.
Leveringen er hurtig (ca. 190 tegn pr. 100 ms), så serveren ligger foran visningen. `usePacedBlocksProeve.ts` logger desuden pr. frame hvilke blokke kilden har, og hvilke `codeVisibleBlocks` slipper igennem til transkriptet (kilden uændret, kun læst). Rå data og analyser: `docs/audits/data/2026-12-01-rundeliv/` (oversigt: `oversigt.md`).

```bash
cd apps/jarvis-desk && npx vite --config vite.proeve.config.ts --port 5392 --strictPort
CH=<Chromium> node src/harness/rundeliv.kor.mjs <script> <ingen|code|h80|chat> <ud.json>
node src/harness/rundeliv.analyse.mjs <ud.json>                       # sandhed (log) mod DOM-rundenoder
node src/harness/pacer-isolation/rundeliv.tilbageholdt.mjs <ud.json>   # hvornår når hver blok transkriptet (code/h80)
node src/harness/rundeliv.oversigt.mjs <mappe>                         # markdown-oversigt
```

## 2. De fire ting er forskellige, og de har forskellige ejere

| lag | hvem ejer det | hvad der måles |
|---|---|---|
| **Faktisk livscyklus** (kald kører → færdig → `round_complete`) | reduceren: `tool_use.status` og `roundComplete`, sat uanset pacer | rigtig i `blocks` hele tiden |
| **Identitet** (hvilken række er «runden») | `opdel` + `opdelArbejdsrunder` + `noegleForRunde`, læst fra de blokke transkriptet får | afhænger af teksten omkring, ikke af runtime-runden (§4) |
| **Indhold** (kald, trin, tanke, label, ur) | `Arbejdsrunde` ud fra rundens egne elementer | rigtigt ved fødsel, men uret og trinlisten afledes af *synlighedstidspunktet* (§5) |
| **Visuel fremkomst** | `codeVisibleBlocks(blocks, paced)` i `MessageRow` og `usePacingWorkLine` | afhænger af pacerens cursor |

Afhængigheden går kun den ene vej: `MessageRow` sender `visible` (ikke `blocks`) til `RaekkeTranskript`. `codeVisibleBlocks` skærer arrayet ved den første ufærdige tekstblok, så **alle senere blokke (kald, tænkning, tekst) er ikke til stede for transkriptet** før teksten foran er vist. Livscyklussen er altså ikke tabt i runtime, men transkriptet *ser* den ikke, og den fødes sent og i den tilstand den da har.

## 3. Livscyklus mod fremkomst (målt)

Fødselstilstand og tid som synlig aktiv linje pr. rundenode (fuld tabel: `oversigt.md`). «Efter sandhedens start» = fra første relevante hændelse (tænkning eller kald) til rundens første frame.

| script | variant | fødselstilstand | aktiv synlig (ms) | første synlig efter sandhedens start (ms) |
|---|---|---|---|---|
| tænkning mellem | ingen | active, active, active | 1967, 1950, 1950 | 10, 16, 14 |
| tænkning mellem | code | active, active, active | 1950, 1550, 1633 | 17, 408, 339 |
| tænkning mellem | **h80** | active, **settling, settled** | 1950, **0, 0** | 15, **3693, 3974** |
| tænkning mellem | chat | active, settling, settling | 1950, 0, 0 | 13, 2241, 2303 |
| tænkning før | h80 | active, settling, settled, settled | 1650, 0, 0, 0 | 17, 3262, 3794, 4039 |
| mekanisk før visuel | ingen | active ×3 | 250 ×3 | 17, 14, 13 |
| mekanisk før visuel | code | settling ×3 | 0 ×3 | 406, 419, 434 |
| mekanisk før visuel | **h80** | **settled ×3** | **0 ×3** | **3079, 4410, 6160** |
| mekanisk før visuel | chat | settling, settled, settled | 0 ×3 | 1314, 1761, 1919 |

- Kun runde 0 ses nogensinde aktiv, når visningen er bagud. Med H 80 % er det den eneste aktive runde i seks af syv scripts (i «mekanisk før visuel» ingen). Main Code-standard mister 12–26 % af den aktive tid (frigivelsesvinduet på ca. 0,3–0,4 s); H og Chat Mode mister hele den aktive fase for de senere runder.
- Frigivelsen sker i bunker. I `tanke-mellem` / h80 når kald (ankom 2912 ms), tænkning (3412) og teksten (4912) transkriptet **samtidig ved 6596 ms**, og kaldet står da som `round_complete`: `rundeliv.tilbageholdt.mjs` viser «aldrig set køre». Runtime-sandheden (kald 2903–3403, tænkning 3404–4905) er korrekt i `blocks` hele vejen; det er transkriptets syn der er forsinket.
- En runde der fødes færdig bærer korrekte data (`data-mechanical-complete` er sand i første frame, label og trin er rigtige efter overdragelsen). Det der ikke findes, er den *synlige* aktive fase.
- Kontrakten «aktiv linje glider først ind efter syntesens visuelle afslutning» er opfyldt i alle varianter. Men når næste syntese allerede er leveret, begynder den visuelt umiddelbart efter den forrige (paceren er kontinuerlig, og det skal den være), og runden når derfor ikke at stå aktiv, før dens egen syntese tager over. Det gælder allerede i referencen uden pacing (250 ms i `mekanisk før visuel`). Det er et designspørgsmål, ikke en målefejl (§7).

## 4. Identitet

1. **`roundId` sættes aldrig.** Typen og `starterNyRunde` (`lib/raekkeModel.ts:162`) forudsætter en `roundId` «projiceret af reduceren», men ingen kode skriver feltet (søgt på HEAD og origin/main; kun typen og læsningen findes). `starterNyRunde` er derfor altid falsk i live. Følge: to kald uden tekst imellem bliver **én** rundelinje, selvom hvert har sin egen `round_complete` (`to-runder`: 4 kald → 2 rundenoder). Gruppen følger tekstgrænserne, ikke runtime-runderne.
2. **Havde `roundId` været sat**, flyttede tænkeblokke efter forrige kald sig *bagud i tid* til den næste runde, når det næste kald ankommer (`identitet-rundesektioner.mts`: `[tool A, tænk, tool B]` giver `[A, tænk]` og så `[A] | [tænk, B]`). En rækkes indhold ville da ændre sig af en senere begivenhed. Det er latent, ikke aktivt.
3. **Tekst før første kald er «svar».** `opdel` kender først en tekst som syntese, når et arbejdsblok følger efter. Står der kun tekst og tænkning, ligger teksten i svar-banen, og en tænkeblok efter den smelter ind i den allerførste runde (`identitet-svarlane.mts`: `[tænk, tekst, tænk]` giver `runde[k0,k1]`). Målt i `kun-tanke` **uden pacing**: tænkningen efter første syntese (1,5 s) er usynlig; længste stilhed 1233 ms i referencen.
4. Når første kald ankommer, flytter teksten fra svar-banen til arbejdsfolden: ny node, `y` −12,2 px i én frame, i alle fire varianter (også uden pacing). Ordhalen genstarter ikke (3 ord i halen før og efter).
5. Nøglen er `runde:<første tænkeblok>` ellers `runde:<kald-id>`; den var stabil i alle 28 kørsler (ingen skift, ingen remounts af runder).

## 5. Thinking

- **Aktivitetsvurderingen** (`koerer` i `Arbejdsrunde`) læser kun `tool_use.status`. Tænkning tæller hverken i `koerer` eller i vagten `skjult && !koerer` (som lukker linjen, når en syntese skrives). Det kunne give en linje der lukker midt i en åben tanke. Af koden at dømme kan det ikke indtræffe, fordi gating skjuler tankeblokken, så længe teksten foran er uvist (ræsonnement, ikke målt som fejl); i målingerne når tænkningen kun transkriptet lukket (`seconds` kendt).
- **Tænkning er derfor usynlig mens den sker**, når visningen er bagud. H 80 %: 3000 af 4500 ms (tænkning mellem), 3950 af 5100 ms (før), 2500 af 2500 ms (før svaret, efter tekst) uden aktiv linje; Chat Mode ligner. Referencen uden pacing: 0–200 ms (undtagen `kun-tanke`, §4.3).
- Placering i alle scripts: tænkning **før** kaldet hører til samme runde (nøglen er tanke-id'et), tænkning **efter** kaldet bliver i den runde, **efter en syntese** begynder den ny runde, og **efter sidste kald før svaret** bliver den en rundenode uden kald (`Tænker`).
- Uret i en runde der fødes færdig, viser turens sekunder på fødselstidspunktet (`Kørte 1`+`6s`) frem for sekunderne ved mekanisk afslutning (`3s` i referencen), fordi `frozenSeconds` kun opdateres, mens runden er `mekaniskAktiv`. Synligt i ca. 16 ms før overdragelsen; registreret fordi det er data der gik tabt.

## 6. Hvad der *ikke* er i stykker

Paceren er uafhængig af runder og fold (se kode-prøven); ingen identitetsskift (`data-round-id`) eller remount af runder i 28 kørsler; `data-mechanical-complete` og label er korrekte ved fødsel. Dobbelteksponering, efterladte runders placering og foldforløb er ikke målt i denne omgang (se kode-prøven for kort/lang/traengt).

## 7. Åbne spørgsmål til dig (ikke besluttet)

1. Når en runde er mekanisk færdig, og dens egen syntese allerede venter, hvad skal visningen være? (a) som nu, linjen fødes direkte afsluttet; (b) en kort aktiv fase, hvilket kræver at teksten *venter* (et delay, som er udelukket); (c) at den aktive fase vises, mens den foregående syntese rulles, men det strider mod «glider ind efter syntesens afslutning».
2. Skal tænkning, der sker mens teksten foran stadig vises, kunne ses, eller er «først synlig når den er lukket» ønsket?
3. To kald uden tekst imellem: én rundelinje (som nu) eller to? Det kræver at `roundId` bliver projiceret, og så skal tænkeblokkenes ejerskab afgøres (§4.2).
4. Tekst før første kald (§4.3–4.4): skal første syntese kunne genkendes, før et kald følger?

## 8. Begrænsninger

Syntetiske SSE-leverancer i headless Chromium, hurtig levering med vilje (serveren foran). `kilde/synlig`-telemetrien findes kun for `code` og `h80` (Chat Mode har sin egen hook); blokkene 0–2 i `tilbageholdt`-udskrifterne har ankomsttid = telemetriens start (første tekst), brug loggen for deres sande tid. Referencevarianten `ingen` er et måleredskab, ikke en løsning. Kildeestimat-hypotesen er stadig åben.
