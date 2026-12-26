# Før deploy: samlet diff mellem faktisk deployet kode og `main` (26/12-2026)

Status: **gennemgang; intet er deployet.** `main` = `003980121` + de rettelser denne gennemgang selv fandt (se §5). Deploy, aktivering af `flade_render_feedback_v1` og genaktivering af alias-læsning afventer separate mandater.

## 1. Hvad er «faktisk deployet»?
| | SHA | kilde |
|---|---|---|
| sidste dokumenterede deploy | `c3e132ae5` | `deploy-historik.log` 25/12 07:49 `SLUT rc=0` (alle senere forsøg rc=2) |
| CT105-checkoutets HEAD nu | `f2877602a` (detached; 24 commits efter `c3e132ae5` er klientfiler, se nedenfor) | `git rev-parse` |
| kørende processer | `jarvis-api` startet 25/12 21:55:56, `jarvis-runtime` 26/12 00:51:40 — **uden** deploy-historik-linje: de er genstartet af andre og har indlæst checkoutets **arbejdstræ på det tidspunkt** (`f2877602a` + Jarvis' uncommittede WIP) | `systemctl`, `ps`, `deploy-historik.log` |
Konklusion: den rigtige sammenligningsbase er **`f2877602a`** (hvad en genstart ville indlæse i dag), med `c3e132ae5` som dokumenteret deploy. Mellem de to ligger kun klientændringer (`renderAck.ts`, `ChatFlowPresentation.tsx`, `StreamContext.tsx`, …; webbundlen `index-CEQ4z31m.js` er bygget af `f2877602a` og allerede live). Alle 24 commits `f2877602a..main` er mine (actor `opus`); ingen Jarvis-/Codex-commits er blandet ind. **CT105-checkoutet er dirty** (uncommittet WIP i `apps/jarvis-desk/src/…`): `deploy_efter_commit.sh` afbryder med rc=2 ved dirty checkout — et deploy kræver først at WIP'en sikres/ryddes (Jarvis' eget arbejde; ikke rørt her).

## 2. Størrelse
`f2877602a..main`: 132 filer, +9.029/−2.510 — heraf **runtime-kode (core + apps/api): 36 filer, +872/−119**; tests 21 filer (+2.198); resten er docs, harness og pilot-kopier. Ingen klientkode (`apps/jarvis-desk/src`, `electron`) er ændret siden `f2877602a`.

