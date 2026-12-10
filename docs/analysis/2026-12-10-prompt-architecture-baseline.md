# Prompt-arkitektur — baseline mod de faktiske provider-requests

Målt 10/12-2026 af en read-only researcher-agent på HEAD `4b4b79f23`.
Kilden er `~/.jarvis-v2/logs/prompt-captures/` fra 9/12 på revision `deebdd2c8`,
mærket som ejergodkendt audit.

**Hovedfund:** modellen får ikke samme prompt gennem en tur. Fra anden agentiske
opfølgningsrunde fjernes ca. 36.000 tegn — herunder blokke som koden selv markerer
som «må aldrig droppes».

## 1. Sådan bygges en request

1. `prompt_contract.py:706` (`build_visible_chat_prompt_assembly`) samler stabile
   sektioner: orientering, identitetsfiler (`:1054`) og QUICK_FACTS (`:1070`).
2. Awareness-sektioner går gennem `_awareness_add` (`:1320`) og halesektioner
   gennem `_tail_add` (`:1369`).
3. Budgetudvalg sker i `attention_budget.py:432`.
4. Halen hæftes på efter `DYNAMIC_TAIL_SENTINEL` (`prompt_contract.py:3546`).
5. `visible_model.py:684` deler ved sentinel. Halen bliver en egen system-besked
   før den aktuelle user-besked (`visible_model.py:663`).
6. Opfølgningsrunder bygges i `visible_followup_request.py`, eventuelt slanket af
   `visible_followup_lean.py`.

## 2. Baseline: de faktiske requests

`s`, `u` og `a` er rollerne system, user og assistant.

| Kaldetype | Run | Roller (first-pass) | Tools | Parametre (first-pass) |
|---|---|---|---|---|
| Almindelig chat | `visible-8d8e38f9` | s s s u | 53 | temp 0.763, thinking fra |
| Reflekterende chat | `visible-75c49a69` | s s s u | 51 | temp 0.763, thinking fra |
| Substantiel code | `visible-1338dc1c` | s s u | 65 | thinking til, effort high |
| Code-followup med tools | `visible-a4f98fd5` | s u a s u | 65 | thinking fra |
| Efter compaction | `visible-664215e5` | s u a s u | 69 | thinking fra |
| Autonomt | `autonomous-6a0ae0bf` | s u | 26 | num_ctx 524288, num_predict 16384 |

- Visible kørte på `deepseek/deepseek-flash`, autonomt på `ollama/deepseek-v4.1-flash:cloud`.
- Alle visible requests havde `max_tokens` 32768.
- Efter compaction ligger resuméet som en **user**-besked (4.163 tegn), efterfulgt
  af en assistant-besked «Forstået.».

## 3. Afvigelser mellem løfte og request

### A. Lean-runder fjerner mere end diagnostik

- `visible_followup_lean.py:45-56` og `:88-120` klipper alt fra første markør og
  beholder kun tre præfikser (`:71-79`). Det aktiveres i `visible_runs.py:2841`.
- Målt: 36.528 tegn (55 blokke) og 35.786 tegn (56 blokke) forsvandt i de to
  code-runs.
- Væk er blandt andet mandat-blokken, decision-adherence-gaten, PTC-toolboxen,
  memory recall, den faste brugerprofil og instruksen for den aktuelle code-tur.
- Det strider mod `prompt_contract.py:1143-1157` (never-drop) og `:1965-1970`
  (mandatet må ikke budgeteres væk).

### B. Hallucination-guarden findes kun i first-pass

- Den indsættes i `visible_model.py:644-650`.
- Opfølgningsrequesten mangler den (4.010 tegn tabt i chat). Det er det kald der
  leverer det endelige svar.
- Den optræder heller ikke i DB-manifestet (0 forekomster).

### C. Slutsyntesen sender ingen tools

- `visible_delivery.py:90-91` sætter `tool_definitions=None`.
- Kommentaren i `visible_followup_request.py:125-127` siger at tools-arrayet skal
  blive stående, så cache-præfikset holder.
- Alle fem visible runs havde dette ekstra kald (`round_index=903`), også chat uden
  tool-brug. Hvorfor det udløses, er ikke undersøgt.

### D. Prompten nævner værktøjer der ikke sendes med

- PTC-toolboxen beder om `run_code`, men `run_code` var ikke i `tools` i de visible
  requests, der blev tjekket.
