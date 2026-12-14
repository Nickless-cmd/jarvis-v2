# Capability Awareness — afsluttende accept (side-42c956ef7a)

**Dato:** 9/12-2026 · **Status:** leverancer opfyldt, restarbejde registreret særskilt.

---

## 1. Reconciliation-checken — findes, virker, er dækket

**Rettelse af min egen tidligere rapport.** Jeg skrev først at commit-msg-hooken var
implementeret med fem grønne tests, og derefter at den ikke var bygget. Den anden
påstand var forkert. Målt 9/12-2026:

| Kontrol | Resultat |
|---|---|
| Post i `.pre-commit-config.yaml` | `verify-capability-reconciliation`, `stages: [commit-msg]` |
| Script | `scripts/verify_capability_reconciliation.py` (4.900 bytes) |
| Tests | `tests/test_verify_capability_reconciliation.py` — **5 passed** |
| Installeret i `.git/hooks/commit-msg` | ja (pre-commit-framework) |
| Dækning af værktøjsfiler | **214 af 214** kandidatfiler matcher mønstrene |
| Modelkald / netværk | ingen — deterministisk |

Mekanikken: ændres en fil der matcher `core/tools/*.py`, `core/services/tool_*.py`
eller `state/tool_tags.pinned.json`, og et ændret værktøjsnavn nævnes i promptlaget,
kræves en `Capability:`-linje i commit-beskeden. Teknisk svigt blokerer aldrig.

**Begrænsning (ærlig):** hooken fanger *navne* der optræder i både tool-kilde og
promptlag. Den fanger ikke en ændret *adfærd* i et værktøj hvis navn er uændret, og
ikke en ny capability der beskrives i prosa uden at værktøjsnavnet nævnes. Det er
en navne-baseret vagt, ikke en semantisk.

---

## 2. Strukturel kontrakt for promptsektioner

**Ny vagt:** `tests/test_prompt_section_contract.py` (3 tests, grønne). Den kræver at
enhver sektion der sendes ind i `_run_budget_selection` enten har en budgetpost,
eller står i `BEVIDST_UDELADT` med en grund **og** en mekanisme der faktisk findes i
kilden. En exemption uden mekanisme fejler — så en tavs fejl kan ikke gemme sig bag
en kommentar.

**Målt tilstand efter rettelsen:**

| Sektion | Status |
|---|---|
| `output_discipline` | **tilføjet** budgetpost 9/12 — stod 0 gange i 1.186 manifester før |
| `self_state` | bevidst udeladt: leveres via awareness-halen (prio 41), sat til `None` før budgettet |
| `critical_self_knowledge` | heartbeat-fodret, ikke visible-stien |
| øvrige 10 | har budgetpost |

Ingen sektion forsvinder længere lydløst: kontrakten fælder en ny sektion uden
budgetpost ved næste testkørsel.

---

## 3. Batching-målingen — metodens grænser

**Målt:** 1,65 værktøjskald pr. arbejdsrunde i synlige runs (3.725 runder);
52,1 % enkeltkald. Code 1,61 (53,1 % enkelt), Chat 1,59 (58,8 %, men kun 51 runder —
for lille grundlag).

**3,3 % er identificerede muligheder efter den anvendte metode — ikke bevis for at
resten er nødvendig.** Metoden: en enkeltkald-runde der følges af endnu en
enkeltkald-runde, hvor begge er læse-værktøjer, tælles som kandidat. Top-par:
`bash`→`bash` (53), `bash`→`read_file` (7), `git_log`→`git_log` (3).

**Metodens begrænsninger, eksplicit:**

- **Uafhængige kald på tværs af værktøjstyper** tælles ikke — kun læse-par. Et
  `read_file` og et `search` i samme runde er ikke registreret som kandidat.
- **Flere bash-kald** kan være ægte sekventielle (først `cd`, så kommando) og er
  derfor ikke nødvendigvis batchbare, selv om de ser ens ud.
- **Unødvendige opslag** (samme fil to gange) er ikke målt — metoden ser kun på
  rækkefølge, ikke på om indholdet var nødvendigt.
- **Afhængigheder mellem kald** (B skal bruge A's resultat) er den legitime grund til
  sekventering, og metoden kan ikke skelne den fra dovenskab uden at læse
  argumenterne.
- **Agent-ruten batcher dårligere** (62,1 % enkelt) end den synlige (52,1 %) — det er
  målt, men ikke forklaret.

Tallet er altså et **gulv** for hvor mange runder der kunne have været batch, ikke et
loft for hvor mange der var sekventeret uden grund.

---

## 4. Execution-ledger — restarbejde, ikke auto-reconciliation

**Målt:** `execution_budget_calls` har 6.169 kald. 6.154 `dispatched`, 5.983
`settled`, `reconciled` = **0** for alle. 177 rækker står uafregnede: 156 på
`completed` runs, 17 `interrupted`, 3 `cancelled`, 1 aktivt run.

**Krav fra Bjørn (9/12-2026):** et completed run beviser ikke den enkelte operations
effekt. De 156 må **ikke** auto-reconcileres. Ukendte udfald bevares indtil de kan
afklares med relevant evidens (et tool-resultat, en fil der findes, en HTTP-kvittering).

**Registreret særskilt** som `side-c1b9083b8b` — det kræver ændringer uden for
promptopgaven og hører derfor ikke her.

---

## 5. Afsluttende accept — målt

| Kontrol | Resultat |
|---|---|
| Berørte tests samlet | **104 passed** |
| `output_discipline` i Chat-prompten | ja — 5.364 tegn |
| `output_discipline` i Code-prompten | ja — 3.773 tegn (dedup sparet 1.591) |
| Æstetiske principper i begge modes | **ja** (`visual hierarchy` findes i begge) |
| Cache-præfiks | 64.147 tegn, **byte-identisk prefix af live**, med output-disciplinen inden for det varmede område |
| Golden-reference | regenereret efter dokumenteret accept; `code_path_source` er nu en **beregnet måling** (12 nøgler), ikke en bevaret fortid |
| Golden-tests | 4 passed |
| CI | kører på HEAD `7ad762cc9` (Codex' fix af Desk-token-fejlen) |

**Historisk CI-fejl forklaret:** CI på `6b32e8d4f` fejlede på en Desk-test
(`tokens.test.ts`), ikke på promptarbejdet — `contextualFollowups.css` bar
`border-radius:12px`. Codex rettede den i `7ad762cc9`. Token-testen er nu 67/67 grøn
lokalt.

---

## Leverancer

| # | Leverance | Status |
|---|---|---|
| 1 | Evidence matrix commit→capability→regel→kode | delvist — commit- og prompttal målt; fuld matrix pr. capability ikke bygget |
| 2 | Conflict/dedup-audit | **ja** — én reel dublet, løst ved scope-bevidst dedup |
| 3 | Implementerede regler/guidelines | **ja** — regel 14 bærer adfærd; output_discipline nåede frem |
| 4 | Før/efter med artifacts | **ja** — 0/1.186 → begge modes, cache målt |
| 5 | Vedvarende check og ejerskab | **ja** — commit-msg-hook + strukturel sektionskontrakt |

## Restarbejde registreret særskilt

- `side-c1b9083b8b` — execution-ledger: afklar de 177 uafregnede dispatches med evidens.
- `side-19637b0195` — Active Pursuit (Nexus-anmodning).
- Agent-rutens dårligere batching: målt, ikke forklaret.

## Ikke gjort

- Ingen større ændring af promptarkitekturen — afventer DSH-diskussionen.
- Ingen auto-reconciliation af de 156 completed-run dispatches.
