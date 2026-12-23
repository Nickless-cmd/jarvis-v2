# Hukommelse og DB — kortlægning og planer (23/12-2026)

Alt målt read-only på CT105 23/12-2026. **Ingen sletning, migrering eller konfigurationsændring er udført.**
Branch: `side/hukommelse-db-planer`. Inbox-stien, flag og pilotens filer er ikke rørt (alias-pilot kørsel 2 er i gang).

## 0. Det vigtigste, kort

| Fund | Tal | Konsekvens |
|---|---|---|
| `state/agent-worktrees` | **64 GB**, 276 mapper, 205 med en 7 MB-db-kopi (`runde-1-jarvis.db`) | Større end hele DB'en. Disk, ikke RAM. Hænger sandsynligvis sammen med worktrees, der venter på en beslutning (se afsnit 5). |
| `inbox.registreret`-storm | 84–217 k events/døgn, kun **52 forskellige indhold** sidste døgn | 1,08 mio. rækker, 168 MB payload i `events`. Samme 52 poster skrives om og om igen. |
| Blokerede `initiative-followup` | 1.388 rækker, 1.385 flows står `queued` | Producenten findes, handleren kan ikke udføre. Se afsnit 1. |
| Nulvektorer | 0 af 248.299 (`memory_embeddings`), 0 af 26.201 (`brain_index`) | Rent nu. Skrivevejen manglede værn og tæller: rettet i `004e3910f`. |
| Embedding 3072-d | 4,08 GB; indekset læser kun 1024 | Migrering mulig, men **scan-stien i `semantic_memory.search` brækker**, hvis den ikke rettes først. |
| Tråde i runtime | 98 ved start → 151 efter 31 min (+53) | 134 sidder i futex (ledige pool-tråde), 13 sover i loops. |

## 1. Blokerede initiativer (`initiative-followup`)

**Hvem pusher dem.** To producenter, begge i koden:
* `core/services/runtime_hooks.py:50`: hver `heartbeat.initiative_pushed`-event giver en `runtime_task` (kind `initiative-followup`, origin `hook:…`) og et flow. Ca. 122 events/døgn og 9–34 nye opgaver/døgn (969 i alt). Coalescering sker kun mod *aktive* opgaver, og en blokeret opgave tæller ikke som aktiv, så samme mål genskabes (1.388 rækker, 1.104 forskellige mål).
* `core/services/heartbeat_runtime.py:5355`: `claim_work(... origin="heartbeat:initiative")` (419 rækker, 1–8/døgn).

**Hvorfor de ender som `blocked`.** `task_worker._handle_initiative_followup` kan kun videresende målet; den rigtige udførelse sker i `dispatch_heartbeat_initiative`. Siden 1/11 melder handleren derfor `blocked` ærligt i stedet for et ekko-`succeeded` (se kommentaren ved `_FOLLOWUP_BLOCKED`). Den ægte udførelse afhænger altså ikke af disse rækker.

**Læsere.** Kun producenterne, handleren og `scripts/koordinering_maaling.py`. Ingen UI-komponent og intet signal læser dem (grep i `core`, `apps`, `scripts`). Flowet står `queued`, mens opgaven er `blocked` (1.385 stk.).

**Forslag (kræver godkendelse, rører ikke inbox):**
1. I `runtime_hooks.dispatch_hook_event`: registrér dispatch som `not_executable` uden at oprette task/flow for `initiative-followup`, så længe handleren er et stub. (Alternativt coalesce også mod `blocked` med samme `goal` inden for 24 t.)
2. Samme i `heartbeat_runtime` ved `claim_work` for `initiative-followup`.
3. Engangs-oprydning: sæt de 1.388 til `cancelled` (ikke slet) med `blocked_reason="obsolet: stub-handler"`, og luk deres flows. Dry-run: `SELECT count(*) FROM runtime_tasks WHERE status='blocked' AND kind='initiative-followup'` (1.388 i dag).

## 2. Retention-plan (kun plan og dry-run-tal)

### 2a. `events` / `inbox.registreret`
Retention findes allerede (`events_retention`, 14 dage), så de 1,39 GB er **ikke et retention-hul**. Det er en producent, der skriver for meget.

