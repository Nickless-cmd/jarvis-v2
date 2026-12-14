# Pacer-isolering: grundrytme, backlog-regulering og acceleration (1/12-2026)

**Status: målt, ingen produktionsændring.** Opfølgning på åbent problem 1 i
`2026-12-01-code-kontinuitet-baseline.md` («hastighedsvariation ×2–3 ved jævn indgående tekst»).
Målingen er en baseline, ikke en accepttest. Foldet, rundelinjen og dobbelteksponeringen er
**ikke** behandlet her: de afventer den nye video.

> **RETTELSE (1/12-2026, senere).** Forsinkelses-metrikken talte også frames hvor intet ventede (pauser mellem pakker,
> pass-through). Det gav falsk forsinkelse på **58–308 ms** i pass-through-tilfældene; de er i virkeligheden **0–183 ms**.
> Tallene nedenfor er rettet og genberegnet. Stationære backlog-tilfælde (1–3 s) og alle konklusioner om rytme (CV, cv50, gain,
> ratchet-varighed) er uændrede; konklusionen om at pacingen er «reelt væk» i pass-through er blot skarpere. Se
> `2026-12-01-pacer-kandidater.md` §1. Den oprindelige, fejlbehæftede `soft.json` er bevaret som `soft.forkert-lag.json.gz`.

## 0. Hvilke pacere, og hvad «Soft» betyder her

Der findes tre fremvisningsure; jeg har målt alle tre gennem samme leveringsplaner:

| navn her | kode | hvad |
|---|---|---|
| **Soft** | `advanceCodePace` i `codePaceClock.ts` på `codex/code-pacing-soft` @ `5ec32ece8` | Code-pacerens omskrevne ur. **Findes ikke på main.** |
| **Chat** | `useChatPacedBlocks` + `paceRate.ts` på `origin/main` @ `9cc8ff163` | Chat Modes eget lag; også det Code bruger med «Jævn tekststrøm». **Reference, uændret.** |
| **Code-standard** | `usePacedBlocks` + `paceRate.ts` på main | Code Modes nuværende standard (33 ms-tick). |

Antagelsen «Soft = branchens `advanceCodePace`» følger af, at du sammenligner med Chat som
reference. Hvis du mente noget andet, er det det første der skal rettes.

## 1. Instrument

- **Soft** er en ren funktion og simuleres eksakt: samme rAF-løkke som `usePacedBlocks` (60 Hz,
  `shown += step`, løkken stopper når alt er vist og genstartes af næste levering).
- **Mekanismerne adskilles** ved at køre en *kopi* af funktionen med flag. Kopien er kun en gyldig
  lineal, hvis den med produktionsindstillingerne giver identisk resultat som originalen:
  **96 kørsler, 59.607 frames, 0 afvigelser.** Tjekket kører først i hver kørsel og afbryder ved
  én afvigelse. (En tidligere måling i repoet genskabte pacerens regel i hånden og målte sin
  egen fejl; derfor dette tjek.)
- **Chat og Code-standard** køres gennem de **rigtige hooks** (`reference.maaling.test.tsx`),
  ikke gennem en genskabt regel. Alle 24 planer nåede hele teksten.
- **Leveringsplaner** (`schedules.mjs`) er deterministiske data: jævn levering (100/200/400 tegn/s i
  100 eller 500 ms-pakker), uregelmæssig (~200 tegn/s), rate-trin 60→300→60, dump, impuls efterfulgt af
  jævn strøm, og fire realistiske syntese-profiler.
- **Metrikker** (`metrics.mjs`): CV = std/middel af tegn/s i 250 ms-vinduer; **gain = CV_ud / CV_ind**
  (< 1 absorberer, > 1 forstærker); forsinkelse = tid fra et tegn blev leveret til det blev vist;
  `cv50` = CV i 50 ms-bins (fanger burst-karakter, som 250 ms skjuler); 500 ms-tempokurver.

## 2. Resultat A — i stationær jævn strøm absorberer Soft; variationen ligger andre steder

