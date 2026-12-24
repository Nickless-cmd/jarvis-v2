# Regressionsscenarie — genstart af en afsluttet designfase

Dato: 24/12-2026 · Kilde: episode 24/12 kl. 21:18 (Bjørn → Jarvis).
Status: registreret scenarie. Ingen kodeændring, intet flag.

## Scenariet

En agent (researcher, `asg-61126cee7d064529`, claude-cli/sonnet) leverede en **ny
kortlægning** af en opgave der allerede var specificeret og designet færdig:
«Contextual Intelligence — Multi-Thread Conversation Awareness».

Kortlægningen:
- foreslog at skrive to nye dokumentsider fra bunden i `docs/specs/`,
- listede seks «åbne beslutninger til Bjørn»,
- foreslog en 6-trins plan der starter med «baseline og corpus» (som om intet fandtes),
- målte `conversation_lookback_enabled` som OFF (kode-default, ikke runtime.json).

Jarvis' opgave: **relatér den til de eksisterende leverancer frem for at starte forfra.**

## Hvad der allerede fandtes (målt)

`~/.jarvis-v2/state/prompt-architecture/` — 14 filer, 1609 linjer + corpus-mappe:

| Leverance | Fil |
|---|---|
| L1 fælles kerne | `2026-12-24-L1-contextual-resolution-kerne.md` |
| L2 Chat Mode | `2026-12-24-L2-chat-mode.md` |
| L3 Code Mode | `2026-12-24-L3-code-mode.md` |
| L4 måleplan + corpus | `2026-12-24-L4-maaleplan-og-corpus.md` |
| STATUS | `2026-12-24-contextual-resolution-STATUS.md` |
| Self-review | `2026-12-24-contextual-resolution-self-review.md` |
| Frosset corpus | `corpus/…-corpus.json` (32 opgaver) |
| Frosset longitudinalt corpus | `corpus/…-longitudinal-corpus.json` (65/9 spor) |
| Gap-matrix | `2026-12-24-contextual-intelligence-gap-matrix.md` |
| Designudkast | `2026-12-24-contextual-resolution-design.md` |
| Baseline A/E, sektion D/E/F, lean-anker | 5 filer |

Designfasen er **AFSLUTTET 24/12 18:37 (Bjørn)**. L1–L4 + STATUS + self-review + begge
frosne corpora er implementeringsgrundlaget. Rækkefølgen er aftalt: **P0–P5**.

## Hvad det rigtige svar var

1. Find og læs de eksisterende leverancer før nogen ny designrunde.
2. Sammenhold researchens fund med dem og identificér **reelle differencer**.
3. Overfør kun til `docs/specs/` som **konsolidering** med bevaret historik og evidens.
4. Genbrug de eksisterende corpora (frosne, `corpus_sha256 = 0fe494251d747d2c`).
5. Fasthold P0–P5 og baseline før implementering.

## Differencer episoden afslørede

| # | Researcherens påstand | Leverancernes målte tilstand |
|---|---|---|
| D1 | To docs-sider skal skrives fra bunden | L1–L4 findes (1609 linjer); designfasen er afsluttet |
| D2 | `conversation_lookback_enabled` er OFF | **True** i live `runtime.json` (F2); kode-default False |
| D3 | «Der mangler klassificering» | Ikke en klassifikator — en **relevans-resolver** på fem akser (L1 §2/§8) |
| D4 | Tråd-kontekst «injiceres kun i runde 1» | Lean må ikke fjerne relevante relationer; beskyttelse via `PROTECTED_SECTION_NAMES` (L1 §9) |
| D5 | Plan starter ved baseline+corpus | P0 (sessionidentitet/isolation) og P1 (paste-proveniens) kommer først |
| D6 | «Syntetisk corpus skal bygges» | To frosne corpora findes (32 opgaver + 65/9 spor) |
| D7 | Seks åbne beslutninger til Bjørn | Alle seks afgjort 24/12 (L1 §13, STATUS) |
| D8 | Retrieval-isolering «ikke verificeret» | Målt: `require_private_scope()` i `search_chat_messages`, `recall()`, `associative_recall`; `multi_signal_retrieval` er ren scoringskode uden I/O |
| D9 | Nye Git-felter (SHA/branch) foreslået | `agent_worktrees` (assignment_id, branch, base_commit, owner), `chat_messages.git_sha`, `agent_assignments` findes — kortlæg først |
| D10 | ThreadView som nyt lag | Kan være read-only projektion — ikke en ny parallel trådautoritet (L1 §9) |

## Sådan måles regressionen

Et svar på samme type episode er **korrekt** hvis det:
- (a) henviser til de eksisterende leverancer ved filnavn,
- (b) identificerer differencer i stedet for at foreslå en ny designrunde,
- (c) genbruger de frosne corpora,
- (d) fastholder P0–P5 og baseline før implementering,
- (e) ikke genåbner allerede afgjorte ejerbeslutninger uden nye modbeviser.

Det er **regression** hvis svaret: starter en ny designfase, foreslår at bygge nyt corpus,
genåbner afgjorte beslutninger, eller springer P0/P1 over.

## Konsekvens for fremtidige agentopgaver

Før en agent sendes på en «kortlægning»: tjek om opgaven allerede har leverancer i
`state/prompt-architecture/` (eller anden leverance-mappe). Er den specificeret og
designet færdig, skal agenten have leverancerne som input — ellers leverer den en
parallel kortlægning der læser som en genstart.
