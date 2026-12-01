# Hastighed adskilt fra regulering: D og E ved 100 / 80 / 65 % (1/12-2026)

**Status: målt og gjort afprøvelig; intet valgt, intet ændret i produktionen, Chat Mode urørt.** Målet er ikke en hurtig færdig tekst, men en roligere, mere kontinuerlig
og naturlig fremvisning. Der er ingen kunstige pauser og ingen ekstra catch-up i forsøget; kun motorens egen adfærd, med hastigheden skaleret.

## 0. Hvad er D og E? (og en fejl i min prøveplads)

I den blinde rækkefølge i det panel jeg åbnede var **A = Main Code-standard, B = SP10+R1+G06, C = Chat Mode, D = SP10+R2+G06, E = Soft (original)**
(aflæst fra `sessionStorage['pacer-lab-raekkefoelge']`). **D er altså kandidaten SP10+R2+G06, og E er den oprindelige Soft.** Forudsætter at panelet var det, du brugte; ellers står
rækkefølgen i den browsers `sessionStorage`.

**Fejl, rettet:** i 5-variant-laben mountede kolonnerne ved «Gentag sekvensen» med den *forrige* kørsels fulde tegntal (`leveret`), før effekten nulstillede det, så motorerne og
hookene så hele teksten som ét dump. **Kun den første kørsel efter indlæsning var ren; gentagelser var forurenede.** Rettet ved at nulstille leveringstilstanden i samme batch som kørslen
skifter; en løs rAF-løkke ved unmount er også fjernet. Mit første verifikationsscript fangede det ikke, fordi det kun sammenlignede sluttekster. Det har nu et tjek, der kræver, at en gentagelse
følger *samme forløb* som første kørsel (længde efter 3,5 s: kvotienter 1,00–1,01 i alle kolonner), og 5-variant-laben består 19/19. **Hvis dit indtryk af D og E bygger på gentagne kørsler, så vurdér dem igen.**

## 1. Hvordan hastigheden er skaleret

`fart` (candidates.mjs) multiplicerer **kun den rate, der bliver til tegn** (`credit += rate · fart · dt`). Kildeestimat, bufferregulering, opstartsrampe og glidning beregnes uændret; derfor bevares rytmens form og glidningen.
Med `fart = 1` er motoren bit-identisk med originalen (fidelitetstjek 118 kørsler, 0 afvigelser).
**Regulering «afdæmpet»** skalerer også den buffer, regulatorerne ser (`pending · fart`), så de ikke trækker tempoet tilbage mod kilden. «Uændret» ser den fulde buffer.

## 2. Modarbejder backlog-reguleringen den lavere hastighed? Ja, og det er strukturelt

`κ` = faktisk hastighed ift. 100 % ÷ den ønskede faktor. `κ = 1` = reguleringen modarbejder ikke; `κ > 1` = den trækker tempoet op.

| plan | D 80 % uændret | D 80 % afdæmpet | D 65 % uændret | D 65 % afdæmpet | E 80 % | E 65 % |
|---|---|---|---|---|---|---|
| afsluttende besvarelse, jævn | 1,17 (94 %) | **1,07 (85 %)** | 1,31 (85 %) | **1,07 (70 %)** | 1,03 (82 %) | 1,11 (72 %) |
| længere synteser | 1,13 (90 %) | **1,01 (81 %)** | 1,21 (79 %) | **0,97 (63 %)** | 1,05 (84 %) | 1,10 (72 %) |
| korte agentiske synteser | 1,08 (86 %) | 1,02 (81 %) | 1,19 (78 %) | 1,02 (66 %) | 1,06 (85 %) | 1,25 (81 %) |
| netværksjitter (Poisson) | 1,21 (96 %) | 1,17 (93 %) | 1,44 (93 %) | 1,34 (87 %) | 1,19 (95 %) | 1,43 (93 %) |
| gentagne impulser | 1,25 (100 %) | 1,25 (100 %) | 1,54 (100 %) | 1,44 (94 %) | 1,25 (100 %) | 1,54 (100 %) |

(Parentes = faktisk hastighed i % af 100 %-kørslen.)

- **D uændret** modarbejdes tydeligt (κ 1,08–1,54): setpoint-reguleringen ser en voksende buffer og skruer op. **Afdæmpet** fjerner det næsten helt for endelige tekster (κ 0,97–1,07), så 80 % giver ca. 81–85 % og 65 % ca. 63–70 %.
- **E (Soft)** modarbejdes mindre (κ 1,03–1,25) og *ikke* mærkbart mindre af afdæmpning; ratchetens tempo-hukommelse og kildeestimatet holder tempoet oppe.
- **Lange, kontinuerlige strømme** (jitter, impulser, 25–40 s) går **tilbage til kildens hastighed uanset indstilling** (87–100 %). Det er ikke en fejl, men bevarelse: er visningen langsommere end leveringen, vokser forsinkelsen
  lineært, og forsinkelsesgrænsen (`PACE_CATCH_UP_SECONDS` = 3 s, skaleret til ca. 3/fart ved afdæmpning) tvinger tempoet op igen. En permanent lavere hastighed kræver en højere forsinkelsesgrænse.