| levering | pacer | CV ud | gain | forsinkelse middel / p95 (ms) | cv50 |
|---|---|---|---|---|---|
| 100 tegn/s, 500 ms-pakker | **Soft** | 0,11 | 0,11 | 991 / 1250 | 0,11 |
| | Chat | 0,17 | 0,17 | 1897 / 2467 | 0,25 |
| | Code-std | **0,99** | **0,99** | 38 / 198 | **2,56** |
| 200 tegn/s, 500 ms-pakker | **Soft** | 0,14 | 0,14 | 1261 / 1550 | 0,14 |
| | Chat | 0,18 | 0,18 | 1977 / 2467 | 0,25 |
| | Code-std | **0,99** | **0,99** | 73 / 297 | **1,78** |
| 200 tegn/s, 100 ms-pakker | **Soft** | 0,01 | 0,07 | 404 / 450 | 0,02 |
| | Chat | 0,17 | 0,86 | 2397 / 2950 | 0,19 |
| | Code-std | 0,18 | 0,91 | 16 / 31 | 0,91 |
| uregelmæssig ~200 tegn/s (ind-CV 1,2) | **Soft** | 0,20 | 0,17 | 2243 / 2789 | 0,20 |
| | Chat | 0,26 | 0,22 | 1785 / 2309 | 0,35 |
| | Code-std | 0,89 | 0,74 | 73 / 190 | 1,65 |
| rate-trin 60→300→60 | **Soft** | 0,62 | 0,78 | 1253 / 2767 | 0,68 |
| | Chat | 0,59 | 0,74 | 1322 / 2750 | 0,67 |
| | Code-std | 0,81 | 1,02 | 28 / 61 | 1,97 |

- **Soft og Chat absorberer** pakkerytmen (gain 0,07–0,22); **Soft har lavere forsinkelse end Chat**
  (1,0–1,3 s mod 1,9–2,4 s ved 500 ms-pakker; 0,4 s mod 2,4 s ved 100 ms-pakker).
- **Code-standard gengiver serverens pakkerytme** (gain ≈ 1, cv50 1–2,6): hver pakke vises på ca.
  100–200 ms og så står den. Lav forsinkelse, men ingen udjævning.
- **Variationen «×2–3» findes derfor ikke i den stationære strøm hos Soft.** Den sidder i overgangene (resultat B).

## 3. Resultat B — den observerede variation er opstarten, og den har tre uafhængige bidrag

Tempo (tegn/s) i 500 ms-bins fra første levering, 1000 tegn leveret som 10 pakker à 100 tegn / 500 ms
(ankomsttempo 200):

| | 0,0 | 0,5 | 1,0 | 1,5 | 2,0 | 2,5 | … | afløb |
|---|---|---|---|---|---|---|---|---|
| Soft | 48 | 56 | 116 | 194 | 198 | 198 | … 198 | stopper brat |
| Chat | 48 | 110 | 122 | 138 | 144 | 144 | … 174 → 132 → 108 | 3 s hale |
| Code-std | 150 | 240 | 200 | 200 | 200 | 200 | … 200 | stopper brat |

Soft og Chat starter i gulvet (48) og når først efter 1,5–2,5 s ankomsttempoet, altså en **rampe på ×3,5–4**.
Det er den variation, der opleves som «hastighedsskift», ikke jitter i strømmen.

**Ablation (kopien, alle 8 kombinationer af tre mekanismer; `k` = kilde-estimat, `b` = backlog, `g` = glidning):**

| | tempo i 500 ms-bins | tid til 90 % | CV hele | slut |
|---|---|---|---|---|
| kun gulv (`---`) | 48 48 48 48 … | aldrig | 0,05 | 20,8 s |
| kun kilde (`k--`) | 48 48 **138 148 64** 52 54 52 … | 1,2 s | 0,40 | 18,5 s |
| kun backlog (`-b-`) | 48 60 82 104 118 132 144 154 … 168 | aldrig | 0,30 | 7,5 s |
| kilde + backlog (`kb-`) | 48 60 152 200 200 … | 1,2 s | 0,33 | 5,9 s |
| **produktion (`kbg`)** | 48 56 116 194 198 198 … | 1,4 s | 0,34 | 6,0 s |

Mekanismernes selvstændige bidrag (Shapley over de tre; grundlinje = kun gulv; positivt = øger):

| mål | levering | kilde | backlog | glidning |
|---|---|---|---|---|
| CV, hele syntesen | 500 ms-pakker | **+0,18** | +0,10 | 0,00 |
| | 100 ms-pakker | +0,02 | **+0,14** | 0,00 |
| CV, stationær | 200 tegn/s, 500 ms | +0,18 | −0,03 | −0,01 |
| | 400 tegn/s, 500 ms | **+0,37** | **−0,21** | −0,02 |
| | rate-trin | +0,15 | **+0,47** | +0,01 |
| største hop mellem naboværdier (tegn/s) | 400 tegn/s, 500 ms | +188 | −6 | **−30** |
| forsinkelse p95 (ms) | jævne planer og uregelmæssig | −359…−13734 | **−11150…−26572** | +6…+83 |

