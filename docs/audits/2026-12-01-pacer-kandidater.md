# Pacer-kandidater: setpoint, henfaldende hukommelse, opstartsrampe og tidskonstanter (1/12-2026)

**Status: målt og dokumenteret; ingen kandidat er valgt og intet er ændret i produktionen.** Formålet er at give et
evidensgrundlag, så en kandidat kan vælges bagefter ved at se den (pacer-lab). Chat Mode er uændret og bruges som
referencen. Foldet og rundelinjens livscyklus er separate opgaver og er ikke berørt.

## 0. Hvilken pacer bruger den aktuelle Desk-build? (verificeret, ikke antaget)

Jeg har ikke blandet Soft-branchen, main og den installerede klient; her er hvad der er læst, hvorfra:

| spørgsmål | svar | kilde |
|---|---|---|
| Installeret fil | `~/Applications/J.A.R.V.I.S.AppImage`, 181 MB, ændret **1/12 13:12** | `ls` |
| Version i den | **0.6.466** | `package.json` i `resources/app.asar` (udpakket uden at starte appen) |
| Pacer-kode i bundlet | **main's** (`indh:` fra `paceRate.ts`); **ingen** Soft (`previousWindowHadGrowth`, `windowPackets`, `catchUpRate` findes ikke) | tekstsøgning i `dist/assets/index-*.js` |
| Livscyklus | rettelsen fra 30/11 (`data-code-lifecycle`, `data-round-state`) er med | samme |
| Kørende instans | **én** Electron-instans, pid 2366616, startet **1/12 14:45:58**, mount `.mount_J.A.R.phAnJz` = 0.6.466 | `ps`, `/proc/<pid>/exe` |
| Profil | `~/.config/J.A.R.V.I.S.` (ændret i dag). `~/.config/Jarvis` og `~/.config/jarvis-desk` er fra juni/juli og er **ikke** den aktive | `ls`, `electron/main.ts:106` |
| Ældre instanser | tre gamle mounts (app.asar fra 28/11 19:53, 28/11 21:35, 29/11 09:54) har **ingen** Electron-processer; kun AppImage-wrappers fra 28–29/11 hænger | `ps` |

**Konsekvens:** Code Mode i den installerede 0.6.466 bruger **Chat-hooket** (`useChatPacedBlocks`) hvis «Jævn tekststrøm» er slået til,
ellers **Code-standard** (`usePacedBlocks`); begge deler `paceRate.ts`. **Soft-uret findes kun på `codex/code-pacing-soft` og er ikke i
den installerede klient.** Kontrollen i dette forsøg (Soft) er altså *ikke* det, der kører hos dig i dag.

**Ikke verificeret:** (1) selve indstillingen `jarvis-desk:code-pacing` (`chat` = Jævn tekststrøm, ellers `code`) og `jarvis-desk:raekkevisning`
(`1`). LevelDB-blokkene er komprimerede, og fejlsøgningsporten (9223) svarede ikke; jeg har ikke presset på din kørende app. Aflæs den i
appen (Indstillinger → «Jævn tekststrøm») eller med `localStorage.getItem('jarvis-desk:code-pacing')` i DevTools. (2) Hvilken
build der kørte da du optog videoerne 1/12 13:16–13:22: den instans er lukket. Jarvis' svar i video 2 nævner «Desk 0.6.464», og 29/11
09:54-mounten svarer til den version, men det er et indicium. Appen kunne være startet før AppImage'en blev erstattet kl. 13:12.

## 1. Rettelse af min egen forsinkelses-metrik

`lag` talte også frames hvor intet ventede (pauser mellem synteser, pass-through). Det gav absurd høj forsinkelse i multi-syntese-planer
(7–8,5 s p95) og falsk 58–308 ms i pass-through-tilfældene i det forrige dokument (de er 0–183 ms). Metrikken er nu **ventetiden for det
ældste endnu ikke viste tegn, kun mens noget venter.** Alt er genberegnet; det forrige dokument er rettet med en rettelsesboks, og den
fejlbehæftede `soft.json` er bevaret som `soft.forkert-lag.json.gz`. Konklusionerne om rytme ændrer sig ikke.

## 2. Metode

