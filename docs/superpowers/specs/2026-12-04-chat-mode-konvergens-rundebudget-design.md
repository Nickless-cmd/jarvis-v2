# Chat Mode Konvergens: rundebudget, batching og sammenhængende syntese

**Dato:** 2026-12-05 (oprindelig version 2026-12-04 var ugrundet — se §0)
**Status:** Design og måling. Ingen runtime-ændring aktiveret af dette dokument.
**Omfang:** Chat Mode. Code Mode er frosset.

## 0. Rettelse til den oprindelige version

Den første udgave af dette dokument blev skrevet af en agent der ikke kunne læse
koden, og den skrev derfor: *«Hard cap: 30 arbejdsrunder (oplyst af ejer, ikke
verificeret i kode)».* **Det tal er forkert.** Loftet har været 45 siden
24/9-2026. Denne udgave er målt mod kilden, og hver påstand nedenfor bærer sin
fil og linje.

Historikken er værd at kende, fordi den forklarer hvorfor loftet blev hævet:
30 var loftet indtil 24/9-2026, hvor det blev sat op til 45 netop fordi
kaldene pr. runde var for få. Det er ikke et problem der løses ved at hæve
loftet igen — det løses ved at batche.

## 1. Målt udgangspunkt

| Faktum | Værdi | Kilde |
|---|---|---|
| Normalt rundeloft | **45** | `core/services/affect_modulation.py:65` |
| Tool-only-runder | **24** | `:66` |
| Tomme tekst-runder | **20** | `:67` |
| Ved genoptagelse | **18** (tool-only 12, tom tekst 10) | `:249-252` |
| Ved affekt-/kropspres | **12 / 20** (min-virkning) | `:255-282` |
| Fallback hvis budget-opslag fejler | **100** | `core/services/visible_runs.py:2388-2398` |

Fallbacken på 100 er en del af den nuværende sandhed og skal måles, ikke
beskrives som 45. En fremtidig beslutning kan stramme den; dette dokument gør
det ikke.

**Rundebudget-varsel findes allerede.** `core/services/round_budget_notice.py`
informerer om resterende runder de sidste fem arbejdsrunder før finalize
(kaldested `visible_runs.py:3040-3052`), og `core/services/agent_loop_core.py:94`
har `_BUDGET_NOTE_AT_REMAINING = (10, 5, 2)` — knapheden står i konteksten, ikke
kun i en systemprompt. Der er derfor intet at bygge her; der er noget at måle
om virker.

## 2. Blødt arbejdsbudget — adfærdskontrakten

> Arbejd i forhold til opgaven. En normal værktøjsopgave bør som regel løses på
> cirka 3–5 arbejdsrunder, ofte færre. En samtale der ikke kræver værktøjer
> kræver nul arbejdsrunder — ikke én tvungen.

I første arbejdsrunde grupperes uafhængige, relevante og autoriserede opslag
hvis input allerede er kendt. Reelle dataafhængigheder bevares. Sikkerheds-,
privacy- og rate-limit-regler går forud for batching. Mutende kald
serialiseres.

Den eksisterende workflow-kontrakt bærer allerede formuleringen:
*«Two file reads, a grep and a bash check that do not depend on each other
belong in ONE round, not four.»* (`core/services/prompt_workflow_contract.py:28`
siger «aim to finish within 3–4 additional agentic rounds»). Dette dokument
foreslår **ingen** ny permanent promptsektion før effekten er målt.

## 3. Planlægning og tool-batching

- Gruppér uafhængige læsekald tidligt — allerede i første arbejdsrunde.
- Respektér dataafhængigheder: sekventielle kald hvor output er input.
- Ingen tvungen parallelisering — kun faktisk sikker concurrency.
- Ingen muterende parallelisering.
- Privacy og rate limits går forud.

Batching er ikke det samme som parallel eksekvering. Et batch er én modelrunde
med flere kald; om de kører samtidigt afgøres af concurrency-reglerne
(`core/services/tool_concurrency.py`), ikke af batchet.

## 4. Løbende samlet syntese

Kilden akkumulerer allerede al følgetekst til ét svar, streamer tekst-deltas
mens arbejdet fortsætter, og persisterer den samlede tekst
(`core/services/visible_runs.py:3409-3501, 5072-5118, 5225-5294`).
Mellemliggende prosa er ikke en ny assistentbesked.

SSE-translatoren ejer de semantiske tekstfaser: `commentary` mens turen kan
fortsætte, og `final_answer_start` når den terminale leverance begynder.

## 5. Evaluering

**Måling før aktivering.** Tre kohorter holdes adskilt: historisk (før
`399ecd704`), B+-baseline og kandidat — samme provider, model, opgave, scope,
principal, kontekst og værktøjskatalog.

**Blind kvalitativ gennemgang** af parrede episoder: korrekthed,
fuldstændighed, proportional epistemisk verifikation, naturlighed, sammenhæng
som én leverance, kildeangivelse, gentagelse, for tidlig afslutning,
unødvendige kald.

**Ejer-observérbar tempo og sammenhæng** (tilføjet `b674a073f`): det blinde
review scorer artefakter; det kan ikke svare på om turen *føltes* som arbejde
eller som venten. Efter en kandidat-episode stilles ét spørgsmål: føltes turen
proportional, eller føltes den som venten? Svaret kobles til den målte
`working_rounds` og `calls_per_round`. Det er en hypotese-generator, ikke en
metrik — det må aldrig alene gate aktivering.

## 6. Hvad der kræver ejer-mandat

Ingen runtime-ændring er indeholdt i dette dokument. Ændringer i
`AGENTIC_BUDGET_DEFAULTS`, i workflow-kontrakten eller i prompt-placeringen
kræver eksplicit mandat.
