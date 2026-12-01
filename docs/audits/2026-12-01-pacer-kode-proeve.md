# Code Mode-prøven: H (fastholdt tempo) ved 80 % i den komplette præsentation (1/12-2026)

**Status: prøve i harness, ingen produktionsændring.** `src/lib` og `src/components` er urørt, Chat Mode er urørt. Konfigurationen er den frosne fra `2026-12-01-pacer-valgt-h80.md`.

## 1. Opstilling

Vejen er den samme som i appen (`kontinuitet.tsx`): rigtige v2-SSE-events → `streamReducer` → `liveBlokke` → `MessageRow presentation="code"` → `RaekkeTranskript` med rundelinjer, efterladte runder, synteser, hoved og fold.
Eneste forskel er ét urskifte, kun i prøve-serveren: `vite.proeve.config.ts` opløser `lib/usePacedBlocks` til `usePacedBlocksProeve.ts`, som enten kalder main-hooken uændret (`?pace=code`) eller kører H 80 % (`?pace=h80`).
H-varianten har main-hookens skelet (ét samlet mål over alle tekstblokke, cursor, `live`-kanten, fortsættelse efter `message_stop`) men uret er `advance(holdCfg(0.8), …)` i en rAF-løkke, præcis som `useMotor` i `fart-lab`. `?pace=chat` er Chat Mode-hooken, uændret.

```bash
cd apps/jarvis-desk
npx vite --config vite.proeve.config.ts --port 5392 --strictPort
# åbn http://localhost:5392/src/harness/kontinuitet.html?pace=h80&h=720  (kør turen med window.__run(spec) — se kontinuitet.kor.mjs)
CH=<Chromium> KONT_URL=http://localhost:5392/src/harness/kontinuitet.html node src/harness/kontinuitet.kor.mjs <kort|lang|traengt> <code|h80|chat> <ud.json>
node src/harness/pacer-isolation/proeve.analyse.mjs <ud.json>     # rate, skridt, milepæle
node src/harness/pacer-isolation/proeve.motor.mjs <h80-ud.json>   # genafspilning gennem motoren
```

Tre scenarier, alle med værktøjsrunder, efterladte runder, synteser, slutsvar og fold: **kort** (som video 1), **lang** (som video 2) og **traengt** (nyt: leveringen er hurtigere end visningen, så næste værktøjsrække, `round_complete` og svaret ankommer, mens teksten stadig rulles ind).
Driveren venter nu til pacingen har meldt færdig (højst 40 s) i stedet for fast 4 s; ellers klippede en tur med efterslæb fremvisningen midt i. Data: `docs/audits/data/2026-12-01-pacer-kode-proeve/` (manifest + SHA-256).

## 2. Hovedresultat: rytmen er uafhængig af de visuelle overgange

`proeve.motor.mjs` genafspiller den optagede målstreng og de optagede frame-tider gennem motoren alene og sammenligner med den viste længde i browseren:

| scenarie | maks. afvigelse | slut simuleret / målt |
|---|---|---|
| kort | 3 tegn | 1630 / 1630 |
| lang | 4 tegn | 3604 / 3604 |
| traengt | 6 tegn | 4240 / 4240 |

Afvigelserne er to rAF-ure, forskudt 1–2 frames. Rundelinjer, efterladte runder, hoved og fold ændrer altså ikke pacingen: den er præcis motoren. Det er også det man forventer, fordi hookens eneste input er tekststrengen.

| mål (H 80 %) | kort | lang | traengt |
|---|---|---|---|
| vist/mål faldt | 0× / 0× | 0× / 0× | 0× / 0× |
| tempo med backlog (min / median / maks, tegn/s) | 142 / 144 / 145 | 144 / 154 / 186 | 144 / 249 / 390 |
| største tempoændring pr. frame | 0,1 % | 1,5 % (p99 0,2 %) | 1,6 % (p99 1,3 %) |
| største vækst i én DOM-frame i en tekstnode | 4 tegn | 5 | 8 |
| `--pace-fade-ms` | 70 ms | 70 ms | 70 ms |
| samme mål for main Code-standard | 29 tegn/frame | 29 | **118** |

