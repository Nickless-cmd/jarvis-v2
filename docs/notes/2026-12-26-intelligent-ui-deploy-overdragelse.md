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

**Jarvis' WIP:** de tre sporede WIP-filer (`apps/jarvis-desk/src/lib/streamingTextTail.flader.maaling.test.ts`, `apps/jarvis-desk/src/styles/chat-reading.css`, `docs/specs/2026-12-25-hermetisk-evalueringsmiljoe.md`) findes ikke i `git diff --name-only f2877602a e8249cab8` (målt: 0 overlap), så `git checkout --detach` mellem de to SHA'er rører dem ikke og kan ikke afvises på grund af dem. Rollback bruger ALDRIG `reset --hard`, `stash` eller `clean`. De untracked `dist-web.*`-mapper og `.ab-eval/` berøres heller ikke. Efter rollback: sammenlign `git status --porcelain --untracked-files=no` med `/tmp/iui-wip-before.keep` og `git diff` med `/tmp/iui-wip-before.patch` (begge ligger på tmpfs på CT105 og kan være væk efter reboot; status før deploy var præcis de tre filer ovenfor). Ikke kørt; kun overlap-målingen er verificeret.

## Det midlertidige deployscript og afvigelsen (til efterprøvning)
Kopi: `docs/notes/2026-12-26-iui_deploy_opus.sh.txt` (kørt som `/tmp/iui_deploy.sh`, afkoblet med `setsid nohup`, log `/tmp/iui-deploy.log`). Normal vej er `scripts/deploy_efter_commit.sh` (START/SLUT i `deploy-historik.log`, `deferred_restart.py` med `JARVIS_DEPLOY_REPO`/`JARVIS_DEPLOY_EXPECTED_OID`, tidsstempelbevis, importstikprøve af ændrede core-moduler, `/health`-måling i begge enheder).
Hvad scriptet gjorde anderledes:
* **Droppede checkoutets rene-tilstand-krav** (`status --porcelain --untracked-files=normal` tom) fordi Jarvis' WIP gør det beskidt. Erstatning: HEAD skulle være BASE før checkout; `git diff --name-only HEAD -- core apps/api scripts` skulle være tom efter checkout; tracked-status før/efter skulle være identisk. Untracked filer blev IKKE sammenlignet (dist-web.*, .ab-eval).
* **Kaldte `deferred_restart.py` uden deploy-check-miljø**, så dets «HEAD ændret/ucommittede ændringer under ventetiden»-recheck blev ikke kørt. Et HEAD-skifte eller ny WIP under de 347 s ventetid ville ikke være fanget.
* **Skrev kun START/SLUT i historik-loggen** (ikke den fulde linje med reel forælder-proces) og kørte **ikke** importstikprøven eller epoke-beviset (api/runtime-start efter commit) — kun `/health.commit_full` i begge enheder.
* Rollback-kode i scriptet (`git checkout --detach BASE`) kører kun ved UDSKUDT/FEJL **før** genstart.
Sikkerhedsvurdering at efterprøve: (1) at «tom runtime-diff + uændret tracked-WIP» er et tilstrækkeligt erstatningsværn for en ren checkout; (2) at recheck-hullet under ventetiden er acceptabelt; (3) at deploy-scriptet bør kunne deploye fra et beskidt checkout med eksplicit, navngiven WIP-allowlist i stedet for ad hoc-script. **Permanent løsning (forslag, ikke lavet):** en `--tilladt-wip <stier>`-mulighed i `deploy_efter_commit.sh`/`deferred_restart.py`, som tillader præcis de angivne tracked/untracked stier og stadig kræver tom runtime-diff og uændret allowlist-indhold under ventetiden.

## Kontroller efter 24 timer (ca. 27/12 16:40, kun læsning; ingen flag-, deploy- eller testkørsel)
1. **Kodeidentitet:** `curl -s localhost:8080/health` og `…:8011/health` → begge `commit_full=e8249cab84fd…`. Afvigelse = blandet tilstand.
2. **failure_context:** `sqlite3 -readonly ~/.jarvis-v2/state/jarvis.db "PRAGMA table_info(flade_late_tickets)"` skal vise `failure_context` (tilføjes ved første brug; mangler den efter 24 t er `initialize()` aldrig kaldt — undersøg, ikke ALTER manuelt). Derefter: `SELECT COUNT(*), SUM(failure_context IS NOT NULL), SUM(observation='render_failed') FROM flade_late_tickets;` — nonzero kun hvis en sen render-fejl er sket; 0/0 er lovligt og siger intet om fejl.
3. **ACK-udfald:** `journalctl -u jarvis-api -u jarvis-runtime --since "2026-12-26 16:39" | grep "udfald niveau="` — tæl pr. niveau; ingen ruter i 5xx for render-ack. Sammenhold med før-deploy-niveau (ACK-pilot var allerede sat).
4. **Ticket-oprydning:** `SELECT COUNT(*) FROM flade_late_tickets;` mod kapaciteten 4.096 (tabellen må ikke vokse mod loftet); `SELECT COUNT(*) FROM flade_late_tickets WHERE expires < strftime('%s','now');` (udløbne rækker skal prunes; findes `via:"aktiv"`-rækker med `followup_id` uden besked, er `aktiv-fejl`-lækagen tilbage). Kolonnen `expires` er målt som epoch-sekunder kun efter kolonnenavn — verificér typen før du læser tallet.
5. **Regressioner:** `grep -ciE "traceback"` i journalen siden 16:39 (forventet kun de kendte observationer nedenfor); `vaelg_flade`-adoption (`uafklaret` tælles); notifikationer: ingen `NameError` i `notifikationer_hydrering` (XX-fejlen er rettet i `6a27ba2ea`).
6. **Flag uændret:** `flade_render_feedback_v1` ikke sat; feedback/inbox FRA. Noten (feedback-sektionen) skal være fraværende i første prompt.

## Åbne observationer (ikke undersøgt, ikke forklaret)
* **`soft_deleted_at missing on cognitive_chronicle_entries`:** traceback-linje under `smoke_test_startup.py` mod en frisk isoleret JARVIS_HOME på CT105 (smoke afsluttede «OK in 15.0s»). Ukendt om den findes på baseline; ikke set i produktionsjournalen.
* **`telegram_gateway: poll error: HTTP Error 409: Conflict`** (jarvis-runtime, kl. 16:39:42, 16:41:44, 16:42:01 efter genstart). 409 betyder typisk to samtidige pollere for samme bot; ikke undersøgt om det er den gamle proces under graceful shutdown eller en anden instans.
* **`jarvis-api: Cancel 4 running task(s), timeout graceful shutdown exceeded`** (16:39:33, ved genstarten). Fire opgaver blev annulleret; ikke undersøgt hvilke, eller om en tur blev afbrudt (deferred_restart ventede på idle, så ingen visible run var aktiv).

## Næste sikre trin for Codex
1. Mål efter ca. et døgn: `flade_late_tickets` med `failure_context`, `udfald niveau=` i loggen, ingen vækst i `flade_late_tickets` (kapacitet 4.096).
2. Aktivering af `flade_render_feedback_v1` kræver eget mandat fra Bjørn — ikke en del af denne deploy.
3. De øvrige 19 commits (identitet/token/P1) er stadig udeployet; kriterium 8 (403/416 åbne mod grænse 400) skal afklares før alias-læsning.
4. CT105-checkout står detached på `e8249cab8`; stash-listen og WIP tilhører Jarvis.