- **Prisen er forsinkelse:** p95 for ventetiden vokser fra 1,4–2,8 s (100 %) til 2,2–3,2 s (D 65 % uændret), 3,7–4,9 s (D 65 % afdæmpet; maks 5,6 s) og 3,9–4,3 s (E 65 % uændret; afdæmpet op til 6,6 s i jitter).

## 3. Rytmen: roligere, ikke hakkende

Gennemsnitlige tal pr. plan (uddrag; hele tabellen i `fart-rapport.txt`):

| mål | D 100 % | D 65 % afdæmpet | E 100 % | E 65 % uændret |
|---|---|---|---|---|
| temposkift p95 (tegn/s pr. 250 ms), afsluttende besvarelse | 32 | 16 | 28 | 12 |
| temposkift p95, længere synteser | 40 | 20 | 88 | 48 |
| største tekstmængde i én 50 ms-bin | 12–13 | 10–11 | 10–13 | 7–9 |
| hug-andel (længere synteser) | 40 % | 10 % | 42 % | 30 % |
| længste pause mens noget venter | 17–33 ms | 17–33 ms | 17–33 ms | 17–33 ms |
| halehastighed ift. resten (afsluttende besvarelse; 1 = jævn) | 0,83 | **0,46** | 1,14 | 1,20 |

- **Lavere hastighed giver færre temposkift og færre teksthug** hos begge, og **ingen unaturlige pauser** (længste hul er 1–2 frames) i nogen indstilling.
- **Ingen aggressiv catch-up** i nogen indstilling: halehastigheden ligger ≤ ca. 1,3 (E) og ≤ 1 (D). (Tallet er ikke meningsfuldt for planer med flere synteser og pauser.)
- **Men D afdæmpet ved 65 % bremser mod slutningen** (hale 0,46–0,8): de sidste ca. 20 % vises langsommere end resten. Det er det modsatte af catch-up, og Bjørns tidligere klage («løber stærkt og sænker farten til sidst») går netop på sådan en hale. E holder tempoet jævnt (1,1–1,2).
- **Korte enkeltpakke-synteser** bestemmes af gulvet (48 tegn/s), som også skaleres: 65 % giver ca. 31 tegn/s, så 140 tegn tager ca. 4,5 s. Det er ikke ændret; gulvet kunne holdes uskaleret, men det er ikke afprøvet.

## 4. Afprøvning i fart-lab (én strøm ad gangen)

`fart-lab.html`: **én** tekststrøm i normal samtalebredde (820 px), samme tekst, leveringsplan, typografi og faktiske `MarkdownRenderer` som pacer-lab; ordfaden følger den faktiske visningshastighed.
Vælg **variant** (D / E), **hastighed** (100 / 80 / 65 %) og **regulering** (uændret / afdæmpet), eller slå **Blind hastighed** til (tilfældig af de tre, skjult til du afslører den). Vurdér «Naturlighed» 1–5; «Kopiér vurderinger» giver JSON.
Forslag til rækkefølge: **E 100 → E 80 → E 65**, så **D 100 → D 80 afdæmpet → D 65 afdæmpet**; vurdér hver blindt mindst to gange (nu giver «Gentag» samme forløb).

## 5. Verifikation

`fart-lab.verify.mjs` (rigtig Chromium): **14 af 14 bestået**, bl.a. én strøm, bredde 820 px, 65 % er langsommere end 100 % (D: 8,8 → 10,1 s uændret / 12,6 s afdæmpet; E: 8,6 → 11,8 s), samme tekst ved alle hastigheder,
en gentagelse med samme indstilling giver samme visningstid (8826 / 8839 ms), blind hastighed skjuler og afslører, vurdering gemmes. Simulering og live-kørsel stemmer (E ved 65 %: 11,6 s i begge).

## 6. Begrænsninger og åbne spørgsmål

- Hastighedsforsøget er en simulation med planlagte leveringer; det siger ikke, hvilken indstilling der *føles* roligst. Det afgør den visuelle prøve.
- «Afdæmpet» er min definition (buffer × fart); andre måder at slække forsinkelsesgrænsen på er ikke afprøvet.
- Forsinkelsen på 4–6 s ved 65 % er en reel pris og en beslutning for dig; ingen kunstig forkortelse er indført.
- Kildeestimat-hypotesen er stadig åben (uregelmæssig levering ændrer ikke hastighedsforholdet mærkbart her, men estimatet kan stadig dominere regulatorerne).
- Dev-build af React; Soft er en branch, ikke det der kører hos dig (se `2026-12-01-pacer-kandidater.md` §0).

## 7. Kørsel

```bash
cd apps/jarvis-desk
node src/harness/pacer-isolation/fart.sim.mjs /tmp/fart.json          # tabellerne
npx vite --port 5391 --strictPort                                      # → /src/harness/pacer-isolation/fart-lab.html
CH=<Chromium> node src/harness/pacer-isolation/fart-lab.verify.mjs /tmp/fart-skaermbilleder
```
