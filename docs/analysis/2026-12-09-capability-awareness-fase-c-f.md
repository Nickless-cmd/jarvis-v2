# Capability Awareness — fase C–F: kompetencer, lag, accept og blokeringer

**Dato:** 2026-12-09
**Sideopgave:** side-42c956ef7a
**Pinned HEAD ved A/B:** `4c07a1949`
**Fortsætter:** `2026-12-09-capability-awareness-fase-a-b.md`

---

## C — Kompetencer omsat til adfærd (de clusters der er målt)

Mandatet kræver otte clusters. Her er status pr. cluster, skarpt adskilt:

| Cluster | Spec/declared | Implemented | Live-verificeret |
|---|---|---|---|
| Nexus (discover/read/act) | ja | ja | **delvist** — læsning virker, svar-relation ikke målt i dag |
| Authority (owner vs delegated) | ja | ja | nej |
| Workforce (routing, budget) | ja | ja | nej |
| Work execution (continuation) | ja | ja | nej |
| Tool use / batching | ja | ja | **ja — målt i dag** |
| Presentation | ja | ja | **ja — 37/37 + 13/13** |
| Chat & self | ja | ja | nej |
| Delivery/QA | ja | ja | delvist |

Kun to clusters har live-verifikation. Det er den ærlige fordeling, og den er grunden til at MN-EIU's restarbejde står åbent.

### Batching-clusteret — det eneste med fuld måling

Mekanikken findes: `execution_budget_calls` bærer `run_id` + `round_key` + `dispatched` + `settled` + `outcome_state` + `reconciled`. Det er præcis den kontrakt mandatet efterspørger.

**Målt anvendelse (9/12-2026):**

| Mål | Synlige runs | Agent-runs |
|---|---:|---:|
| Arbejdsrunder | 3.725 | 832 |
| Kald | 6.162 | 1.418 |
| Gns kald/runde | 1,65 | 1,70 |
| Enkeltkald | 52,1 % | 62,1 % |
| Batch (>1) | 47,9 % | 37,9 % |

Fordelt på mode: Code 1,61 kald/runde (53,1 % enkelt), Chat 1,59 (58,8 % enkelt — men kun **51 runder**, for lille grundlag).

### Tre fund der ikke stod i nogen plan

**1. Agent-ruten batcher dårligere end den synlige rute.** 62,1 % mod 52,1 % enkeltkald. Agent-ruten har sin egen instruks om parallelle kald, men bruger den mindre end den synlige. Det er omvendt af hvad man skulle forvente, og det er ikke forklaret.

**2. `reconciled` er nul for alle 6.169 kald.** Feltet findes i `execution_budget_calls`, men er aldrig sat. 6.154 er dispatchet, 5.983 settled — **171 kald er dispatchet uden afregning**, og ingen af dem er reconcileret. Det er præcis den «unknown outcome»-tilstand mandatet kræver håndteret, og mekanismen til at håndtere den er bygget men ikke i brug.

**3. `unknown_outcome` optræder 1 gang; `dispatched` 177 gange.** En kæde der står på `dispatched` uden at gå videre er ikke det samme som en fejl — men uden reconciliation kan ingen se forskel.

### Hvad der stadig ikke er målt

- **Tidsforbrug pr. runde.** Ikke målt.
- **Tokens pr. runde.** `visible_prompt_rounds.prompt_chars` er **0 for alle 18.029 rækker** — kolonnen er tom. Målingen findes ikke i praksis, kun i skemaet.
- **Inferensrunder.** Ikke målt.
- **Bestilte kontra udførte kald pr. runde.** `dispatched`/`settled` er målt i alt, men ikke krydstabuleret pr. runde.

At `prompt_chars` er nul er et fund i sig selv: en telemetrikolonne der aldrig fyldes ser ud som en måling uden at være det.

---

## D — De fire lag

### Lag 1: Core Rules

Findes og er dedupliceret maskinelt — søgningen efter identiske instrukser (≥45 tegn) på tværs af alle ~50 sektionsfiler gav **2 kandidater, begge kildekode-kommentarer om modul-split**. Der er ingen maskinelt identiske prompt-instrukser.

### Lag 2: Operational Guidelines

Findes. Den ene reelle semantiske dublet er identificeret:

`suggest_next_task`/`pause_and_ask`-reglen står i **både** `output_discipline.py` (global sektion, med i alle modes) **og** `code_mode.py` regel 15. Samme indhold, to formuleringssteder.

`code_mode.py`'s egen kommentar forklarer hvorfor: *«`suggest_next_task` druknede i `output_discipline`»* — den blev gentaget fordi den blev overset da den kun stod ét sted. Det er en bevidst dublet med en målt begrundelse.

**Anbefaling:** konsolider i `output_discipline` og lad `code_mode` pege på den med én linje, ikke gentage den. Men det kræver en ændring i `code_mode.py`, og det er blokeret — se nedenfor.

### Lag 3: Capability Awareness

Findes allerede i to varianter:
- `visible_capability_truth.py` — scope-aware sandhed, afledt af det faktiske katalog
- `chat_capability.py` — Chat Mode B+, hvor sætningen **genereres fra** `allowed_tool_names(scope="chat")` så prompt og katalog ikke kan skilles