- **Grundrytmen (48 tegn/s)** giver ingen variation, men **ubegrænset forsinkelse**: 17–29 s p95 på 20 s levering.
- **Backlog-reguleringen** (`pending/3 s`) er en *langsom, glat rampe* uden overshoot (tidskonstant ≈ 3 s). Den er
  hele grunden til, at forsinkelsen er begrænset, og den skaber rampen ved tætte pakker.
- **Kilde-estimatet** giver den *hurtige* rampe, men er **støjende på tynde pakker**: alene giver det 138 → 148 → 64
  (det skifter mellem «vedvarende kilde» og «isoleret pakke» og henfalder med halveringstid 0,1 s pr. vindue). Støjen
  vokser med ankomsttempoet (+0,04 ved 100, +0,18 ved 200, +0,37 ved 400 tegn/s) og dæmpes af backloggen (−0,21).
- **Glidningen** bidrager **0,00** til variationen og forsinker kun ca. 100–125 ms. Dens tidskonstant er ≈ 133 ms
  (`PACE_GLIDNING` 0,12 pr. frame), altså **kortere end både pakkeperioden (500 ms) og estimatvinduet (300 ms)**, så
  den kan ikke filtrere estimatets støj. Den dæmper kun det største hop (−30 tegn/s ved 400 tegn/s).

*Forbehold:* tid til 90 % har ingen defineret grundlinje (gulvet når aldrig 90 %), så Shapley er ikke angivet for den.
CV mod grundlinjen «kun gulv» (CV = 0) tæller *nødvendig* sporing af kilden som variation; derfor læses tabellen sammen med
forsinkelsen, ikke alene.

## 4. Resultat C — ratchetens hukommelse

**Hvad ratchetten er** (`codePaceClock.ts`): `catchUpRate = max(catchUpRate, pending / 3 s)` — den kun *stiger*. Den
nulstilles kun når pacer har været tom ≥ 300 ms (`settled`), og ved korte tømninger *bevares* den bevidst
(«a brief buffer drain is not a new synthesis»).

**Impuls (B tegn ved t = 0) efterfulgt af en jævn strøm i 40 s, produktion:**

| impuls | ratchet-niveau (= B/3 s) | efter 40 s |
|---|---|---|
| 300 | 100 tegn/s | uændret |
| 600 | 200 | uændret |
| 1200 | 400 | uændret |
| 2400 | 800 | uændret |

**Hvor længe påvirker den?** Så længe pauserne mellem pakkerne er kortere end 300 ms *efter tømning*. Det er en knivsæg:

| efterfølgende strøm (impuls 1200) | ratchet efter 40 s | forsinkelse | cv50 |
|---|---|---|---|
| 60 tegn/s, 100 / 250 ms-pakker | **400, varig** | 0 / 17 ms | **1,0 / 2,0** |
| 60 tegn/s, 400 / 600 ms-pakker | nulstillet (48–60) | 445 / 987 ms | 0,03 / 0,08 |
| 120 tegn/s, 250 / 400 ms-pakker | **400, varig** | 33 / 58 ms | **1,33 / 1,42** |
| 120 tegn/s, 600 ms-pakker | nulstillet | 2366 ms | 0,07 |
| 250 tegn/s, 100–600 ms-pakker | **ca. 400–408, varig** | 25–183 ms | 0,6–0,78 |
| 400 tegn/s, alle pakkestørrelser | ≈ 423 (≈ ankomsten) | 1170–1703 ms | 0,02–0,11 |

- **Mekanismen:** ligger ratchetten (B/3) *over* ankomsttempoet, tømmes hver pakke på få frames. Pausen er så
  `gab − tømmetid`; er den under 300 ms, nulstilles intet. **Fra da af vises hver pakke som et hug** (cv50 1–2, op
  til 15–20 tegn i én 50 ms-bin), og pacingen er reelt væk: forsinkelsen er næsten nul (0–183 ms). **Er pausen over 300 ms,
  forsvinder hukommelsen.** Samme impuls kan altså give varig eller ingen effekt alt efter pakkekadencen.
- **Aldrig tom buffer:** ligger ankomsten på eller over ratchetten (400 tegn/s), er ratchetten *harmløs*: tempoet er
  glat (cv50 0,02–0,11) og forsinkelsen 1,2–1,7 s i stedet for ca. 3,0 s uden hukommelse. Her virker ratchetten som en
  tilfældig *forsinkelsesgrænse*.