**Kontrol** er den ægte `advanceCodePace` (Soft @ `5ec32ece8`). **Kandidat-motoren** (`candidates.mjs`) er en kopi med mekanismerne som flag og
kan køre i både Node og browser. Med alle flag fra giver den **bit-identisk** samme resultat som originalen: **118 kørsler, 107.410 frames,
0 afvigelser** (tjekket først i hver kørsel; afbryder ved én afvigelse).

**Kandidater** (alle simulerede, ingen produktionskode):
- **Setpoint (`SPxx`)**: regulér mod en bufferdybde `L` sekunders tekst: `rate = s + (pe − L·s)/τc`, `s = max(gulv, kildeestimat)`, nedre grænse
  `pending/3 s`; ingen ratchet. `SP03/06/10` = L 0,3/0,6/1,0 s, `τc` 1 s; `-t05`/`-t2` ændrer `τc`; `-f03/-f06` filtrerer den målte bufferdybde med en
  tidskonstant (så pakkesavtakken ikke bliver regulatorens fejl).
- **Henfaldende hukommelse (`M05/M1/M2/M4`)**: catch-up-tempoet relakserer kontinuerligt mod kildens aktuelle tempo med tidskonstant 0,5/1/2/4 s, også over korte tømninger.
- **Selvstændig opstartsrampe (`R1/R2/R1s`)**: smoothstep 0→1 over 1 eller 2 s efter en frisk start; `R1s` seeder desuden fra 70 % af forrige synteses tempo.
- **Glidningens tidskonstant (`G03/G06`)**: 0,3 / 0,6 s mod produktionens ca. 0,130 s.
Alle kombineret: **168 konfigurationer × 11 planer.**

**Planer** (`schedules.mjs`, deterministiske): korte synteser med pauser; gentagne impulser (400–1200 tegn) oven på 90 tegn/s; skiftende
kildetempo (trapper 100→300→100→500→100 og glidende drift 60→400→80); netværksjitter (uregelmæssig, stalls med hug, Poisson); fire agentiske
ture (videoernes former `kort`/`lang`, med og uden jitter).

**Metrikker:** CV, cv50 (50 ms-bins), **acceleration** (p95 af |Δtempo|/Δt, tegn/s²) og **deceleration** (største fald), **overshoot**
(andel af skridtets størrelse ud over målet), **settling** (±20 % af målet i 1 s), **stigetid til 50 %**, **genoprettelse efter impuls**
(første 2 s-vindue hvorfra tempoet er stabilt: cv på 500 ms ≤ 0,3 og middeltempo ±25 %), **hug-andel** (2 s-vinduer med cv50 > 0,7), **respons pr.
syntese** (første nye tegn, afløb fra sidste levering), forsinkelse middel/p95.

**Responsivitet er en begrænsning, ikke et mål.** To uafhængige grænser: **(a) Chat Modes egen forsinkelse** (rigtig hook, samme planer) er budgettet;
**(b) kontrakten fra `paceRate.ts`**: 100 tegn skal stadig rulle roligt, **> 1,9 s**. Uden (b) vinder de hurtigste kandidater på lag, men viser korte
synteser 2–3× hurtigere end både kontrol og Chat, altså reelt en anden oplevelse.

## 3. Resultater

Medianer over de 11 planer (lag/hale i ms). `ibudget` = antal planer hvor lag p95 ≤ Chats og hale ≤ Chats + 200 ms.