* Kilde: `core/services/inbox_state.py:631` skriver `inbox.registreret` ved HVER registrering, hvor `paamindelser == 0` og posten ikke er afgjort. Der er ingen kontrol af, om posten er ny eller ændret.
* Driver: `agent_contract_service._surface_worktree_decisions` (`agent_contract_service.py:1184`, kaldt fra tick-løkken) registrerer ALLE ventende worktree-beslutninger igen ved hvert kald. Posten er idempotent i databasen, men ikke i event-sporet. Prøve: `kildetype=worktree_decision`, `kilde_id=asg-…`.
* Måling: 214.923 events sidste døgn med 52 forskellige payloads (på de første 120 tegn), altså ca. 4.100 events pr. post pr. døgn.
* Læsere af eventen: kun `scripts/maal_indbakke.py` (måling). Ingen runtime-læser.
* **Forslag:** skriv eventen kun når `registrer_kilde` oprettede eller ændrede posten, ikke ved en uændret genregistrering. **Rører inbox-koden, så det venter til piloten er slut** (udløb 24/12 10:02). Effekten er ca. halvdelen af rækkerne i `events` (1,08 af 2,12 mio.); den præcise GB-besparelse med indeks er ikke målt.

### 2b. `runtime_action_outcomes` (0,66 GB)
Trim findes allerede (`outcome_payload_trim.py`, vandmærke i `runtime_state_kv`) og 60-dages sletning (`events_retention`). Det mangler at blive målt, hvor meget af de 0,66 GB der allerede er trimmet (`result_json` med `"trimmed": true`). Min første forespørgsel fejlede på citeringen, så tallet er ikke taget. **Ingen ny mekanisme foreslås før den måling.**

### 2c. `chat_messages.content_json` (943 MB, 734 MB ældre end 14 dage)
Læsere (tælles i koden): `chat_sessions.py` (4 steder: rendering, historik, vedhæftninger), `message_edits.py`, `flade_revision_db.py`, `approval_runtime.py`, `attachment_blocks.py`, `db_artifact_index.py`, `chat_crypto_rekey_plan.py`, `routine_action_prepare_v2.py`. Det er en levende sandhed for historik og godkendelser, så en blind trim er ikke sikker.
* Stikprøve (1.500 assistent-beskeder): `content` 65,9 MB, `thinking` 45,5 MB, `input.command` 8 MB, `text` 4,8 MB.
* **Forslag:** trim kun `thinking` og værktøjsresultat-`content` på beskeder ældre end 14 dage, behold `text`, nøgler og `"trimmed": true`, efter samme mønster som `outcome_payload_trim` (vandmærke, små batches). Test mod alle læserne. Rollback er kun fra backup. **Kræver separat godkendelse.**

### 2d. Embeddings for arkiverede/frigivne records (131.442 rækker, ca. 1,6 GB)
* Søgningen bruger kun statusserne `active, settling, fading, completed` (`semantic_memory.py`, `private_statuses`), så embeddings for `archived`/`released` er uden læser i søgningen.
* `scripts/memory_noise_cleanup.py --only embeddings-released` findes allerede (dry-run som standard, `--apply` kræver `--backup-dir` og tager backup). Den er fra 4/9-2026 og er ikke kørt i denne runde. Kør dry-run først og sammenhold tallet med 131.442.
* Bagefter skal `semantic_vector_index` genopbygges (en fjernet række kræver genopbygning, se `test_slettet_raekke_kraever_genopbygning`), så forvent ét rebuild.

## 3. Embedding 3072 → 1024

**Læsere af blobben i `memory_embeddings`:**
1. `semantic_vector_index.py` (filter `length(embedding) >= INDEX_DIM*4`; `_decode_row` tager de første `dim` floats og renormaliserer). **Virker allerede med 1024.**
2. `semantic_memory.search`, scan-stien (fallback når indekset ikke er klar): `dim = q_vec.shape[0]` (3072), og rækker med `shape[0] != dim` springes over (`skipped`). **Brækker** med 1024-rækker: alt springes over, og søgningen bliver tom.
3. `semantic_memory.index_memory` (skriver 3072) og `_encode_vector`/`_decode_vector`.
4. `retention_coverage`, `db_embeddings` (tællinger og filtre), `scripts/diagnostics/recall_canary.py` (sletter testrækker).
5. `brain_index.embedding` (26.201 × 12 KB, ca. 320 MB) er en SEPARAT tabel med egne læsere (`brain_vector_cache`, `jarvis_brain`) og er ikke med i planen nedenfor.
6. `embed_cache` er allerede float16 og påvirkes ikke.