- Gaten i `prompt_sections/ptc_toolbox.py:163-168` tjekker tilladelse, ikke om
  værktøjet faktisk sendes.
- `set_flag` og `goal_create` (`prompt_contract.py:1735`) mangler også.
- Det er ikke verificeret, om de kan nås via `load_more_tools` og `call_loaded_tool`.

### E. Historik og parametre skifter midt i turen

- Historisk `reasoning_content` (2.398 tegn) erstattes af en pladsholder på 109 tegn
  i followup (`a4f98fd5`).
- Temperatur går fra 0.763 til 0.3 og er udeladt i slutsyntesen.
- Thinking går i flere runs fra slået fra til slået til.

## 4. Hvad der klippes

| Kilde | Grænse | Målt effekt | Sted |
|---|---|---|---|
| `TOOLS.md` / `SKILLS.md` | 3 linjer à 240 tegn | `TOOLS.md`: 155 af 7.481 tegn | `prompt_contract.py:2731-2736` |
| `MEMORY.md` (2,99 MB) | 3 sektioner, 1.500 tegn | kun udvalg | `prompt_contract.py:2642-2650` |
| `USER.md` `## Kerne` | 40 linjer | 10 af 50 linjer væk (ca. 1.800 tegn), uden markør | `prompt_sections/workspace_files.py:151-164` |
| `SOUL.md` | 40 linjer, plus 3 fra `## Udvikling` | ca. 10 af 13 udviklingslinjer væk | `workspace_files.py:163-175` |
| Awareness | 20.000 tegn | se nedenfor | `prompt_contract.py:1173`, `:2515` |
| PTC-toolbox | 7.000 tegn, 60 tools | beskrivelser ender på `…` | `ptc_toolbox.py:43-46` |
| Historik | 8.000 tegn pr. besked, reasoning 2.400, tool-resultat 1.500 | ikke målt | `prompt_sections/transcript_sections.py:274`, `:588-634` |
| Fil- og bash-output | 32.000 / 16.000 | ét tool-resultat på præcis 32.000, ender kun på `…` | `core/tools/simple_tools.py:668-672` |
| Guard-uddrag | 1.500 pr. kilde, 4.000 i alt | ikke målt | `hallucination_guard.py:389-391` |

**Awareness-drops i journalen (8/12 til 10/12), 93 hændelser:**

- Centralens hypoteser: 91
- Ventende planer på tværs af sessioner: 76
- Regelmotorens konklusioner: 74

**Når aldrig frem som standard** (`prompt_observer.py:84-124`, medmindre en override
slår dem til): `cross-session arc`, `metacognition signals`, `causal narrative`,
`meta-learning weekly retrospective teaser`, `rules learned from arcs`,
`curiosity-budget idle-window invitation`, `causal patterns` og
`pattern counterfactuals`.

**Nul budget i visible:** `private_brain`, `self_knowledge` og `liveness`
(`attention_budget.py:113-120`). Visible leverer også `None` for dem.

**Klippes ikke nu:** `QUICK_FACTS.md` (under loftet på 20.000), `IDENTITY.md`,
`STANDING_ORDERS.md` og `VISIBLE_CHAT_RULES.md`.

## 5. Anbefaling

1. **Ret A først.** Lean bør bevare mandat, adherence-gate, PTC-toolbox og turinstruks,
   helst via sektionsnavne i stedet for tekstmarkører.
2. **Derefter B og C.** Lad guarden følge med i followups, og send tools med
   `tool_choice="none"` i slutsyntesen.
3. **Så D og lofterne** for `TOOLS.md` og `## Kerne`.
4. **Få rapporten gemt** — dette dokument.

## 6. Sikkerhed på fundene

**Høj** for A, B, C og tabellen over requests, som er læst direkte i wire-bodies og
kode. **Middel** for fil-målingerne, fordi klippereglen blev genskabt på de
nuværende filer i `workspaces/bjorn` i stedet for at køre builderen.

Begrænsninger:

- Hver kaldetype er kun fanget én gang, så hyppigheder kan ikke udledes af dem.
- Af de syv prompt-filer, der blev sammenlignet, er kun `prompt_contract.py` ændret
  siden capture-revisionen (1 linje tilføjet, 19 fjernet).
- Klipningen af recall-linjer ved ca. 240 tegn er set i requests, men grænsen er
  ikke fundet i koden.
- Listen over lofter dækker hovedstierne, ikke alle `[:N]` i sektionsbyggerne.
- DSH-referencen er ikke undersøgt.
