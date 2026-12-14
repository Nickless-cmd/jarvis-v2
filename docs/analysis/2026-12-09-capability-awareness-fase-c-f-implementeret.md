# Capability Awareness — fase C–F, implementeret og målt

Sideopgave `side-42c956ef7a`. Mandat: 10.141 bytes (bekræftet i inbox og
`state/nexus-mandates/`). De 6.777 bytes vedrører Active Pursuit (`side-19637b0195`).

## Hovedfundet: reglerne nåede aldrig frem

`output_discipline` — svarlaner, værktøjsvalg og **de ni æstetiske principper**
— blev sendt ind i `raw_sections` men havde **ingen post** i
`section_budgets`-dict'en i `attention_budget.py`. Løkken i
`select_sections_under_budget` itererer kun over sin EGEN dict, så sektionen
blev **droppet i stilhed**.

Målt før ændringen:

| Kilde | Resultat |
|---|---|
| `visible_prompt_turns.sections_json` | `output_discipline` i **0 af 1.186** prompter |
| `code_mode.py` | indeholder **ikke** de æstetiske principper (grep: 0) |
| `chat_mode.py` / `chat_capability.py` | indeholder **ikke** suggest/pause/answer-marker (grep: 0) |

Konsekvens: principperne har aldrig været i en prompt — hverken i Chat eller
Code Mode. Koden advarede selv om fælden to steder (`mode_orientation` 22/10-2026,
`chat_tone`), men `output_discipline` var ikke fanget.

## Hvad blev ændret

1. **`attention_budget.py`** — `output_discipline` er nu et felt på
   `AttentionBudget` (default slukket, så heartbeat er urørt), en post i
   `section_budgets`, og tændt i `BUDGET_VISIBLE_COMPACT_V2` /
   `BUDGET_VISIBLE_FULL_V2` (prioritet 2, max 6.000 tegn). Lofterne hævet
   34.000/34.500 → 40.000/40.500. Loftet er en **cap**, ikke en fyldning:
   Code Mode har kun ~20.3k orientering og vokser derfor ikke af hævningen.
2. **`output_discipline.py`** — `scope`-parameter. I code mode fjernes de to
   blokke som `code_mode.py` regel 15–16 allerede bærer (answer-marker 489 tegn,
   suggest/pause 1.102 tegn). **De æstetiske principper bevares i begge modes.**
3. **`prompt_contract.py`** — sender scope ind; `build_visible_stable_prefix`
   (cache-warmeren) får sektionen, så den ikke længere stopper 5.364 tegn før
   den cachebare grænse.

## Målt før/efter

| | Før | Efter |
|---|---:|---:|
| Chat: sektion i prompt | nej (0/1.186) | **ja**, 5.364 tegn |
| Code: sektion i prompt | nej | **ja**, 3.773 tegn (dedup sparet 1.591) |
| Cache-prefix når hale-markøren | nej (stop 5.364 tegn før) | **ja** |

## Verifikation

- `tests/test_code_mode_unchanged.py` — golden regenereret (mandat givet):
  **4 passed**. `output_discipline` er nu i de 34 sektionslabels.
  `code_path_source` har 12 **beregnede** nøgler, ikke en bevaret fortid.
- Golden var **allerede rød på ren HEAD** (`25c8e6833`) — målt i separat
  worktree. Årsagen er værktøjsændringer (`react_to_message`, `vis_widget`),
  ikke denne ændring.
- `test_attention_budget` + `test_prompt_parallelle_kald` +
  `test_prompt_contract` + `test_mode_orientation` + `test_chat_tone_section`:
  **124 passed**.
- API-dokumentation regenereret (`docs/reference/`).

## Ikke gjort

- Ingen ny parallel arkitektur. Ingen ekstra modelkald.
- De 171 uafregnede dispatches er **ikke** ændret her: 156 er `dispatched` på
  *completed* runs, 17–20 på afbrudte runs, 1 reelt `unknown_outcome`. Det er
  en separat afklaringsopgave, ikke en prompt-regel.
