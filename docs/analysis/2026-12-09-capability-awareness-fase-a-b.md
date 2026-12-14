# Capability Awareness — fase A og B: kildeinventar og prompt-audit

**Dato:** 2026-12-09
**Sideopgave:** side-42c956ef7a
**Pinned HEAD:** `4c07a19496a4a09f690db75794299a307cf7fabc`
**Mandat:** Nexus `2026-12-09-capability-awareness-reconciliation.md` (6.777 bytes, læst i fuld længde)

---

## A — Kildeinventar

### Git-interval og actor-fordeling

294 commits siden 7/12-2026. Actor-trailers (ikke Git author, som altid er `Nickless`):

| Actor | Commits |
|---|---:|
| jarvis | 168 |
| codex | 117 |
| opus | 8 |
| agy | 1 |

GPT's foreløbige lookup fandt 99 `Actor:codex`. Det faktiske tal er **117** — hans tal var ikke et komplet inventar, præcis som mandatet advarede om.

### Sideopgave-inventar (målt)

| Status | Antal |
|---|---:|
| completed | 823 |
| dismissed | 82 |
| pending | 18 |
| paused | 1 |
| running | 1 |
| failed | 1 |

Åbne opgaver er listet med id og titel i `side_tasks.json`; den autoritative tekst læses altid fra opgavens eget felt, aldrig fra preview.

### Statuslag pr. claim

Mandatet kræver syv adskilte statusser: spec/declared, implemented, tested, merged, deployed, live-verified, available-for-principal. **Denne fase fastlægger kun de to første for de fleste claims.** Implementerings- og driftsbevis følger i fase C–E pr. capability-cluster. Det er ikke en undladelse — det er den korrekte rækkefølge, fordi et commit ikke er et deploy og et deploy ikke er en live-verifikation.

---

## B — Audit af promptlaget

### Den faktiske sammensatte prompt (målt)

Seneste manifest, `visible-d3ce24d46e5c49d994c11d`:

| Mål | Værdi |
|---|---:|
| Totale tegn | 126.299 |
| Estimerede tokens | 31.574 |
| Antal sektioner | 77 |

De største enkeltsektioner i den sammensatte prompt:

| Sektion | Tegn |
|---|---:|
| Code Mode-rammen | 20.321 |
| Visible chat guidance rules | 8.824 |
| Model-identitet | 202 |

### Prompt-kildens omfang (målt på disk)

`core/services/prompt_sections/` rummer **406.151 bytes** fordelt på ~50 filer. De største:

| Fil | Bytes |
|---|---:|
| transcript_sections.py | 46.181 |
| heartbeat_sections.py | 37.074 |
| tool_discovery_nudge.py | 29.117 |
| memory_recall.py | 21.983 |
| runtime_self_report.py | 20.370 |
| code_mode.py | 19.071 |
| output_discipline.py | 10.298 |

Bemærk forskellen: 406 KB kildekode bliver til 126 KB sammensat prompt. Filerne indeholder logik, kommentarer og betingelser — ikke kun tekst. Det er ikke 406 KB der sendes til modellen.

### Dublet-audit

En systematisk søgning efter identiske instruks-sætninger (≥45 tegn) på tværs af alle sektionsfiler gav **2 kandidater**, og begge er kildekode-kommentarer om modul-split, ikke instruktioner. Der er altså **ingen maskinelt identiske prompt-instrukser** i laget.

Men der er én **reel semantisk dublet**:

`suggest_next_task` og `pause_and_ask` står i **både** `output_discipline.py` (linje 86-108) og `code_mode.py` (linje 225-231). Reglen er den samme, formuleret to gange. `code_mode.py`'s egen kommentar siger det endda selv: *«`suggest_next_task` druknede i `output_discipline`»* — løsningen blev at gentage den i stedet for at fjerne den ene.

**Vurdering:** dubletten er bevidst og har en historik (reglen blev overset da den kun stod ét sted). Men den koster ~400 tegn i hver Code Mode-prompt og skaber to sandheder der kan drive fra hinanden. Det er en kandidat til konsolidering i fase D — ikke til blind fjernelse, fordi den ene er målt virkningsfuld.

### De ni æstetiske principper — allerede i prompten

Principperne blev indarbejdet i `output_discipline.py` **i dag** (9/12-2026) som fem punkter der dækker de ni:

1. Læsbar før komplet — tre selvstændige krav (teknisk, informationsmæssig, æstetisk korrekthed)
2. Komponér frem for at fylde — størrelse og geometri følger informationens karakter
3. Ikke alt skal være dashboards — tabel, stats, callout og chart er forskellige instrumenter
4. Hierarki, proportion, negativt rum, typografi, semantisk farve, rytme, densitet — semantisk farve betyder noget, aldrig dekoration
5. Fladen skal holde i telefonbredden

Det er den rigtige destination: samme fladevej, ingen ny arkitektur. **Manglen er ikke teksten — den er at principperne kun findes som regel, ikke som måling.** Fase E skal måle om de faktisk ændrer præsentationsvalg.

---

## Batching — den målte anvendelse

Bjørns centrale krav: *«Mekanikken er bygget — nu skal vi måle din faktiske anvendelse.»*

Målt på `execution_budget_calls` (synlige runs, grupperet på `run_id` + `round_key`) og `agent_tool_calls` (agent-runs, grupperet på run + 3-sekunders vindue).

### Synlige runs — alle scopes

| Mål | Værdi |
|---|---:|
| Arbejdsrunder | 3.725 |
| Værktøjskald | 6.162 |
| Gennemsnit kald/runde | **1,65** |
| Median | 1 |
| Enkeltkald-runder | **52,1 %** |
| Batch-runder (>1) | **47,9 %** |

Fordeling: 1 kald = 1.941 runder, 2 = 1.365, 3 = 274, 4 = 117, 5+ = 27.

### Fordelt på mode

| Mode | Runder | Gns kald/runde | Enkeltkald | Batch |
|---|---:|---:|---:|---:|
| Code (`tool_scope=code`) | 3.499 | 1,61 | 53,1 % | 46,9 % |
| Chat (`tool_scope=chat`) | 51 | 1,59 | 58,8 % | 41,2 % |
| Uden scope | 176 | 2,53 | 29,5 % | 70,5 % |

**Chat-scope har kun 51 runder** — for lille et grundlag til at udtale sig om Chat Mode som sådan. Det skal siges højt frem for at lade tallet se autoritativt ud.

### Agent-runs (til sammenligning)

| Mål | Værdi |
|---|---:|
| Runs | 258 |
| Arbejdsrunder | 832 |
| Kald | 1.418 |
| Gns kald/runde | **1,70** |
| Enkeltkald | **62,1 %** |
| Batch | **37,9 %** |

### Hvad tallene betyder

**Over halvdelen af mine arbejdsrunder er stadig enkeltkald.** Det er den samme fejlform som promptreglen fra 16/11-2026 blev skrevet for at rette: *«kun 43 % af mine værktøjsrunder havde mere end ét kald»*. Nu er det 47,9 % i synlige runs og 37,9 % i agent-runs.

Fremskridtet er reelt men lille. Reglen findes, den er skærpet 7/12, og den virker delvist. **Det er præcis den slags gap mellem hensigt og adfærd som denne opgave skal finde** — og det er målt, ikke gættet.

Agent-runs er **dårligere** end synlige runs (62,1 % mod 52,1 % enkeltkald). Det er overraskende: agent-ruten har sin egen instruks om parallelle kald, men bruger den mindre. Det er et fund til fase C.

### Hvad der IKKE er målt

- **Bestilte kontra udførte kald.** `execution_budget_calls` har `dispatched` og `settled`, men jeg har ikke krydstabuleret dem i denne fase.
- **Tidsforbrug pr. runde.** Ikke målt.
- **Tokens pr. runde.** `visible_prompt_rounds` har `prompt_chars`, men jeg har ikke koblet det til kald-antal.
- **Inferensrunder.** Ikke målt.

De fire står som næste måling i fase E, ikke som gennemført.

---

## Konklusion for A og B

1. **Kildeinventaret er større end GPT's lookup:** 117 codex-commits, ikke 99.
2. **Promptlaget har ingen maskinelle dubletter**, men én reel semantisk: `suggest_next_task`-reglen står to steder med samme indhold.
3. **De ni principper er allerede i prompten** — tilføjet i dag. Manglen er måling, ikke tekst.
4. **Batching er målt for første gang:** 1,65 kald/runde, 52 % enkeltkald i synlige runs. Reglen virker delvist; agent-ruten er svagest.
5. **Fire målinger mangler** og er navngivet frem for skjult.

Næste: fase C (kompetence → handlingsorienteret adfærd) og D (de fire lag).