| konfig | 100 tegn (s) | lag p95 | hale | cv50 | acc | hug % | overshoot | settling | stige50 | genopr. | ibudget |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **K (Soft, kontrol)** | 2,08 | 2600 | 1479 | 0,83 | 192 | 28 | 0 | aldrig | 3425 | 5000 | 3/11 |
| **Chat Mode (ref.)** | – | 2424 | 2333 | 0,87 | 432 | 34 | – | – | – | – | 11/11 |
| M05 / M1 / M2 / M4 | 2,08 | 5141 / 4541 / 3591 / 3062 | 5997 … 3279 | 0,80–0,87 | 160 | 20–23 | 0 | aldrig | 1725–3125 | aldrig | 0/11 |
| SP03 | **1,28 ✗** | 1212 | 1533 | 1,03 | 256 | 43 | 0,05 | 1250 | 388 | 2250 | 9/11 |
| SP06 | **1,48 ✗** | 1450 | 1750 | 0,99 | 256 | 34 | 0,03 | 2000 | 425 | 3000 | 9/11 |
| SP10 | **1,72 ✗** | 1733 | 2083 | 0,90 | 208 | 29 | 0,01 | 3000 | 513 | 4250 | 9/11 |
| SP06-t2 | 1,70 ✗ | 2301 | 2879 | 0,75 | 192 | 28 | 0,02 | 3200 | 963 | 4500 | 6/11 |
| SP06-f06 | 1,07 ✗ | 1112 | 1147 | 1,02 | 256 | 38 | 0,16 | 1300 | 763 | 2250 | 10/11 |
| SP03-t05-f06 | 0,63 ✗ | 629 | 456 | 1,07 | 496 | 51 | 0,35 | 2100 | 313 | 1250 | 10/11 |
| K+R1 / K+R2 / K+R1s | 2,08 | 2631 / 2667 / 2609 | 1479–2100 | 0,8–0,99 | 160–192 | 25–29 | 0 | aldrig | 3388–3413 | 5000 | 2/11 |
| K+G03 / K+G06 | 2,08 | 2682 / 2812 | 1917 / 2100 | 0,8 | 176 / 144 | 27 / 23 | 0 | aldrig | 3488 / 3600 | 5000 / – | 3/11, 1/11 |

### 3.1 Hvad hver hypotese gør alene
- **Setpoint (hypotese 1)** er den eneste mekanisme med reel effekt: lag p95 falder 11–76 % (2600 → 629–2301 ms; de fleste 33–76 %), stigetiden går fra 3,4 s til 0,2–1,0 s, og genoprettelsen efter
  en impuls fra 5,0 s til 1,3–4,5 s. **Prisen:** mere ripple (cv50 0,75–1,09 mod 0,83; acc 192–496 mod 192) og overshoot (1–35 %), og den bryder den rolige kontrakt
  (≤ 1,72 s for 100 tegn). Kontrollen er i den stationære strøm *glattere* end setpoint-reglen: den kører helt konstant (198 tegn/s, buffer 215–298 tegn), mens setpoint svinger ±15 % fordi den
  reagerer på selve pakkesavtakken.
- **Henfaldende hukommelse (hypotese 2)** alene er **dårligere end kontrollen på alle responsivitetsmål** (lag p95 3,1–5,1 s, hale 3,3–6,0 s, 0/11 i budget) for en ubetydelig glathedsgevinst (cv50 ±5 %).
  Den fjerner en del af ratchetens hug (hug 20–23 % mod 28 %), men uden en bufferdybde-regulering falder tempoet til gulvet mellem pakkerne og køen vokser.
- **Selvstændig opstartsrampe (hypotese 3)** alene forbedrer **ikke** noget væsentligt (lag p95 2609–2667 mod 2600; acc 160–192; `R1s` forværrer cv50 til 0,99, `R2` forsinker første tegn med 567 ms). Den har værdi **kun i kombination** med setpoint: den holder starten rolig, så
  100 tegn stadig tager ≥ 1,9 s (se 3.2).
- **Tidskonstanter (§3.4)** filtrerer ikke pakkevariation; de forsinker.

### 3.2 Kombinationer, og afvejningen er reel
Ingen konfiguration er bedre end kontrollen på alle fem mål (lag, hale, cv50, acc, hug %): **0 af 167 dominerer kontrollen, og kontrollen dominerer 0 af 167**. Hver kandidat er en afvejning.
Med kontrakten «100 tegn > 1,9 s» (77 af 168 overholder den) består Pareto-fronten af:

| konfig | 100 tegn (s) | lag p95 | hale | cv50 | acc | hug % | overshoot | settling | stige50 | genopr. | ibudget |
|---|---|---|---|---|---|---|---|---|---|---|---|
| K (kontrol) | 2,08 | 2600 | 1479 | 0,83 | 192 | 28 | 0 | aldrig | 3425 | 5000 | 3/11 |
| **SP10+R1+G06** | 1,93 | **1450** | 1623 | 0,86 | **160** | 29 | 0,10 | 2250 | **913** | **3250** | 9/11 |
| **SP10+R2+G06** | 2,03 | **1521** | 1623 | 0,87 | **160** | 26 | 0,10 | 2250 | 888 | 3250 | 9/11 |
| SP06+R2+G06 | 1,93 | 1385 | 1356 | 0,93 | 192 | 34 | 0,13 | 1450 | 788 | 2750 | 9/11 |
| SP06-t2+R2+G06 | 2,00 | 2167 | 2574 | 0,74 | 144 | 24 | 0,07 | 2600 | 1363 | 4250 | 8/11 |
| M4+R2+G06 | 2,08 | 3067 | 3189 | 0,71 | 112 | 19 | 0 | aldrig | 3513 | aldrig | 0/11 |

