# Self-review — Contextual Resolution (L1–L4)

Dato: 24/12-2026 · Status: **read-only, ingen implementering** · Side-opgave: `side-0eaa026611`.
Målt mod `HEAD = 35c2dc9a8`, live DB read-only, `runtime.json`, migreringsrapporter i
`~/.jarvis-v2/state/chat_session_owner_migration/`. Ingen eval, intet flag, ingen genstart.

---

## 1. Metode

Kritisk gennemgang af L1, L2, L3, L4, STATUS og de to corpus mod den faktiske kode, live-databasen
og konfigurationen. Hvert fund er efterprøvet med en konkret måling — ikke med en påstand fra en
tidligere note.

## 2. Fund

| # | Alvor | Fund | Status |
|---|---|---|---|
| F1 | **HØJ** | L1 §7.3 og STATUS punkt 3 sagde «`chat_sessions` har ingen ejer-kolonne». **Forkert.** | Rettet |
| F1b | Middel | Dagens session har Discord-id som ejer, ikke kanonisk | Åben |
| F2 | **HØJ** | `conversation_lookback_enabled` er **True** i live runtime.json (kode-default False) — og mekanismen har kørt | Rettet |
| F3 | Middel | STATUS/L4 koblede Contextual Resolution til E/F som afslutningskrav | Rettet |
| F4 | Middel | L4 manglede longitudinalt corpus, forventede resultater, negative invariants og evalkriterier | Rettet |
| F5 | Middel | Paste-proveniens: adgangskontrol ✓, men rå tekst-markør er forfalskelig; strukturel blok i `content_json` er svaret | Rettet |
| F6 | Middel | Fast antal samtidige spor → dynamisk relevans- og budgetstyret aktivering | Rettet |
| F7 | Lav | L1 §12 «Mangler» listede ejer-kolonne og lookback — begge forældede | Rettet |
| F8 | Lav | Tidligere påstand «flag ikke i runtime-kv» var fejllæsning | Rettet |

### F1 — modstriden om `chat_sessions.owner_user_id` (løst)

**Målt:**

- Live DB: `~/.jarvis-v2/state/jarvis.db` (11.271.315.456 bytes, 24/12 18:25). `PRAGMA table_info(chat_sessions)`
  viser **24 kolonner inkl. `owner_user_id`**.
- Fordeling: 1.221 rækker · 628 med ejer: 611 `cec46ec07fe35533beae2066ead70002` (kanonisk), 593 tomme,
  6 `3668ffdc…`, 6 `28ef63fb…`, 4 `system`, 1 `1246415163603816499` (Discord-id).
- Skema: `core/runtime/db_schema.py:320` (`ALTER TABLE chat_sessions ADD COLUMN owner_user_id TEXT NOT NULL DEFAULT ''`).
- Service: `core/services/chat_session_owner_migration.py` (141 linjer) + `scripts/migrate_chat_session_owner.py`;
  commit `28edc48ac` (23/12 18:17 +0100).
- Migreringsrapporter:
  - `20261223T171704Z-0f00.json`: **193 moves**, skips `tom 593`, `allerede_kanonisk 427`, `kan_ikke_henfoeres 4`.
  - `20261224T153202Z-b900.json`: **1 move** (`chat-9f26d357…`), skips `tom 593`, `allerede_kanonisk 621`, `kan_ikke_henfoeres 4`.
- **Opus' dokumenterede arbejde er bekræftet: kolonnen findes, 193 sessioner er migreret, og dagens session er med.**

**Konsekvens:** min tidligere måling var forkert. Ejerbeslutning 1 (skal `chat_sessions` få en ejer-kolonne
via migration?) er dermed **afgjort: nej — kolonnen findes allerede; ingen ny migration.**
Det reelle hul står uændret: `session_milestones._user_turns` (`session_milestones.py:27`) filtrerer kun på
`session_id`, og `GET /session-milestones` (`chat.py:835`) har ingen ejer-gate.

### F1b — dagens session har Discord-id som ejer (åben)