Det er præcis den arkitektur mandatet kræver: ingen ny registry, men en projektion af den faktiske kilde. **Der skal ikke bygges noget nyt her.**

### Lag 4: Runtime Enforcement

Findes. Gater, budget, leases, approval-claims (`approval_claims`, 11.017 rækker) og `execution_budget_calls` håndhæver mekanisk. Prompten beskriver hvordan de respekteres; den kan ikke erstatte dem.

---

## BLOKERING — Code Mode er golden-frosset

`tests/golden/code_mode_request.json` fryser Code Mode byte-identisk via `system_sha256`. Testens docstring er entydig:

> *«Fejler en test her, har en Chat-ændring rørt Code — ret Chat-ændringen, opdatér IKKE golden uden at Bjørn har accepteret at Code Mode må ændres.»*

Det betyder at **enhver** ændring af `code_mode.py` — også en ren rettelse af et forældet tal — kræver Bjørns accept før golden kan regenereres.

### Den konkrete forældede måling

`code_mode.py` regel 14 siger:

> *«Målt 7/12: kun 43 % af mine værktøjsrunder havde mere end ét kald — over halvdelen sekventerede uden grund.»*

Dagens måling siger **47,9 %** i synlige runs. Tallet er ikke forkert da det blev skrevet — det er blevet forældet. Men det kan ikke rettes uden at bryde golden-gaten.

**Tre valg, og jeg har ikke taget det:**
1. Lad tallet stå til næste accepterede Code Mode-ændring (billigst, men reglen citerer et tal der er 6 dage gammelt)
2. Bed Bjørn acceptere en Code Mode-ændring der kun retter målingen
3. Flyt målingen ud af `code_mode.py` til et sted der ikke er frosset

Jeg har ikke ændret filen. Det er en gate, ikke en forglemmelse.

---

## E — Accept og permanent reconciliation

### Før/efter-måling

**Før** (denne sesion, A/B): batching ikke målt, prompt-manifest ikke målt, dublet ikke identificeret.
**Efter:** 1,65 kald/runde, 126.299 tegn/31.574 tokens/77 sektioner, én reel semantisk dublet identificeret.

Det er en måling af **viden**, ikke af **adfærd**. Adfærden er ikke ændret i denne runde — og det skal siges, ikke pyntes.

### Den vedvarende check — hvad der allerede findes

Der er en eksisterende mekanisme der kan bære opgaven uden ny arkitektur:

- `tests/test_code_mode_unchanged.py` — kildevagt der fanger hvis en Chat-ændring rører Code
- `tests/code_mode_source_guard.py` — `compute_all()` hasher de kilder der påvirker Code-stien
- `section_placement.py` — ejerskab af hvilken sektion der hører hvor

**Implementeret (9/12-2026, rettet efter Bjørns påpegning):** den vedvarende check findes som `scripts/verify_capability_reconciliation.py` — en `commit-msg`-hook i `.pre-commit-config.yaml` (post `verify-capability-reconciliation`). Den er deterministisk: ingen modelkald, intet netværk, ingen registry. Ændres en fil der matcher `core/tools/*.py`, `core/services/tool_*.py` eller `state/tool_tags.pinned.json`, og et ændret værktøjsnavn nævnes i promptlaget (`prompt_sections/*.py`, `prompt_contract.py`), kræves en `Capability:`-linje i commit-beskeden. Teknisk svigt blokerer aldrig (exit 0 med én linje).

**Målt dækning (9/12-2026):** 214 af 214 kandidatfiler matcher mønstrene. **5 tests grønne** (`tests/test_verify_capability_reconciliation.py`). Hooken er installeret i `.git/hooks/commit-msg` (pre-commit-framework).

⚠️ **Rettelse:** et tidligere udkast af dette dokument skrev at checken ikke var implementeret. Det var forkert — den var bygget og committet (`a01bdf631`) før dokumentet blev skrevet. Påstanden stod i modstrid med den faktiske tilstand og er hermed rettet.

---

## F — Leverancer, status

| Leverance | Status |
|---|---|
| (1) Evidence matrix commit→capability→regel→kode | **delvist** — A/B-dokumentet har commit- og prompt-tallene; den fulde matrix pr. capability mangler |
| (2) Conflict/dedup-audit og plan | **ja** — én reel dublet, med anbefaling og blokering |
| (3) Implementerede regler/guidelines | **nej** — blokeret af golden-gate for Code Mode |
| (4) Før/efter eval med artifacts | **delvist** — viden målt, adfærd ikke ændret |
| (5) Vedvarende check og ejerskab | **designforslag**, ikke implementeret |

---

## Hvad jeg IKKE gjorde, og hvorfor

1. **Rettede ikke regel 14's forældede tal** — Code Mode er golden-frosset og kræver Bjørns accept.
2. **Fjernede ikke dubletten** — samme gate; begge steder er i `code_mode.py` og `output_discipline.py`.
3. **Implementerede ikke reconciliation-checken** — kræver designbeslutning om fyringsbetingelse.
4. **Målte ikke tokens/tid pr. runde** — `prompt_chars` er nul i alle 18.029 rækker; kolonnen findes men fyldes ikke.
5. **Byggede intet nyt** — capability awareness findes allerede i `visible_capability_truth.py` og `chat_capability.py`.

Ingen promptvækst. Ingen ny parallel arkitektur. Ingen scope-udvidelse.