- **SP10+R1+G06 / +R2+G06** halverer næsten lag p95 (−42 %), sænker acceleration 17 %, går fra aldrig-settlet til 2,25 s og fra 3,4 s til 0,9 s stigetid, **uden** at bryde den rolige kontrakt og med cv50 kun ca. 4 % højere end
  kontrollen. De er de mest *afbalancerede* kandidater i data, ikke nødvendigvis de bedste at se på.
- Kandidater med lag under ca. 1,3 s kræver mere ripple og/eller overshoot og bryder alle den rolige kontrakt (SP03/SP06 uden rampe).
- Den smoothe ende (M4+R2+G06: cv50 0,71, acc 112) er **langsommere end Chat** på alle planer (0/11).

### 3.3 Pr. plan (uddrag; hele tabellen i `kandidater-rapport.txt`)
| plan | | cv50 | acc | lag p95 | afløb | hug % |
|---|---|---|---|---|---|---|
| korte synteser | Chat | 1,15 | 320 | 2617 | 3133 | 57 |
| | K | 1,12 | 192 | 2600 | 3050 | 42 |
| | SP10+R1+G06 | 1,18 | 160 | 2017 | 2617 | 50 |
| gentagne impulser | Chat | 1,68 | **2288** | 2117 | 17 | 77 |
| | K | 0,80 | 688 | 2683 | 67 | 47 |
| | SP10+R1+G06 | 0,86 | 480 | 1767 | 117 | 41 |
| trapper 100→300→100→500→100 | K | 0,48 | 192 | 2767 | 67 | 0 |
| | SP10+R1+G06 | 0,69 | 224 | 1150 | 117 | 15 |
| netværksjitter, poisson | K | 0,83 | 1040 | 2453 | 1164 | 32 |
| | SP10+R1+G06 | **0,57** | **320** | 1503 | 1547 | 5 |
| netværksjitter, stalls og hug | K | 0,24 | 304 | 1883 | 1917 | 8 |
| | SP10+R1+G06 | 0,38 | 208 | 1450 | 1533 | 5 |

Chat Mode har den højeste acceleration på gentagne impulser (2288 tegn/s²), og den fungerer alligevel tilfredsstillende i brug. Det er en påmindelse om, at acceleration i sig selv ikke afgør oplevelsen.

### 3.4 Tidskonstantens betydning for filtreringen af pakkevariation
Glidningens tidskonstant (200 tegn/s; kontrol ellers). Første ordens lavpas dæmper pakkefrekvensen med `|H| = 1/√(1+(2πfτ)²)`:

| τ (s) | gain @100 ms-pakker | @500 | @900 | lag @100 | @500 | teori `|H|` @500 ms |
|---|---|---|---|---|---|---|
| 0,065 | 0,02 | 0,13 | 0,09 | 332 | 1128 | 0,77 |
| **0,13 (produktion)** | 0,07 | 0,14 | 0,09 | 399 | 1261 | 0,52 |
| 0,25 | 0,19 | 0,14 | 0,10 | 516 | 2065 | 0,30 |
| 0,5 | 0,38 | 0,19 | 0,12 | 767 | 2423 | 0,16 |
| 1 | 0,64 | 0,23 | 0,14 | 1237 | 2465 | 0,08 |
| 2 | 0,96 | 0,31 | 0,19 | 2111 | 2332 | 0,04 |

- Teorien lover stigende dæmpning ved 500 ms-pakker (`|H|` 0,77 → 0,04); **målt ændrer gain sig næsten ikke** (0,13–0,14 for τ ≤ 0,25) og **bliver dårligere** for store τ, mens forsinkelsen vokser kraftigt.
  **Glidningen filtrerer altså ikke pakkevariation i denne arkitektur, den forsinker kun.** Variationen dæmpes i kildeestimatet og bufferen, ikke i glidningen.
