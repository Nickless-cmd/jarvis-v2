# Evidens til side-63be9da120 — terminal delivery, svargrænser og den skjulte runtime-nudge

Overdragelse fra arbejdsdisciplin-forsøget 10/12-2026. **Ingen kode i denne ændring rører hovedfold,
pacing, animationer eller terminal delivery** — det hører til side-63be9da120. Her ligger kun det,
der blev målt, og hvor rådata ligger.

Rådata, analyser og run-indeks: `/media/projects/arbejdsdisciplin-evidens-2026-12-10/` (CheifOne) og
en kopi af det væsentlige i `/home/bs/arbejdsdisciplin-evidens-2026-12-10/` (CT105).
`run_index.csv` mapper scenarie/arm/gentagelse → `run_id` → `session_id` → fil.
Sessionerne hedder `[maaling] <scenarie> arm <X> #<n>` og kan åbnes i desk med den rigtige rendering.

## 1. Terminal delivery er et ekstra modelkald i HVER tur (ledger-evidens)

`costs`-tabellen (kolonne `lane`/`purpose`) for 120 kørsler (A/B/C, chat + code):

| | |
|---|---|
| Kørsler med præcis ét `lane=primary, purpose=user_turn`-kald | **120 af 120** |
| Median for det kald | 55.111 input-tokens, **335 output-tokens** |
| Andel af runnets pris (primary + agentic_round) | median **12,6 %**, gennemsnit 17,5 % |
| Sum | $0,342 af $2,766 |

Kaldet kommer efter de agentiske runder (`lane=agentic_round`). Det stemmer med baseline-rapportens
fund C (`visible_delivery.py:90-91`, `round_index=903`, `tool_definitions=None`).

Det viser sig i strømmen som **to substantielle tekstblokke efter sidste værktøjskald** i **117 af 119**
kørsler (første matrix: 47 af 48), i alle arme — **også `c3`, hvor modellen slet ikke brugte værktøjer**:

* `c3_A_1` (`visible-d6e3ad80902947678abf32843c137c5b`): 810 tegn kl. 9,1 s (runde 0), derefter
  `delivery_committed` (`first-pass-work-closed`) kl. 14,2 s og et nyt svar på 331 tegn kl. 15,1 s.
  Den gemte besked er de to sat sammen (1.142 tegn). Ledger: ét `agentic_round` (116 output) og ét
  `primary` (274 output).
* Blok 2 er ikke en ordret gentagelse (trigram-overlap 17–24 %), men en «Kort fortalt …»-version.

## 2. Svargrænser (observeret i v2-strømmen og de rå legacy-deltaer)

* `code_answer_boundary` blev udsendt som `TERMINAL_FALLBACK` og pegede **altid** på det sidste
  tekstblok. Når der var to slutblokke, lå den **længste** blok før grænsen i 80–94 % af kørslerne
  (A 13/15, B 12/16, C 15/16). Hvad klienten gør med det, kan strømmen ikke vise.
* Modellen udsendte **aldrig** `[[jarvis:answer]]` i nogen arm (0 af 119; målt med
  `AnswerMarkerStream`, ikke en streng-søgning — scenarie c4 *handler om* markøren og giver ellers
  falske positive). Runtimens egen `phase` (`commentary`/`final_answer`) på deltaerne er den brugbare
  grænse. Direkte målt: værktøj efter første `final_answer`-delta i **16 af 119** kørsler (A 4, B 8, C 4);
  **10 er ægte genoptaget arbejde** (A 4, B 4, C 2: `bash`, `git_blame`, `read_file`, `search`), de
  øvrige 6 er `suggest_next_task`/`pause_and_ask` efter slutteksten, som reglen siger skal ligge FØR.
* Fold-signalerne (`delivery_committed`, `final_answer_start`, boundary) var konsistente i alle
  48 første kørsler undtagen `c1_A_1` (`visible-95a07eb50a5540efbde16ddfd662a92a`, 46 runder), der
  hverken har `final_answer_start` eller boundary.

## 3. Den skjulte runtime-nudge

`core/services/visible_followup_results.py` hægtede
`(⟳ Før du fortsætter: skriv én kort sætning om hvad disse resultater betyder og hvad du gør nu.)`
på det SIDSTE værktøjsresultat i hver runde (`med_react_nudge`). Den lå ikke i nogen prompt-fil og var
ikke nævnt i nogen kortlægning af reglerne. En model så den i sit eget spor og kaldte den en
«data-injection probe» (`k3_B_1`, reasoning-trace).

Den krævede en syntese pr. runde og modsagde kontraktens «udelad hvis intet nyt». Målt: i basislinjen (A)
er 61 % af runderne i chat allerede uden tekst, så nudgen blev ikke fulgt konsekvent, men den var
den eneste instruks, der aldrig tillod at udelade. **Omformuleret i denne ændring** (betinget, bygget
af samme tal som kontrakten, beder ikke om tavshed). Hovedfold og levering er ikke rørt.