## 3. Runtime-ændringer, grupperet — og om de er flag-styret
| Gruppe | Filer | Adfærd ved deploy | Flag? |
|---|---|---|---|
| **Identitet L/K i broer, pairing, MCP, Nexus-mandat** | `bridge_identity` (ny), `jarvisx_bridge`, `agent_bridge_dispatch`, `bridge_presence`, `bro_broker`, `routes/jarvisx_bridge`, `desktop_stream`, `voice_live`, `device_pairing`, `routes/auth`, `auth_enheder`, `mcp_server`, `nexus_collaboration`, `principal_mandate`, `nexus_human_mandate`, `routine_scoped_mutation` | registre/nøgler og mandater opløses via det eksisterende resolver-lag (`kanonisk_ejer`, frisk DB-opslag pr. kald). Med piloten FRA er målet at ejerens L- og K-token giver samme resultat — dokumenteret i trin 2 (tør prøvekørsel, isoleret), **ikke målt i produktion** | **nej (uflaget)** |
| **Token-laget** | `jarvisx_auth`, `refresh_tokens`, `token_renewal`, `legacy_token_floor` (ny), `service_principal_token` (ny), `nexus_jit`, `nexus_surface`, `middleware/jarvisx_user_routing` | (a) `verify_token` afviser tokens med claimet `service_principal` overalt undtagen `/nexus`; (b) JIT-tokens (Jarvis' egen loopback-vej) bærer nu serviceformen og er KUN gyldige på `/nexus` (før: gyldige overalt) — en indstramning; (c) legacy-tokens tjekkes mod `legacy_token_iat_floor` — **uden nøgle ingen effekt** (målt: +0,010 ms pr. `verify_token`, 0,069 ms i alt); (d) refresh-poster får feltet `issued_at` | (a)(b) nej — kun hvis nogen bruger serviceformen; (c) naturligt slukket (nøglen sat ingen steder) |
| **Flade-evidens/feedback** | `flade_late_followup`, `flade_late_tickets`, `flade_semantic_fallback`, `flade_active_recovery`, `visible_turn_accumulator`, `routes/chat_stream_v2` | `deliver` skriver nu `observation='render_failed'` + `failure_context`; `active_render_notice` skriver `via='aktiv'`-kontekst for uafklarede aktiv-tur-fejl; `finish(terminal=False)` beholder rækker med kontekst; ruten logger `udfald niveau=`; `note_released_surfaces` parser metadata (JSON-parse pr. flade) | **nej** — skrivningerne sker uanset `flade_render_feedback_v1`; kun *læsningen* (noten) er flagget |
| **Feedback-note** | `prompt_sections/flade_render_feedback`, `tail_procedural`, `prompt_contract` | én frisk flag-læsning pr. promptbygning (0,011 ms); noten udelades helt når flaget er FRA/ikke findes | **ja, default FRA** |
| **`vaelg_flade`** | `surface_tools`, `flade_adoption` | ukendt `opgave` giver «uafklaret» (før: falsk «prosa»); aliaser via eksisterende metadata; `uafklaret` tælles i adoption | **nej (uflaget)** — retning af en fejl, men ændrer værktøjets svar til modellen |
| **Notifikation** | `notifikationer_hydrering` | «Svar klar»-forhåndsvisningen erstatter et `jarvis-ui`-hegn med «[flade]» | **nej (uflaget)** |

## 4. Skemaændringer
* **Én:** `ALTER TABLE flade_late_tickets ADD COLUMN failure_context TEXT` (nullable) — køres af `flade_late_tickets.initialize()` ved første brug efter deploy (samme ALTER-guard-mønster som `observation`/`authority_epoch`). Ingen datamigrering, rullende tilbage = ignorér kolonnen (ældre kode læser den aldrig).
* `runtime_state_kv`: nye nøgler `legacy_token_iat_floor` (+ `_audit`) og `flade_render_feedback_v1` oprettes KUN når de sættes — begge er ikke sat. Refresh-poster i kv får `issued_at` (additiv).
* Ingen sletning, ingen omdøbning, ingen rewrite af eksisterende rækker. Schema-drift-gaten kører kun på CT105 (memory `schema_gaten_koerer_kun_paa_ct105`): den **er ikke kørt** for denne ændring — kør den ved deploy.

## 5. Fund under gennemgangen (alle rettet i denne omgang, med tests)
1. **`XX` i produktionskode, committet og pushet (min fejl, `34a2a2718`, ikke deployet):** `notifikationer_hydrering.uden_flade_hegn` endte på det bogstavelige udtryk `XX` (rest af et mislykket mutationsforsøg: backup taget EFTER `sed`). Hver `run_done`-hydrering med et svar ville have kastet `NameError`. Fanget af fuld-suite-sammenligningen mod baseline (`test_run_done_baerer_svaret_ikke_kun_titlen` + 4). **Rettet** og `uden_flade_hegn` gendannet fra den version der bestod 26/26 inkl. mutationer. Procedure-memory skrevet.
2. **Læk i ticket-tabellen (min fejl, `003980121`, ikke deployet):** `finish(terminal=False)` satte `followup_id='aktiv-fejl'` på bevarede rækker; `_prune_locked` bevarer rækker med et `followup_id` uden tilhørende besked for evigt (kapacitet 4.096, fail-closed). **Rettet:** ingen sentinel; `deliver` afviser rækker med `via:"aktiv"`. Test: `test_udloebet_aktiv_fejl_raekke_ryddes_af_prune_og_laekker_ikke`.
3. **Brudt invariant (min fejl):** den bevarede aktiv-række var synlig for sene opslag (`lookup_evidence_locked`, `active_offer_authorized_locked`); `tests/test_flade_ack_two_process.py` (4 tests) fejlede. **Rettet:** rækker med `via:"aktiv"` er usynlige for alle sene/aktive opslag og kun læsbare af feedback-sektionen. Test: `test_bevaret_aktiv_fejl_er_usynlig_for_sene_og_aktive_opslag`.
4. **AST-vagten mod rå `claims['sub']`** flaggede `service_principal_token.valider_claims`: begrundet post tilføjet i `TILLADT` (serviceprincipalens eget id sammenlignes med registret, aldrig en brugernøgle).
5. Kriterium 8-grænsen i vagten (§6).

## 6. Kendte regressioner / begrænsninger ved deploy
| Emne | Status |
|---|---|
| `tests/test_routine_attachment_authority.py` — 45 fejl | **førbestående** (fejler også på `78f2da423` og baseline), eget regressionsspor, uændret |
| `test_vaelg_flade_i_scope::…tegnevaerktoejerne…`, `test_flade_negative_porter::…html_fragment…`, `test_flade_lukning_e1_browser_katalog` row72/75 | **førbestående/flaky** (fejler også på baseline) |
| Vagt kriterium 8 (`8_aabne` ≥ 400): produktionen har **403 åbne** indbakkerækker og vagten logger allerede `breach [8]` hvert tick (flaget er FRA, så intet slukkes). Ved genaktivering af alias-læsning ville vagten straks slukke igen på «dataintegritet». Skal afklares (grænse/definition) FØR Trin B; rør ikke ved den uden mandat | **åben, kræver beslutning** |
| Deploy-blokering: CT105-checkoutet er dirty (Jarvis' uncommittede WIP) og processerne kører ikke `c3e132ae5` | åben, kræver at Jarvis' WIP sikres |
| Klient: ingen ændring siden bundlen `index-CEQ4z31m.js` | – |
| Præstation: `verify_token` 0,069 ms (heraf iat-gulv-læsning 0,010 ms), feedback-flag-læsning 0,011 ms pr. promptbygning | målt lokalt, ikke i produktion |
| Identitetsændringerne (uflaget) er verificeret i isoleret tør prøvekørsel, ikke i produktion | **restrisiko ved første deploy** |

## 7. Fuld suite (26/12, 6 parallelle shards à ~6.000 tests + serielt genkørsel af fejlfilerne i `main` OG på baseline `f2877602a`)
* Shards: ~34.000 tests; 588 fejl/errors (nogle skabt af parallelle kørsler). Serielt genkørt: **`main` 493 / baseline 480** røde. **Samme mængde ud over:**
  * **16 kun-i-`main`:** 5× `notifikationer_hydrering` (fund 1), 4× `flade_ack_two_process` (fund 3), 1× `sub_laesning_vagt` (fund 4), 1× `docs_drift` (genereres ved commit), 5× `gut_baseline` (**ordensfølsom**: består alene og med de 62 foregående filer; fejlede kun i den fulde sekvens — baseline-kørslen fejlede dem ikke; ikke forklaret).
  * **3 kun-på-baseline:** `test_ws_auth` (2, rettet af mig) og `test_root_logging` (1, ordensfølsom).
* **~477 tests fejler både på baseline og på `main`** (bl.a. `test_routine_attachment_authority` 45, `test_task_continuation` 35, `test_thread_lifecycle_tools` 20, `test_visible_delivery_runtime` 19, `test_task_continuation_e2e` 19, `test_credit_assignment` 18, `test_routine_dispatch` 13 …). Det er **førbestående og ikke undersøgt her**; de er ikke en regression fra de 24 commits, men er ca. 1,4 % af suiten og bør have et eget spor.
* Efter rettelserne består de berørte filer (`test_flade_*`, `test_notifikationer_hydrering`, `test_sub_laesning_vagt`, `test_surface_tools`, `test_tail_procedural`, `test_prompt_observer`).