`chat-52a56fbda5704063ac04383ecd636fe2` er oprettet 24/12 16:12 UTC — efter migreringen kl. 15:32 UTC — og har
`owner_user_id = 1246415163603816499` (Discord-id, ikke kanonisk `cec46ec0…`). Ny-session-stien
(`chat_sessions.py:100` INSERT … `owner_user_id`) skriver altså ikke altid kanonisk id. Kræver ejerbeslutning.

### F2 — `conversation_lookback_enabled` (målt live)

- `~/.jarvis-v2/config/runtime.json` har `conversation_lookback_enabled: True` (mtime 24/12 17:47:58 lokal =
  skrivepilotens start; kode-default `False`, `settings.py:65`). Flaget ændres **ikke** nu.
- Mekanismen har kørt: `events` har `conversation_lookback.tick` (senest 24/12 17:10:08 UTC, `no_candidate`,
  `scanned: 1`); 23/12-tick: `scanned 4`, `eligible_total 12`, `skipped: already_scanned 1, enqueue_skipped 4`.
- 3 kandidater i `proactive_candidates` (source `conversation_lookback`):
  `cl-f743831bcb5422d128d02b46` **pending siden 19/12 17:09 UTC** (5 døgn uden levering),
  `pc-5fa72bd20186` surfaced 18/12, `pc-a7b1b806adc4` surfaced 17/12.
- Scan-tilstande i `runtime_state_kv`: 57 `done/no_loops`, 1 `done/added`, 1 `done/duplicate`,
  16 `done/superseded`, **100 `retry`** (6-timers backoff), 6 uden state.
- Overlap: `open_loop_signal_tracking` (`runtime_open_loop_signals` 133 rækker; prompt **limit 4** via
  `runtime_self_report`) deler **ingen tabel** med lookback (lookback læser `chat_messages` →
  `proactive_candidates`). Overlap er begrebsligt («åbne løkker»), ikke data.
- Fejltilstande (målt + modulets docstring): (a) 100 retry-poster = afvist/fejlet enqueue med 6-timers
  backoff; (b) én kandidat pending siden 19/12; (c) historisk 51 løkker lukket på terminal run-status uden
  påvist løsning (rettet), kronologisk ≠ semantisk indfrielse (rettet), LIMIT før eligibility (rettet).
- **Isoleret bidrag:** 3 kandidater over ~7 døgn, 1 aldrig leveret. Skal evalueres før beslutning om at
  beholde eller slukke.

### F3 — E/F er ikke en afhængighed for Contextual Resolution

STATUS sagde «`side-0eaa026611` ikke lukket (E + F ikke verificeret)», og L4 §8.5 sagde «luk først når både
E og F er verificeret». Det er en fejlagtig kobling: **E-målingen og F-måleplanen hører til
prompt-arkitekturopgaven.** Contextual Resolution (L1–L4) har ingen dokumenteret afhængighed af E/F.
Den eneste fælles afhængighed er skrivepilotens vindue (17:47:58–23:00, fail-safe 23:00) og at
slutrapporten verificeres kl. 23:06 før tunge evals. Rettet i STATUS og L4.

### F4 — corpus og kriterier

Unikke SHA256 dokumenterer **corpusidentitet**, ikke semantisk dækningsgrad. Rettet: frosset longitudinalt
corpus (`corpus/2026-12-24-contextual-resolution-longitudinal-corpus.json`) med 65 beskeder, 9 spor,
6 blandede afsendere, 4 modeskift, 19 forsinkede genoptagelser, 4 modstrid, 7 ændrede mandater,
65 unikke sha256 + `corpus_sha256`; 8 negative invariants (N1–N8); 10 evalkriterier (C1–C10).

### F5 — paste-proveniens

- **Adgangskontrol verificeret:** `get_paste` (`paste_store.py:91-116`) håndhæver ejer — kanonisk medlem
  (`_verified_canonical_member`), `owner != user_id → None`, u-ejet paste nægtet for krypteret medlem,
  dekryptering kun for ejer. `GET /paste/{paste_id}` (`routes/paste.py`) og `expand_paste_references`
  sender `current_user_id()`. Ukendt/fremmed paste bliver stående ordret (degraderer).