## 4. Til senere (batching — ikke rørt nu)

* `run_code` blev kaldt **0 gange i 119 kørsler**, selv om værktøjet stod i routerens udvalg
  (`tool_router_decisions.selected_names_json`) og c1 var en oplagt aggregering.
* Baseline-rapporten (`2026-12-10-prompt-architecture-baseline.md`, fund D) siger, at PTC-toolboxen
  beder om `run_code`, men at `run_code` ikke var i `tools` i de fangede requests. Det kan forklare
  de 0 kald, og er værd at afklare før programmatisk batching optimeres.
* Kald pr. runde: chat A 2,90 · B 1,78 · C 2,14 (intervallerne overlapper); code ≈ 1,5 i alle arme.

## 5. Lean-runder og reglerne

Baseline-rapportens fund A (opfølgningsrunder klipper ca. 36.000 tegn fra første «heavy»-markør) rører
ikke den nye arbejdsdisciplin: workflow-kontrakten står FØR markørerne i halen (chat: tegn 94.374
mod første markør ved 96.220; code: 86.919 mod 90.835 i de komponerede prompts på CT105), og
`tests/test_arbejdsdisciplin_regler.py::test_workflow_kontrakten_overlever_lean_klipningen` vogter det.

## 6. Reproducér

```bash
python scripts/maal_arbejdsdisciplin_analyse.py <mappe_med_optagelser> --json > analyse.json
python scripts/maal_arbejdsdisciplin_sammenlign.py analyse.json --mode chat
```

Live-harnessen (`maal_arbejdsdisciplin_live.py`) og arm-modulet landede på main i `007affcf3` og er fjernet igen i
`e0156ee8d` (forsøget er afsluttet); de kan genskabes derfra og ligger på grenen `opus/arbejdsdisciplin`
(inkl. matrix-driveren). Harnessen må ikke køres igen i sin nuværende form — se bivirknings-registeret.

## 7. Koordinering med promptarkitektur-arbejdet (Codex)

Ændringen rører kun disse filer — ingen af dem er `prompt_contract.py`, `visible_followup_lean.py`,
`visible_delivery.py` eller `attention_budget.py`, som baseline-rapporten peger på:

| Fil | Omfang |
|---|---|
| `prompt_workflow_contract.py` | kontrakten omskrevet; nye konstanter `SYNTHESIS_*`, `synthesis_limits()` |
| `visible_followup_results.py` | `_NUDGE` → `_nudge()` (kun teksten; `med_react_nudge` uændret) |
| `prompt_sections/output_discipline.py` | kommentar-linjerne + flade-placering |
| `prompt_sections/code_mode.py` | kun regel 16 (+ golden-hash for modulet) |
| `visible_chat_pragmatics.py` | én sætning i DIL-blokken |

Berøringsflader mod baseline-rapportens fund:

* **A (lean-klip):** ingen konflikt, kontrakten står før klippet. Retter A sig mod sektionsnavne i stedet
  for tekstmarkører, skal `tests/test_arbejdsdisciplin_regler.py::test_workflow_kontrakten_overlever_lean_klipningen`
  følge med.
* **B (hallucination-guarden mangler i followup):** upåvirket. Nudgen ligger i værktøjsresultatet og overlever.
* **C (slutsyntesen uden tools, `round_index=903`):** **ikke rørt** — det er terminal delivery, side-63be9da120.
* **D (PTC beder om `run_code`, men tools sendes ikke):** den nye kontrakt nævner bevidst *ikke* `run_code`;
  batching er uændret, og afklaringen hører til den separate batching-opgave.
* **Cache:** den stabile prefix ændres (+611 tegn chat, +408 code) → én engangs-miss ved deploy.
  Cache-warmeren (`e69157203`) bygger samme prefix via `build_visible_stable_prefix`; ingen dynamik er tilføjet.
* Golden: kun `code_path_source`-hashen for `prompt_sections.code_mode` er opdateret. Kolliderer en anden
  ændring i `code_mode.py`, skal hashen regenereres sammen med den.

**Overlap verificeret 10/12 mod de åbne worktrees** (committet og ucommitteret, de fem filer ovenfor):
Codex' `prompt-architecture`, `slim-chat-prompt`, `chat-mode-evidence-contract` og `code-mode-evidence-contract`
rører ingen af dem. Eneste overlap er de ældre `fix/prompt-parallelle-kald` og `-v2`, som ændrer
`prompt_sections/code_mode.py` (batching, regel 14) — den regel er bevidst urørt her, så en senere
batching-ændring skal rebases mod denne regel 16 og mod golden-hashen for modulet.
`origin/main` rykkede under arbejdet (`58be5c286` → `95314bd20`); grenen bygger på `58be5c286`, og repoets hooks
forbyder merge-commits, så den skal genanvendes lineært oven på ny main.

Der er **ikke sendt nogen Nexus-besked** om dette; noten følger ændringen i repoet.
