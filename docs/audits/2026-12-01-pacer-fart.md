# Hastighed adskilt fra regulering: D, E og H (fastholdt tempo) ved 100 / 80 / 65 % (1/12-2026)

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

`fart-lab.verify.mjs` (rigtig Chromium): **17 af 17 bestået** (inkl. H: 65 % er langsommere end 100 %, og vækst pr. sekund i de første 9 s er konstant, spredning 7 %). Oprindeligt 14 af 14, bl.a. én strøm, bredde 820 px, 65 % er langsommere end 100 % (D: 8,8 → 10,1 s uændret / 12,6 s afdæmpet; E: 8,6 → 11,8 s), samme tekst ved alle hastigheder,
en gentagelse med samme indstilling giver samme visningstid (8826 / 8839 ms), blind hastighed skjuler og afslører, vurdering gemmes. Simulering og live-kørsel stemmer (E ved 65 %: 11,6 s i begge).

## 6. Begrænsninger og åbne spørgsmål

- Hastighedsforsøget er en simulation med planlagte leveringer; det siger ikke, hvilken indstilling der *føles* roligst. Det afgør den visuelle prøve.
- «Afdæmpet» er min definition (buffer × fart); andre måder at slække forsinkelsesgrænsen på er ikke afprøvet.
- Forsinkelsen på 4–6 s ved 65 % er en reel pris og en beslutning for dig; ingen kunstig forkortelse er indført.
- Kildeestimat-hypotesen er stadig åben (uregelmæssig levering ændrer ikke hastighedsforholdet mærkbart her, men estimatet kan stadig dominere regulatorerne).
- Dev-build af React; Soft er en branch, ikke det der kører hos dig (se `2026-12-01-pacer-kandidater.md` §0).

## 8. Din tilbagemelding på D afdæmpet ved 65 %, og H (fastholdt tempo)

**Tilbagemelding:** D afdæmpet ved 65 % «starter sløvt, sætter hastigheden op efter ca. 5 s, og bremser til sidst i stedet for at holde strømmen». Det vil du have: ét tempo fra første til sidste tegn.

**Spor af D 65 % afdæmpet på den afsluttende besvarelse (tegn/s pr. 500 ms):** 30, 36, 50, 78, 110, 136, 154, 166, 176, 180, 184, 188, 188 … **så falder det** 186, 168, 140, 110, 84, 64, 48, 38, 34, 32 til gulvet (31 tegn/s), og de sidste ca. 100 tegn tager 3 s.
Det bekræfter alle tre iagttagelser, og det viser noget ekstra: **i midten kører D «65 %» faktisk med ca. 188 tegn/s, altså 100 %**, fordi reguleringen trækker tempoet tilbage mod kilden. Årsager: (1) starten er gulvet (31 tegn/s), og opstartsrampe, glidning og kildeestimat skal alle varme op; (2) i midten tvinger forsinkelsesgrænsen tempoet op til kildens; (3) når leveringen stopper, henfalder kildeestimatet, og tempoet falder mod gulvet, mens der stadig ligger tekst i bufferen.

**H (fastholdt tempo)** er en ny regulator med ét mål (`holdCfg` i `candidates.mjs`; ikke produktion):
- **Tempo = f × kildens tempo, målt som gennemsnit mellem ankomster over de seneste 4 s** (ikke pakke for pakke, og første pakke tæller som vinduets begyndelse, ikke som tilvækst). Før der er data nok (0,9 s) bruges 180 tegn/s som antagelse.
- **Tempoet låses:** det stiger blødt (højst 50 % over det låste pr. skridt), falder kun meget langsomt, og værdier under 60 % af det låste ignoreres, så leveringens slutning og et enkelt hug aldrig skifter tempoet. Derfor ingen bremse.
- **Start i tempo:** første tegn vises med f × antaget tempo, ikke fra gulvet; det eneste skift er den ene justering, når det første rigtige mål foreligger.
- **Eneste buffer-led: en blød forsinkelsesgrænse** `pending / 6 s`, som først bliver bindende, når køen overstiger 6 s tekst. Ingen catch-up under den.

| mål (65 %) | D afdæmpet | E | **H** |
|---|---|---|---|
| tempo, afsluttende besvarelse | 30 → 188 → 32 (pr. 500 ms) | 121 i snit, men langsom start (start/midte 0,43) | **117–124 hele vejen** |
| cv (afsluttende besvarelse) | 0,54 | 0,25 | **0,02** |
| start ift. midte | 0,24 | 0,43 | **0,96** |
| hale ift. resten (1 = jævn) | **0,46** | 1,20 | **0,99** |
| temposkift p95 (tegn/s pr. 250 ms) | 16 | 12 | **4** |
| faktisk hastighed ift. 100 % | 70 % | 72 % | **65 %** |
| forsinkelse p95 | 4,9 s | 4,3 s | 4,1 s |
| «uregelmæssig levering» forsinkelse p95 / maks | 4,3 / 5,6 s | 4,3 / 4,6 s | **7,2 / 8,3 s** |

- **På jævne, endelige tekster holder H præcis det, du bad om:** 65 % ≈ 122 tegn/s fra første til sidste tegn (CV 0,02), ingen pause (hul 0 ms), ingen aggressiv catch-up, ingen bremse. 80 % ≈ 141, 100 % ≈ 188.
- **Prisen** er forsinkelse (4,1 s p95 ved 65 %, uændret i størrelse mod D/E) og, i hakkende levering, mere: **7,2 s p95 og 8,3 s maks** i «uregelmæssig levering», fordi tempoet (f × gennemsnittet) ligger under leveringen i 25 s. Den bløde grænse (6 s) dæmper det, men fjerner det ikke.
- **Gentagne impulser og lange kontinuerlige strømme** går stadig mod kildens hastighed (97 % ved 65 %): forsinkelsesgrænsen tvinger det. Det er bevarelse, ikke en fejl.
- **Korte enkeltpakke-synteser** vises nu med ca. 115 tegn/s (140 tegn på 1,2 s), ikke med gulvets 31 tegn/s. Det er en ændring, du bør se: det er hurtigere end før for korte tekster og bryder den rolige kontrakt (100 tegn > 1,9 s).

**Fund undervejs i min egen implementering:** (1) en første version låste estimatet til 0, når en kort syntese kun havde én pakke, og tempoet hang på minimum i op til 37 s; (2) estimatet medregnede tekst fra tidligere synteser; (3) en vindue-baseret måling undervurderede hakkende levering (forsinkelse 14–19 s). Alle tre er rettet, og simuleringen er kørt om.

**Afprøvning:** `fart-lab` har nu en tredje variant, **H (fastholdt tempo)**. Prøv **H 100 → 80 → 65** på «Afsluttende besvarelse, jævn» og de længere synteser; se især, om tempoet føles konstant, og om de korte synteser føles for hurtige.

## 7. Kørsel

```bash
cd apps/jarvis-desk
node src/harness/pacer-isolation/fart.sim.mjs /tmp/fart.json          # tabellerne
npx vite --port 5391 --strictPort                                      # → /src/harness/pacer-isolation/fart-lab.html
CH=<Chromium> node src/harness/pacer-isolation/fart-lab.verify.mjs /tmp/fart-skaermbilleder
```