- **Uden hukommelse** (`pending/3` genberegnet hver frame) er forsinkelsen i ligevægt **≈ 3 s** (`PACE_CATCH_UP_SECONDS`)
  uanset tempo: den proportionale regulering har ingen mål for bufferdybde, kun en tidskonstant.
- **`ingen-bevarelse`** (nulstil ved hver tømning, men behold ratchetten ellers) er glat og lav-forsinkelse for 100–250 ms-
  pakker (cv50 0,01–0,2, 46–109 ms), men giver 2,5–2,7 s forsinkelse ved 400–600 ms-pakker.
- Diagnostikvarianten *henfald 1 s* (kun til at se følsomheden) opfører sig som «uden hukommelse».

### Sammenligning med Chat som reference (rigtige hooks, samme impuls)
Chat og Code-standard viser *også* hug efter en impuls (cv50 1–3,3, forsinkelse 0–45 ms ved 60–120 tegn/s), selv
om de nulstiller straks ved tom buffer (`naesteRate` returnerer `startPace()` ved `pending <= 0`). Det er altså **ikke**
ratchet-bevarelsen, der forklarer Chat/Code-hugget. **Hypotese, ikke isoleret:** den 0,3 s-ankomstmåling, der
overvurderer sparsomme pakker (størrelse/0,3 s i stedet for størrelse/pakkeafstand), løfter raten til burst-tempo ved
hver pakke (`paceRate.ts:390`). Den kræver en ablation af `naesteRate` gennem de rigtige hooks (`vi.mock`); ikke kørt.

## 5. Det der er verificeret, og det der er hypotese

**Verificeret (målt med fidelitetstjek eller rigtige hooks):**
1. I stationær jævn strøm absorberer Soft (gain 0,07–0,17) og har lavere forsinkelse end Chat.
2. Den observerede ×3,5–4 variation er **opstartsrampen** (gulv → ankomsttempo, 1,5–2,5 s) og slutafløbet.
3. Rampen har tre uafhængige årsager: backlog (langsom, glat), kilde-estimat (hurtig, støjende på tynde pakker),
   glidning (ingen betydning).
4. Ratchetten er varig, så længe `gab − tømmetid < 300 ms`; niveauet er B/3 s; og den kan gøre pacingen til et hug-per-pakke-mønster.
5. Uden hukommelse ligger forsinkelsen i ligevægt på ca. 3 s.

**Hypoteser (ikke testet):**
- Chat/Code-hugget efter impuls kommer fra ankomstvinduets overvurdering, ikke fra ratchetten.
- Tre principper kan give en stabil rytme, der *absorberer*: (a) regulér mod en **målt bufferdybde** (en setpoint-forsinkelse)
  i stedet for et henfaldsløst `pending/3`; (b) lad hukommelsen **henfalde mod kildens estimerede tempo** i stedet for at
  være en rå spids; (c) skil **opstartsrampen** fra kilde-sporingen. **Ingen er implementeret eller simuleret.**

## 6. Begrænsninger

- Simulationen kører på et fast 60 Hz-gitter med fase 0; fase- og jitter-følsomhed er kun afprøvet i fidelitetstjekket,
  ikke i resultaterne. Leveringer sker på det planlagte tidspunkt (ingen netværksjitter ud over plan 5).
- **Metrikkerne er proxyer for «naturlig».** Der er ingen brugerundersøgelse. CV, gain og cv50 siger noget om stabilitet og
  absorption, ikke om hvad der læses behageligt. cv50 er følsom over for kvantisering ved lavt tempo (48 tegn/s = 2,4 tegn pr. 50 ms).
- Soft er målt på **branchen**, ikke i produktion; Chat og Code-standard på main. Constanterne (3 s, 300 ms, 0,12, 48) er læst af koden.
- Shapley antager, at de tre mekanismer kan slås fra uafhængigt. «Backlog fra» sætter også bevarelsen fra.
- Den rå 250 ms-vindue-metrik skjuler burst-karakter; derfor cv50.

## 7. Kørsel

```bash
cd apps/jarvis-desk
# Soft (ren funktion, branchens kode):
SRC_LIB=<sti til Soft-træets src/lib> npx vite-node src/harness/pacer-isolation/soft.sim.mjs /tmp/soft.json
# Chat og Code-standard (rigtige hooks, main):
PACER_OUT=/tmp/ref.json npx vitest run src/harness/pacer-isolation/reference.maaling.test.tsx
node src/harness/pacer-isolation/rapport.mjs /tmp/soft.json /tmp/ref.json
```

Rå resultater: `docs/audits/data/2026-12-01-pacer-isolation/` (manifest, SHA-256).