- Kildeestimatets vindue 0,3 → 0,6 → 1,0 s: gain ved 100 ms-pakker 0,07 → 0,35 → 0,65; ved 500 ms uændret ≈ 0,14. Længere vindue er ikke bedre.
- Filter på den målte bufferdybde (`-f03/-f06`) mindsker forsinkelsen en smule (1450 → 1112–1212 ms) men **øger overshoot** (0,03 → 0,16) og reducerer knap accelerationen (256 → 240–256).

### 3.5 Fundet om kildeestimatet
Ved Poisson-lignende levering rammer kildeestimatet op til **635 tegn/s** og dominerer *begge* regulatorer: kontrollen og to setpoint-kandidater viste i pacer-lab **identiske** tal. I uregelmæssig levering afgør
estimatoren rytmen, ikke bufferreguleringen. Det er en **hypotese**, ikke testet: en mere robust estimator (fx medianbaseret over flere pakker) kunne forbedre alle varianter. Den er ikke afprøvet.

## 4. Verificeret og hypotese

**Verificeret (målt, med fidelitetstjek):** (1) setpoint er den eneste enkeltmekanisme der forbedrer responsiviteten, på bekostning af ripple/overshoot; (2) henfaldende hukommelse alene
gør pacingen langsommere end Chat uden meningsfuld glathed; (3) opstartsrampen virker kun sammen med setpoint; (4) glidningens tidskonstant filtrerer ikke, den forsinker; (5) ingen konfiguration
dominerer kontrollen; (6) den rolige kontrakt udelukker 91 af 168 konfigurationer, inklusive de hurtigste.

**Hypoteser (ikke afprøvet):** robust kildeestimator; om ±15 % ripple og 10 % overshoot faktisk *ses* (kun den visuelle prøve kan afgøre det); om en kandidat med lavere forsinkelse end Chat føles bedre
eller blot hurtigere; hybrid mellem kontrollens stationære stabilitet og setpoints sporing.

## 5. Til den visuelle afprøvning

`pacer-lab` (`src/harness/pacer-isolation/pacer-lab.html`) viser den **samme leveringsplan** i alle kolonner samtidig: **Chat Mode (den rigtige hook)**, **K (kontrol)** og valgfri kandidater.
Standard: K, SP06-f06, SP06+G06, SP10+R1+G06, SP03-t05-f06. Den vigtigste sammenligning at se: **Chat, K og SP10+R1+G06** på «agentisk tur, kort-form», «gentagne impulser» og «netværksjitter: poisson».
Se også de **hurtige** kandidater (SP03-t05-f06) for at mærke, hvorfor kontrakten er der.

## 6. Begrænsninger

- Simulation på et fast 60 Hz-gitter (fase 0 i resultaterne); leveringerne er planlagte, ikke fanget fra din server. `stalls`/`poisson` er syntetiske modeller af jitter.
- Metrikkerne er proxyer. cv50 er følsom over for kvantisering ved lavt tempo, og «hug» er et mål for pakke-synkron rytme, ikke for dårlig oplevelse.
- Kontrollen er Soft på en branch, ikke det der kører hos dig (§0). Chat er kørt gennem den rigtige hook, men kun på de 11 planer.
- Konstanterne i kandidaterne (L, τ, T) er et grovt gitter, ikke optimeret; en finere søgning ville give andre punkter på fronten.
- Responsivitet måles som forsinkelse og afløb; **perceptuelle** forhold (fx om en hurtigere start føles uroligere) er ikke målt.

## 7. Kørsel

```bash
cd apps/jarvis-desk
SRC_LIB=<Soft-træets src/lib> npx vite-node src/harness/pacer-isolation/kandidater.sim.mjs /tmp/kandidater.json
PACER_SAET=kandidat PACER_OUT=/tmp/ref2.json npx vitest run src/harness/pacer-isolation/reference.maaling.test.tsx
node src/harness/pacer-isolation/kandidater.rapport.mjs /tmp/kandidater.json /tmp/ref2.json
npx vite --port 5391 --strictPort   # → /src/harness/pacer-isolation/pacer-lab.html
```
Rå resultater og den fulde rapport: `docs/audits/data/2026-12-01-pacer-kandidater/`.
