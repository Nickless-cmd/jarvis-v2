# Contextual Resolution — autoritativ specifikation (Chat Mode + Code Mode)

Dato: 24/12-2026 · Status: **designfasen afsluttet (Bjørn 24/12 18:37). Dette er repositoryets autoritative
implementeringsgrundlag.** Ingen implementering, intet flag, ingen migration, ingen deploy.

Side-opgave: `side-0eaa026611` · Målt mod `HEAD = 35c2dc9a8` (arbejdstræ rent ved designfasens afslutning).

---

## 1. Hvad denne fil er

Konsolidering af den eksisterende designfase — **ingen ny designrunde, ingen semantiske ændringer**.
Specifikationen består af en fælles kerne og to selvstændige modespecifikke sider, plus måleplanen:

| # | Dokument | Indhold |
|---|---|---|
| L1 | [`2026-12-24-L1-contextual-resolution-kerne.md`](2026-12-24-L1-contextual-resolution-kerne.md) | Fælles kerne: relationsmodel, fem akser, proveniens, autorisation, prompt-integration, ejerbeslutninger |
| L2 | [`2026-12-24-L2-chat-mode.md`](2026-12-24-L2-chat-mode.md) | Chat Mode: naturlig kontinuitet, blandede afsendere, abstention |
| L3 | [`2026-12-24-L3-code-mode.md`](2026-12-24-L3-code-mode.md) | Code Mode: mandatintegritet, arbejdsrelationer, PTC |
| L4 | [`2026-12-24-L4-maaleplan-og-corpus.md`](2026-12-24-L4-maaleplan-og-corpus.md) | Måleplan, frosset corpus, A/B, accepttærskler, isolationstests |
| — | [`2026-12-24-contextual-resolution-self-review.md`](2026-12-24-contextual-resolution-self-review.md) | Self-review F1–F8 (historik og evidens) |
| — | [`2026-12-24-regressionsscenarie-genstart-af-afsluttet-designfase.md`](2026-12-24-regressionsscenarie-genstart-af-afsluttet-designfase.md) | Regressionsscenarie: genstart af en afsluttet designfase |

**Arbejdsstatus, checkpoints og produktionsmålinger** (STATUS, baseline A/E, sektion D/E/F, gap-matrix,
designudkast, lean-anker) bliver liggende i `~/.jarvis-v2/state/prompt-architecture/` — de er ikke
specifikation, men historik og måledata.

## 2. Frosne corpora — i repositoryets teststruktur

| Corpus | Fil | Indhold |
|---|---|---|
| Regressionscorpus | `tests/fixtures/contextual_resolution/2026-12-24-contextual-resolution-corpus.json` | 32 opgaver, 8 grupper, 4 negative kontroller |
| Longitudinalt corpus | `tests/fixtures/contextual_resolution/2026-12-24-contextual-resolution-longitudinal-corpus.json` | 65 beskeder, 9 spor, 6 blandede afsendere, 4 modeskift |

**Anonymisering ved overførsel:** én by-reference i hver corpus er erstattet med «en dansk by», og
Discord-id'er, uid-hashes og session-id'er i corpora og specifikationssider er erstattet med syntetiske
markører (`K`, `K1`–`K3`, `chat-S1…`, `chat-S2…`). De berørte `sha256`-felter og `corpus_sha256` er
genberegnet. Intet andet indhold er ændret. Originalerne med de oprindelige hashes ligger uændret i `state/prompt-architecture/corpus/`.

- `corpus_sha256` (repo-kopi): `8359bc1af18cb3c8`
- `corpus_sha256` (original i state): `0fe494251d747d2c`
- formel: `sha256(json.dumps(messages, sort_keys=True, ensure_ascii=False))[:16]`
- Verificeret: 32/32 og 65/65 `sha256(content)` matcher.

## 3. Implementeringsrækkefølge (aftalt, fastholdes)

| Pri | Leverance | Indhold |
|---|---|---|
| P0 | Autoritativ sessionidentitet og isolation | `chat_sessions.owner_user_id` + `resolve_canonical_identity` + workspace-autorisation, fail-closed |
| P1 | Struktureret paste-proveniens | `content_json`-blok, servervalideret, scope-bundet |
| P2 | Relevansbaseret Contextual Resolution | 5 akser + dynamisk tokenbudget |
| P3 | Chat Mode-kontrakt | L2 |
| P4 | Code Mode-kontrakt | L3 |
| P5 | Isoleret A/B + longitudinal evaluering | L4 |

**Baseline måles før første funktionelle ændring.** Ingen implementering uden særskilt mandat.

## 4. Retrieval-isolation — eksplicit negativt testkrav

Eksisterende scope-kontrol i kaldskæden (`require_private_scope()` i `search_chat_messages`, `recall()`,
`associative_recall`) er **positiv evidens, men erstatter ikke isolationstests**.

Isolationstests skal køres i isoleret runtime og skal bevise:

- Fremmed session-ID (kendt id fra anden bruger) → tomt resultat, ikke data.
- Kendt session-ID uden scope → afvist.
- Tvetydige aliaser (`_equivalent_principals`) → korrekt opløst eller afvist.
- Manglende scope → tomt resultat, aldrig hele tabellen.
- Både owner- og workspace-isolation.

Se L4 §6 og `tests/test_contextual_resolution_corpus.py`.

## 5. Ejerbeslutninger (afgjort 24/12, bevares)

1. Session-ejerbinding: genbrug `chat_sessions.owner_user_id` + `resolve_canonical_identity` + workspace-autorisation, fail-closed. Ingen migration.
2. Paste-proveniens: `content_json`-bloktypen godkendt; servervalideret, scope-bundet.
3. Tokenbudget: dynamisk; grænser fastlægges i L4-målingen.
4. `conversation_lookback_enabled`: bevares **True**. Ingen flagændring.
5. Longitudinelt corpus: godkendt (65/9 spor) efter validering.

## 6. Regressionsscenarie

Scenariet «genstart af en afsluttet designfase» er registreret i
[`2026-12-24-regressionsscenarie-genstart-af-afsluttet-designfase.md`](2026-12-24-regressionsscenarie-genstart-af-afsluttet-designfase.md)
og indgår i testgrundlaget via `tests/test_contextual_resolution_corpus.py`.

## 7. Historik

Designfasen blev gennemført 24/12-2026 (L1–L4, self-review, STATUS, to frosne corpora) og afsluttet af
Bjørn kl. 18:37. Konsolideringen til `docs/specs/` skete samme dag efter Bjørns beslutning, med bevaret
historik, målte fund, ejerbeslutninger og evidensreferencer. Arbejdsstatus og produktionsmålinger
forbliver i `state/prompt-architecture/`.