Tempoet ved milepælene (±300 ms) ændres ikke af dem: runde 1 `round_complete` 144 → 144 tegn/s, runde 2 173 → 174, runde 3 204 → 196 (falder med den glidende backlog, ikke ved overgangen), `final_answer_start` 236 → 247. Tempostigningen i `traengt` (144 → 390) kommer fra den bløde forsinkelsesgrænse
(ventende / 6 s) mens leveringen er langt hurtigere end 80 % af kildetempoet. Den sker glat (maks. 1,6 % pr. frame) og ikke ved overgange.

Til sammenligning viser main Code-standard (uændret) i samme kørsler hug: en syntese på 113 tegn vises på 99 ms (1141 tegn/s), mens H viser den på 767 ms med 147 tegn/s. Det er den forskel du valgte.

## 3. Hvad prøven viser om rundelinjerne (læs før du vurderer)

Produktionen lader senere blokke vente på ikke-vist tekst (`codeVisibleBlocks`). Når visningen er langsommere end leveringen, kommer rundelinjerne derfor først, når den foregående tekst er vist. Det er ikke ændret af H, men H er langsommere end main i hurtige perioder, så det mærkes mere:

| scenarie | rundelinje tegnet efter tool-start (runde 0–4) | aktiv linje set |
|---|---|---|
| kort, main Code-standard | 14 / 575 / 6 / 6 / 12 ms | alle |
| kort, H 80 % | 10 / 636 / 298 / 98 / 355 ms | alle |
| lang, main Code-standard | 12 / 9 / 12 ms | alle |
| lang, H 80 % | 10 / 824 / 1261 ms | alle |
| traengt, main Code-standard | 15 / 5 / 5 / 10 ms | alle |
| traengt, H 80 % | 10 / **4757 / 4511 / 4484 ms** | **kun den første** |
| traengt, Chat Mode (reference) | 11 / 2047 / 1214 / 1337 ms | de to første |

I de realistiske scenarier (kort, lang) ses alle aktive linjer, men senere end på main (op til 1,3 s). I `traengt`, hvor leveringen konstant er hurtigere end visningen, bliver tre af fire runder først tegnet som færdige, 4,5–4,8 s efter at værktøjet startede: de bliver aldrig set aktive.
Chat Mode viser samme mønster i mindre grad. Det er altså et samspil mellem langsommere visning og `codeVisibleBlocks`, ikke en fejl i H. Hvis det er uønsket, er det et separat spørgsmål om rundelinjens livscyklus, ikke om pacingen.

Fold: begynder samtidig med første synlige tegn i svaret (kort 34 134 mod 34 123 ms på main; lang 43 556 mod 43 559) og forløber ens (27 frames, gruppehøjde 739 → 0). Ingen dobbelteksponering (0 frames), bunden holdes i alle frames, ingen sideerrors. Antallet af y-spring omkring foldet er det samme på main og H (kort 15, lang 16, traengt 18). Chat Mode viser i DOM-målingen op til 37 tegn i én frame i `traengt`.

## 4. Begrænsninger

- Dev-build i headless Chromium med syntetiske SSE-leverancer (ikke din servers timing). Tekst er skabelon-ord, ikke Markdown med kodeblokke (kodeblokkenes hop er ikke modelleret i H-motoren).
- **H-varianten har ingen `SHORT_TEXT`-bypass** (main viser tekster ≤ 32 tegn straks); det følger prøvepladsen, hvor en kort tekst heller ikke blev sprunget over.
- Chat Mode har ingen pace-telemetri i prøven (kun DOM), fordi telemetrien læser den hook der er aktiv i Code-laget.
- Det visuelle indtryk er ikke vurderet af mig. Siden kan åbnes på porten ovenfor til vurdering.
- Kildeestimat-hypotesen er stadig åben og ikke undersøgt.
