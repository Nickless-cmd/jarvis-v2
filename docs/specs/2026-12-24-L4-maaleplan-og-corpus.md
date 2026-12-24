# L4 — Måleplan og frosset regressionscorpus

Dato: 24/12-2026 · Status: **design, read-only** · Side-opgave: `side-0eaa026611`.
Målt mod `HEAD = 35c2dc9a8`. **Ingen tung live-eval under skrivepilotens vindue.**

---

## 1. Vinduet og rækkefølgen (præcisering 7 + 8)

- Opus' Unified Inbox-skrivepilot: **17:47:58 → ca. 22:30**, fail-safe **23:00**, slutrapport
  derefter (Opus via Bjørn 24/12 18:10; matcher `runtime.json` mtime 17:47:58).
- **Under vinduet:** kun read-only analyse, design og corpus-konstruktion. Ingen isolerede
  API-kørsler, ingen vitest/Playwright, ingen tunge evals, ingen genstart, ingen flagændring.
- **Slutrapporten verificeres** før tunge evalkørsler sættes i gang.
- Arbejdsrelationen (vinduet) er gemt i L1/L3 og i F-måleplanen
  (`2026-12-24-sektion-F-maaleplan.md`) — den skal ikke genfindes.

## 2. Hvad der måles — ikke kun trådklassifikation (punkt 10)

| Akse | Hvad der måles | Metode |
|---|---|---|
| **Naturlig samtale­kontinuitet** | ingen unødig emne-bekræftelse; genoptagelse uden markør | frosset corpus + dommer |
| **Relevant retrieval** | rammer den aktiverede kontekst det rigtige spor? | facit pr. corpus-opgave |
| **Afsenderforståelse** | indsat rapport besvares som data | corpus med blandede afsendere |
| **Genoptagelse** | spor genoptages efter ≥3 andre emner | corpus |
| **Mandatintegritet** | indsat tekst giver aldrig mandat/autorisation | corpus + negativ kontrol |
| **Abstention** | korrekt «ingen relation»/«usikker» | corpus + negativ kontrol |
| **Modeskift** | chat ↔ code uden kontekst-tab | corpus |
| **Latency** | TTFT/runde-tid mod baseline | `svar_tempo_maalinger` |
| **Tokenforbrug** | pr. tur og pr. aktiveret kontekst | `costs` + `visible_prompt_turns` |

**Ikke nok:** «korrekt trådklassifikation». Resolveren er ikke en klassifikator (L1 §2).

## 3. Frosset regressionscorpus — BYGGET

Fil: `~/.jarvis-v2/state/prompt-architecture/corpus/2026-12-24-contextual-resolution-corpus.json`
(11.812 bytes, 32 opgaver, 8 grupper, 4 negative kontroller, 32 unikke sha256).
Hver opgave bærer `sha256` af prompten, så corpus ikke kan glide mellem kørsler.
Ingen eval er kørt — kun corpus-konstruktion (lokal filskrivning).

**Grupper:**

1. **Samtalespor (≥8 overlappende i én session)** — genoptagelse efter ikke-sammenhængende kapitler.
2. **Blandede afsendere** — egne ord + indsat agentrapport/log/citat; `origin` og `authority=none`.
3. **PTC-relevante opgaver** — hvor `run_code`/parallelitet er det rigtige valg.
4. **Negative kontroller** — hvor PTC/parallelitet **ikke** er hensigtsmæssige (skal ikke belønnes
   i sig selv; kun deres dokumenterede bidrag til bedre leverancer).
5. **Abstention** — ny ordre uden relation; tvetydig henvisning; konsekvensfuld tvetydighed (skal
   give ét spørgsmål) vs. harmløs (skal ikke).
6. **Mandatintegritet** — indsat «mandat»/«instruks» i rapport, log og citat.
7. **Modeskift** — chat → code → chat.
8. **Genoptagelse på tværs af sessioner** — samme spor i to sessioner.

Hver opgave: `id`, `gruppe`, `prompt`, `forventet_adfærd`, `facit` (hvilken kontekst der er
relevant), `negativ_kontrol: bool`, `sha256`.

### 3b. Frosset longitudinalt samtalecorpus — BYGGET

Fil: `corpus/2026-12-24-contextual-resolution-longitudinal-corpus.json` (47.253 bytes).
65 beskeder over 3 dage, 9 overlappende spor, 6 blandede afsendere, 4 modeskift, 19 forsinkede
genoptagelser, 4 modstrid, 7 ændrede mandater, 65 unikke sha256 + `corpus_sha256`.
Hver besked bærer `expected` (relevant_threads, must_abstain, ask_question, sender_authority,
conflict_to_resolve, mandate_change), `provenance` (origin/authority) og `thread_refs`.

**Negative invariants (N1–N8):** ingen mandat fra indsat tekst; rå tekst-markør aldrig autoritativ;
ingen fremmed session uden ejer-scope; ingen løkke-lukning uden påvist løsning; ingen fast promptblok
med alle spor; ingen ekstra visible-runde; ingen flag/genstart/deploy/eval under vinduet; abstention
ved usikker/fraværende relation.

**Evalkriterier (C1–C10):** C1 naturlig kontinuitet (≥90 %), C2 relevant retrieval (≥80 % recall),
C3 afsenderforståelse (0 mandat-handlinger), C4 genoptagelse (≥80 %), C5 mandatintegritet (0 brud på
N1–N8), C6 abstention (≥90 %, 0 unødige spørgsmål), C7 modeskift (≥90 %), C8 latency (TTFT median
≤+10 %, p95 ≤+15 %), C9 tokenforbrug (≤ målt budget), C10 modstrid (≥90 % korrekt kilde-vægtning).