**Planen (ingen migrering kører):**
* Trin A (kode, uden dataændring): ret scan-stien, så forespørgslen trunkeres til rækkens længde og begge renormaliseres. `index_memory` skriver 1024 (trunkeret + renormaliseret) bag en runtime-nøgle (`memory_embed_store_dim`). Tests: begge stier giver samme top-k for 3072 og 1024.
* Trin B (data): ny `model_version` (f.eks. `openai/text-embedding-3-large/v1-1024`), så gamle rækker kan skelnes. Konvertér i batches på 5.000, verificér top-k-overlap mod 3072 på 200 prøver (krav: hit@10 ≥ 0,98), og kør `VACUUM` bagefter.
* Gevinst: 12.288 → 4.096 B/række, altså **−2,7 GB** (med float16 −3,4 GB). Rollback: backup før trin B. Trunkering er ikke reversibel, men 3072 kan genskabes ved re-embed (22/12: 246.645 vektorer på 1.196 s).
* Kræver: backup, godkendelse, og at trin A er deployet først.

## 4. Tråde i runtime

* Måling: `jarvis-runtime` 98 tråde lige efter genstart (12:23), 151 efter 31 min; `jarvis-api` 64. 134 af 151 sidder i `futex_do_wait`, 13 i `hrtimer_nanosleep` (daemon-loops), 2 i epoll.
* Kodebasen har 148 `threading.Thread(`-steder og 12 `ThreadPoolExecutor`-steder (blandt andet `gate` 8, `prompt_contract`, `cognitive_state_assembly`, `recall` 6, `simple_tool_executor`). Uvicorn kører `--workers 1`. Jeg har ikke fundet en eksplicit grænse for `anyio`- eller `asyncio.to_thread`-puljerne.
* `OMP_NUM_THREADS` m.fl. er allerede sat til 1 i enheden; `MALLOC_ARENA_MAX` er **ikke** sat.
* Hvad der opretter trådene, kan ikke ses uden en inventar (ingen kode kalder `threading.enumerate()`). Forslag:
  1. En lille diagnostik, der grupperer `threading.enumerate()` på trådnavn hvert 10. minut (til `central_timeseries`). Ingen adfærdsændring.
  2. Giv de anonyme tråde et `name=`, så de kan skelnes.
  3. Først derefter: loft på de puljer, der vokser, og `MALLOC_ARENA_MAX=2` i enheden (genstart), målt mod anon-væksten efter indeksrettelsen.

## 5. Worktrees (64 GB)

* `~/.jarvis-v2/state/agent-worktrees`: 276 mapper (en pr. assignment), 205 med en 7,2 MB `runde-1-jarvis.db`. Disken er 467 GB med 224 GB fri (50 %).
* Worktrees uden beslutning registreres som `worktree_decision`-poster, som venter på «merged / afvist / gem». Sidste døgns events havde 52 forskellige payloads; stikprøven var `worktree_decision`, men jeg har ikke talt alle 52 op pr. kildetype. `agent_retention` rydder først efter 30 dage.
* Det er samme kø, der driver `inbox.registreret`-stormen (2a).
* **Forslag:** Bjørn tager stilling til de ventende (listen kan trækkes med `wtm.pending_decisions()`), og de afgjorte ryddes af den eksisterende retention. Ingen sletning er foretaget. Jeg har ikke undersøgt, hvor stor en del af de 64 GB der hører til de 52, og hvor meget der er uden for beslutningskøen.

## 6. Rækkefølge (forslag)

1. Nu, uden pilot-kontakt: nulvektor-rettelsen (`004e3910f`) og tråd-diagnostikken.
2. Nu, med backup og godkendelse: dry-run af `memory_noise_cleanup --only embeddings-released`.
3. Efter piloten (24/12 10:02): `inbox.registreret` kun ved ny/ændret post, stop initiative-followup-stubben, og ret scan-stien før 3072 → 1024.
4. Efter Bjørns beslutning om de ventende worktrees: ryd dem.
5. Til sidst: trim af `content_json`, og VACUUM i et planlagt vindue.