- **Forfalskelig:** `PASTE_REFERENCE_RE` er rå tekst; `expand_paste_references` (`paste_store.py:142`)
  **sletter markøren**; `own_text_without_pastes` bruges kun til consent (`chat_stream_v2.py:548`).
- **Metadataarkitektur findes:** `attachment_blocks` skriver server-side reference-blokke i brugerbeskedens
  `content_json` (`{"type": "image"|"file", "attachment_id", …}`), bevidst kun reference (ingen data-bypass).
  `transcript_sections` læser `content_json` **kun** til approval-status (målt) — brugerbeskeders blokke
  bæres ikke til modellen i dag.
- **Design:** server-skrevet `content_json`-blok `{"type":"paste","paste_id","line_count","origin":"user_paste"}`
  er autoritativ; rå tekst-markører er visning og kan aldrig ændre ejerskab eller autoritet; blokken skal
  bæres ind i model-projektionen.

### F6 — dynamisk aktivering

Intet fast antal samtidige spor. Spor **bevares** (persisteres) uden at injiceres; resolveren returnerer
kandidater med score, begrundelse og usikkerhed; et token-budget (måles i L4) vælger top-N dynamisk;
under tærsklen → abstention. Rettet i L1 §9/§13 og L2.

### F7 + F8 — forældede punkter

L1 §12 listede ejer-kolonne (findes) og lookback (kører) som manglende; tidligere påstand om at flaget ikke
var i runtime-kv var en fejllæsning (flaget står i `runtime.json`, kv'en har 165+ scan-tilstande). Rettet.

## 3. Kontrolleret: E/F-koblingen

- E-måling + F-måleplan tilhører prompt-arkitekturopgaven.
- Contextual Resolution har ingen dokumenteret afhængighed af E/F.
- Fælles: skrivepilotens vindue + slutrapport før tunge evals; ingen flagændring, genstart, deploy eller
  eval under vinduet.
- STATUS' formulering om at side-opgaven ikke kan lukkes pga. E/F var fejl → rettet.

## 4. Hvad reviewet IKKE dækker

- Ingen implementering, ingen eval, ingen flagændring, ingen genstart.
- Isolationstests ikke kørt (kræver isoleret runtime efter vinduet).
- Korpus er konstrueret, ikke kørt; semantisk dækning er designet, ikke målt.

## 5. Resterende reelle ejerbeslutninger

1. **Ejer-gate på `session_milestones`:** læse `chat_sessions.owner_user_id` (kanonisk) eller
   `chat_messages.user_id`? Og skal 593 tomme + 4 kan ikke henføres + 1 Discord-id-session fail-closed
   (afvist) eller backfill'es? Ingen ny kolonne/migration — kolonnen findes.
2. **Struktureret proveniens:** bekræft `content_json`-bloktypen (`{"type":"paste",…}`) og at rå
   tekst-markører aldrig er autoritative; samt at blokken bæres ind i model-projektionen.
3. **Dynamisk aktiveringsbudget:** token-loft pr. tur for aktiveret spor-kontekst (måles i L4; intet fast
   tal nu).
4. **`conversation_lookback`:** flag forbliver `True` (uændret nu); beslutning om at beholde/slukke efter
   isoleret evaluering (3 kandidater, 1 pending siden 19/12, 100 retry).
5. **Nye sessioner med Discord-id** (`chat-52a56…`): skal ny-session-stien skrive kanonisk ejer-id?
6. **Longitudinelt corpus:** godkend som frosset regressionsgrundlag (65 beskeder / 9 spor) eller ønskes
   flere beskeder/spor?

## 6. Leverancer (alle read-only)

- `2026-12-24-L1-contextual-resolution-kerne.md` (rettet)
- `2026-12-24-L2-chat-mode.md` (rettet)
- `2026-12-24-L3-code-mode.md`
- `2026-12-24-L4-maaleplan-og-corpus.md` (rettet)
- `corpus/2026-12-24-contextual-resolution-corpus.json` (32 opgaver)
- `corpus/2026-12-24-contextual-resolution-longitudinal-corpus.json` (65 beskeder / 9 spor)
- `2026-12-24-contextual-resolution-STATUS.md` (rettet)
- denne fil