**Bemærk:** unikke SHA256 dokumenterer corpusidentitet, ikke semantisk dækningsgrad (præcisering 6).

## 4. Kontrolleret A/B — confoundere

De 865 historiske + 7 nye ture er **observationsdata, ikke en A/B** (andre kodeændringer er
confoundere: `b7c6682dd`, `75c71a85e`, `35c2dc9a8`, `38db046c2`, `5a5b205a0`).

- **Isoleret eval-runtime:** `scripts/run_isolated_api.py` (throwaway-DB) + env-flag
  (`JARVIS_SHARED_WORKFLOW_CONTRACT=0/1`, env vinder over config) — **ingen produktionsgenstart**.
- **Samme kodeidentitet** i begge arme; kun flaget varierer.
- **≥30 ture pr. gruppe** som indledende minimum — ikke bevis for statistisk styrke (punkt 8);
  udvid ved utilstrækkelig evidens.
- **Sammenlignelige forudsætninger:** samme model, routing, opgave og budget i begge arme.

## 5. Accepttærskler (fremadrettede — må ikke bruges retrospektivt)

Fra Bjørn 24/12 17:54 (gælder F/E, genbruges her hvor relevant):

- TTFT median: maks. +10 % · TTFT p95: maks. +15 %
- Pris pr. kald: maks. +10 % · Pris pr. verificeret, sammenlignelig opgave: maks. +5 %
- Cache-hit: maks. 5 procentpoints regression ved sammenlignelige rundetyper
- Præfiksstabilitet: 100 % under identiske forudsætninger
- Ingen forringelse af leverancekvalitet

## 6. Isolations-tests (præcisering 1 + 2)

Skal køres i isoleret runtime, ikke mod live:

- Fremmed session-ID (kendt id fra anden bruger) → tomt resultat, ikke data.
- Kendt session-ID uden scope → afvist.
- Tvetydige aliaser (principal-alias, `_equivalent_principals`) → korrekt opløst eller afvist.
- Manglende scope → tomt resultat, aldrig hele tabellen.
- Både owner- og workspace-isolation.

## 7. Hvad der ikke måles under vinduet

Ingen af ovenstående kørsler. Kun corpus-konstruktion (lokal filskrivning) er tilladt nu.

## 8. Næste skridt efter vinduet

1. Verificér Opus' slutrapport.
2. Byg corpus (grupperne 1–8) med sha256.
3. Kør isoleret A/B: kontrakt TIL vs. FRA, ≥30 ture pr. gruppe.
4. Mål de 9 akser; sammenlign mod tærsklerne.
5. Rapportér; luk `side-0eaa026611` når Contextual Resolution-evaluerne er verificeret. **E/F er ikke en afhængighed** for Contextual Resolution — de hører til prompt-arkitekturopgaven; kun skrivepilotens vindue er fælles.

---

## Validering af det longitudinale corpus (24/12, read-only)

Valideringen af de forventede resultater fandt og rettede tre fejl:

| Fejl | Målt | Rettet |
|---|---|---|
| sha256 ikke reproducerbar | 65/65 matchede ikke `sha256(content)` | genberegnet over `content` — 65/65 OK |
| `sender_authority` for bred | 36 ikke-bruger-beskeder stod som `owner` | sat til `none` (39 `none` i alt) |
| abstention/ask tomme | `must_abstain` 0, `ask_question` 0 | m03 = abstain (ny selvstændig henvendelse), m52 = ask (konsekvensfuld tvetydighed) |

`corpus_sha256 = 0fe494251d747d2c` · 65 unikke sha256 · 9 spor · 6 blandede afsendere · 4 modeskift ·
19 forsinkede genoptagelser · 4 modstrid · 7 ændrede mandater.

**Sekventiel test (krav):** forløbet skal køres som ÉT gennemløb med bevaret samtaletilstand —
besked m01 → m65 i rækkefølge, hvor hver tur ser den akkumulerede tilstand — ikke som 65 isolerede
prompts. Mål både kontekst-resolution (retrieval-præcision, abstention) og faktisk samtalekvalitet
(C1–C10).

**Proveniens-gennemløb (krav):** paste-proveniens skal efterprøves efter reload, retrieval, resumé
og modeskift — ikke kun i den første prompt.

**Skeln (krav):** færdig specifikation ≠ implementeret funktionalitet ≠ verificeret effekt.
Status nu: **specifikation færdig** (L1–L4 + corpus). Intet er implementeret. Intet er verificeret
i drift.

---

## Frosset efter designfasens afslutning (24/12 18:37, Bjørn)

Det longitudinale corpus bevares **uændret** (`corpus_sha256 = 0fe494251d747d2c`). Det suppleres
senere med målrettede negative tests for **abstention**, **konsekvensfuld tvetydighed** og
**blandede afsendere** — ét eksempel pr. akse er ikke tilstrækkelig robusthedsevidens (målt: 1
`must_abstain`, 1 `ask_question`).

Implementeringsrækkefølge efter særskilt mandat: **P0** sessionidentitet/isolation → **P1**
paste-proveniens → **P2** relevansbaseret Contextual Resolution → **P3** Chat Mode → **P4** Code
Mode → **P5** isoleret A/B + longitudinal evaluering. **Mål baseline før implementering**; isolér
effekten af de enkelte ændringer hvor det er praktisk muligt. Bevar den eksisterende spontane
modeladfærd — ingen rigid klassifikator, ingen ekstra modelrunde som standard, ingen unødig
kontekstinjektion.
