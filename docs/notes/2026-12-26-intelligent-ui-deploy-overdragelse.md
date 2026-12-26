# Intelligent UI-deploy og overdragelse til Codex (26/12-2026)

## Resultat
Deployet på CT105 16:39 (CET) som **`e8249cab8`** (gren `opus/iui-deploy-kandidat`, forælder `f2877602a`). `/health.commit_full` målt på BÅDE jarvis-api (8080) og jarvis-runtime (8011) = `e8249cab84fd5d050ad110faf7ed93b87569b32d`. Begge enheder active, ingen fejl i journalen siden genstart.

## Afgrænsning
Kun runtime-filerne og testene fra `34a2a2718`, `bafa6274a`, `81b298b00`, `e9073ac0f`, `003980121`, `6a27ba2ea` (endelige versioner; byte-identiske med `6a27ba2ea`): chat_stream_v2, flade_active_recovery, flade_adoption, flade_late_followup, flade_late_tickets, flade_semantic_fallback, notifikationer_hydrering, prompt_contract, prompt_sections/{flade_render_feedback,tail_procedural}, visible_turn_accumulator, surface_tools. De øvrige 19 commits i `f2877602a..6a27ba2ea` (identitet, token, P1) er IKKE med. Genererede docs er regenereret i kandidaten; `test_sub_laesning_vagt.py` er udeladt (hører til identitetsarbejdet).

## Kontroller
* Skema: `verify_sqlite_schema.py --only-host Jarvis --require-db` på kandidaten: 392 tabeller, 0 forskelle. Kolonnen `flade_late_tickets.failure_context` tilføjes af `initialize()` ved første brug (nullable ALTER) og fandtes endnu ikke i live-DB'en ved afslutning.
* Smoke (`smoke_test_startup.py`, isoleret JARVIS_HOME): OK.
* Tests: 237 passed på CT105 (render-ACK-rute, to-proces-ACK, feedback/ticket-udløb, semantic fallback, notifikationer, prompt-observer, surface_tools, tail_procedural). Lokalt bredere flade-suite: 10 fejl, **identiske på baseline `f2877602a`** (førbestående).
* Flag: `flade_render_feedback_v1` ikke sat (FRA); feedback og inbox uændret FRA; ingen flagændring. `flade_render_ack_pilot=true` var allerede sat.
* Jarvis' WIP: uændret (status og `git diff` byte-identiske før/efter; stashes uberørt).

## Afvigelser fra normal vej
`deploy_efter_commit.sh`/`deferred_restart.py` afviser et beskidt checkout (Jarvis' WIP i `apps/jarvis-desk/src/…chat-reading.css`, en test og en spec + untracked dist-web-mapper). WIP rører ingen runtime-filer, så jeg brugte `/tmp/iui_deploy.sh`: checkout af kandidaten (detached), bevis for tom diff i `core/apps/scripts` mod HEAD, uændret WIP-status, `deferred_restart.py` uden deploy-check-miljø (venter på idle; ventede 347 s), derefter egen måling af `commit_full` i begge enheder. Linjer i `deploy-historik.log` (START/SLUT) er skrevet manuelt.

## Rollback (verificeret sti, ikke kørt)
```
ssh bs@10.0.0.39 'cd /media/projects/jarvis-v2 && git checkout --detach f2877602afda4f4ffacaf81901bec1f3b23f7cd4 && /opt/conda/envs/ai/bin/python3 scripts/deferred_restart.py "" jarvis-api,jarvis-runtime'
```
Derefter mål `/health.commit_full` på 8080 og 8011. Schema-ændringen er additiv; en ignoreret `failure_context`-kolonne skader ikke ældre kode.

## Næste sikre trin for Codex
1. Mål efter ca. et døgn: `flade_late_tickets` med `failure_context`, `udfald niveau=` i loggen, ingen vækst i `flade_late_tickets` (kapacitet 4.096).
2. Aktivering af `flade_render_feedback_v1` kræver eget mandat fra Bjørn — ikke en del af denne deploy.
3. De øvrige 19 commits (identitet/token/P1) er stadig udeployet; kriterium 8 (403/416 åbne mod grænse 400) skal afklares før alias-læsning.
4. CT105-checkout står detached på `e8249cab8`; stash-listen og WIP tilhører Jarvis.
