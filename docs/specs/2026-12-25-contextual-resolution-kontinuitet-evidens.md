# Contextual Resolution — kontinuitet: evidens (25/12-2026)

Målt offline på begge corpora med den officielle harness
(`ec._setup` → `ec._prepare` → `es.kør_sekventiel`). Ingen modelkald,
ingen produktionsaktivering. Eval-kæden kalder nu runtime'ens
`contextual_resolution.select_candidates` — samme valglogik som
`resolve_context`, ingen lokal scoring.

## Positiv evidens: entydig kontinuitet (beholdt)

Forrige turs valgte runtime-tråd (`thr-…`) er eksplicit `PriorResolution`-input.
Kontinuitet løfter kun når præcis ÉN prior-tråd har semantisk støtte i beskeden
(entydig); tvetydig prior tilføjer intet signal.

| | P | R | F1 | tp | fp | fn | tok |
|---|---|---|---|---|---|---|---|
| LONG runtime (entydig) | 0,556 | 0,878 | 0,681 | 65 | 52 | 9 | 4253 |
| LONG rå (negativ) | 0,532 | 0,892 | 0,667 | 66 | 58 | 8 | 4533 |
| HOLD runtime | 0,837 | 0,973 | 0,900 | 36 | 7 | 1 | 1041 |

Entydig genvandt 2 korrekte (m04 T8, m05 T1) og tilførte 0 nye falske.
Den rå variant genvandt 3 korrekte (m04, m05, m21) og tilførte **6** nye falske
(fp 52→58: m10 T1, m11 T6+T9, m12 T1, m17 T1, m55 T1) — ikke 5, som en tidligere
optælling angav. Optællingen er afstemt mod `per_tur`.

## Negativ evidens: den tilbagerullede svaghedsregel

Regel: drop `runtime-tråd` med `relations=0` og `semantics ≤ 0,4` når turen har
mindst én stærk kandidat. Målt: P 0,674 · R 0,811 · F1 0,736 · tok 3148.
Recall faldt til 0,811 — under målet R≥0,90. Årsagen: 11 af de svage
kandidater ER korrekte, og de har samme akselprofil som de 25 falske
(sem 0,2/0,4 · rel 0 · rec 1,0 · prov 1,0). Akserne skelner dem ikke.
Reglen blev rullet tilbage; den ligger her som negativ evidens.

## Cross-source relationel evidens (undersøgt, ikke implementeret)

Spørgsmål: kan uafhængig understøttelse af samme relation fra flere
kandidatkilder skelne korrekt fra falsk uden dobbeltvægtning?

- **Autoritativt link findes ikke i runtime.** `samtalespor` bærer besked-id
  (`anchor_id`); `runtime-tråd` bærer `thr-…` (cross_session_threads).
  `runtime_open_loop_signals.thread_id` peger på `runtime_thread_registry`
  (`thread-…`) — et andet id-rum. Ingen runtime-funktion mapper besked → tråd.
- **Enighed målt på tråd-id (kun via eval-mapping, analyse):** næsten universel
  (hver af de 9 tråde har en milepæl hver tur) → ingen skelnen: 13,9 % mod 8,5 %
  præcision (LONG).
- **Semantisk enighed fra to forskellige tekster** (tråd-titel/synopsis OG
  milepæl-titel, 0 par hvor teksten er identisk): 67,8 % mod 23,5 % (LONG),
  96,9 % mod 57,1 % (HOLD). Stærk skelnen — men den kræver eval-mappingen
  (`ref_to_thread`) for at vide at de to kilder peger på samme tråd, og den må
  ikke bruges som runtime-input.
- **Runtime-implementerbar variant** («en anden kilde har sem>0 i denne tur»):
  12,6 % mod 12,8 % (LONG) — ingen skelnen.
- **Dobbeltvægtning:** prior-resolution og `runtime-tråd` peger på samme
  `thr-…` = samme underliggende observation (tråden). De må ikke tælles som
  uafhængig støtte for hinanden.

Konklusion: ingen cross-source-regel er implementeret. Den eneste stærke
skelnen kræver et link der kun findes i eval-rammen.

## Lifecycle-kontrakt for `contextual_resolution_turns`

- `purge_session` / `purge_owner` / `purge_expired` returnerer `PurgeResult`
  (`deleted`, `ok`, `error`) — 0 rækker med `ok=True` er «intet matchede»,
  `ok=False` er «kunne ikke slette».
- Integreret i: `delete_chat_session` (og `delete_sessions`),
  `data_erasure.erase_user` (ejer-rydning; fejl stopper erasure),
  `retention.run_retention_sweep` (alder).
- Stale writes: upsert har `WHERE excluded.updated_at >= updated_at` — en
  forsinket retry fra et ældre run er en no-op (returnerer `False`).
- Revision: `1 + antal accepterede run-skift` (målt: 40 skrivninger over 4 runs
  → revision 4). Tidligere målt 69 kom fra en probe med flere run-skift end 40.
- Leverancetilstand: `selected` → `injected` → `completed`/`failed`/`abandoned`
  via `record_outcome` (kun rækken for det leverende run). `prior_for` udelader
  `failed`/`abandoned`.
- Observerbarhed: `summary()` + `emit_observation()` → Centralen `observe`
  (cluster `memory`, nerve `contextual_resolution_turns`), ingen ny log/tabel.
