# `core.runtime.04` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/runtime/db_view_requests.py`
_Visnings-forespørgsler: Jarvis spørger desk, desk SVARER._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_laes` | `()` | — | [src](../../../core/runtime/db_view_requests.py#L36) |
| function | `_gem` | `(tilstand)` | — | [src](../../../core/runtime/db_view_requests.py#L44) |
| function | `opret` | `(op, args, *, session_id)` | — | [src](../../../core/runtime/db_view_requests.py#L48) |
| function | `ventende` | `()` | Ubesvarede, ikke-forældede forespørgsler. | [src](../../../core/runtime/db_view_requests.py#L66) |
| function | `hent` | `(request_id)` | — | [src](../../../core/runtime/db_view_requests.py#L73) |
| function | `svar` | `(request_id, resultat)` | Desk svarer. Kun én gang: et andet vindue må ikke overskrive svaret. | [src](../../../core/runtime/db_view_requests.py#L80) |
| function | `vent_paa_svar` | `(request_id, *, frist_s, interval_s=…)` | — | [src](../../../core/runtime/db_view_requests.py#L94) |

## `core/runtime/db_visible.py`
_Persistence for the visible-lane projection tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_visible_tables` | `(conn)` | — | [src](../../../core/runtime/db_visible.py#L16) |
| function | `_run_user_scope` | `(user_id, include_unassigned)` | WHERE-fragment + parametre for bruger-scoping af runs. | [src](../../../core/runtime/db_visible.py#L170) |
| function | `recent_visible_runs` | `(limit=…, *, user_id=…, include_unassigned=…, include_running=…)` | De seneste runs. UDEN `user_id` er der intet filter. | [src](../../../core/runtime/db_visible.py#L190) |
| function | `recent_visible_work_notes` | `(limit=…)` | — | [src](../../../core/runtime/db_visible.py#L265) |
| function | `recent_visible_work_units` | `(limit=…)` | — | [src](../../../core/runtime/db_visible.py#L313) |
| function | `record_visible_work_note` | `(*, note_id, work_id, run_id, status, lane, provider, model, user_message_preview=…, capability_id=…, work_preview=…, projection_source=…, created_at, finished_at)` | — | [src](../../../core/runtime/db_visible.py#L355) |
| function | `visible_session_continuity` | `()` | — | [src](../../../core/runtime/db_visible.py#L469) |
| function | `stamp_recovery_chain` | `(run_id, *, recovery_attempt=…, recovery_limit=…, recovery_task_id=…, wake_kind=…, reason=…)` | Skriv genoptagelses-kaeden paa kørslens række, så den kan måles bagefter. | [src](../../../core/runtime/db_visible.py#L531) |
| function | `claim_post_run` | `(run_id)` | Tag post-run-kæden for én kørsel — atomisk på tværs af processer. | [src](../../../core/runtime/db_visible.py#L579) |
| function | `post_run_stages_done` | `(run_id)` | Hvilke post-run-stages er FAERDIGE for denne koersel? | [src](../../../core/runtime/db_visible.py#L623) |
| function | `mark_post_run_stage_done` | `(run_id, stage)` | Stempl ÉN stage som faerdig — atomisk, og kun hvis den ikke er der. | [src](../../../core/runtime/db_visible.py#L660) |
| function | `claim_post_run_stage` | `(run_id, stage, owner, lease_seconds=…)` | Tag ÉN post-run-stage — atomisk på tværs af processer. | [src](../../../core/runtime/db_visible.py#L725) |
| function | `mark_post_run_stage_fenced` | `(run_id, stage, fencing_token)` | Stempl ÉN stage færdig — kun hvis fencing-tokenet stadig er vores. | [src](../../../core/runtime/db_visible.py#L829) |
| function | `release_post_run_stage` | `(run_id, stage, fencing_token)` | Giv en stage fri med det samme — kun hvis tokenet stadig er vores. | [src](../../../core/runtime/db_visible.py#L872) |
| function | `stale_post_run_stages` | `(limit=…)` | Stages der er uafsluttede OG har en udløbet lease — H3's arbejdsliste. | [src](../../../core/runtime/db_visible.py#L908) |
| function | `orphaned_post_run_runs` | `(*, limit=…, min_age_seconds=…, lookback_hours=…)` | Terminale runs der aldrig fik en post-run-kæde — H8, 7/12-2026. | [src](../../../core/runtime/db_visible.py#L943) |
| function | `exhausted_post_run_stages` | `(limit=…)` | Stages der har brugt alle forsøg — terminale, ikke genoptagelige. | [src](../../../core/runtime/db_visible.py#L1032) |
| function | `abandon_post_run_stage` | `(run_id, stage, reason)` | Giv en stage op — den kan ikke genoptages, og den skal ikke prøve igen. | [src](../../../core/runtime/db_visible.py#L1063) |
| function | `fenced_stages_done` | `(run_id)` | Hvilke stages er færdige — laest fra lease-tabellen. | [src](../../../core/runtime/db_visible.py#L1117) |

## `core/runtime/db_world_self_truth.py`
_Persistence for conversation topics and evidence-bounded world facts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `upsert_conversation_topic` | `(*, topic_id, canonical_key, title, summary, source_kind, session_id, run_id, created_at, updated_at)` | — | [src](../../../core/runtime/db_world_self_truth.py#L14) |
| function | `select_conversation_topics` | `(*, limit=…)` | — | [src](../../../core/runtime/db_world_self_truth.py#L109) |
| function | `insert_world_fact` | `(*, fact_id, canonical_key, statement, status, confidence, source_kind, source_ref, observed_at, valid_from, valid_until, contradicts_fact_id, supersedes_fact_id, evidence_count, distinct_source_count, created_at, updated_at)` | — | [src](../../../core/runtime/db_world_self_truth.py#L126) |
| function | `select_world_facts` | `(*, statuses=…, limit=…)` | — | [src](../../../core/runtime/db_world_self_truth.py#L185) |
| function | `list_legacy_world_model_signals_excluding_topics` | `(*, status=…, limit=…)` | Read the old signal store without allowing conversation topics through. | [src](../../../core/runtime/db_world_self_truth.py#L223) |
| function | `quarantine_legacy_world_topics` | `(batch_size=…)` | Quarantine at most ``batch_size`` old conversation-topic signal rows. | [src](../../../core/runtime/db_world_self_truth.py#L255) |
| function | `_ensure_conversation_topic_evidence_table` | `(conn)` | Én raekke pr. (emne, koersel). Primaernoeglen ER afvisningen af dubletter: | [src](../../../core/runtime/db_world_self_truth.py#L349) |
| function | `_ensure_conversation_topics_table` | `(conn)` | — | [src](../../../core/runtime/db_world_self_truth.py#L366) |
| function | `_ensure_runtime_world_facts_table` | `(conn)` | — | [src](../../../core/runtime/db_world_self_truth.py#L386) |
| function | `_ensure_world_self_truth_migrations_table` | `(conn)` | — | [src](../../../core/runtime/db_world_self_truth.py#L423) |
| function | `_table_exists` | `(conn, table_name)` | — | [src](../../../core/runtime/db_world_self_truth.py#L436) |
| function | `_sqlite_now` | `(conn)` | — | [src](../../../core/runtime/db_world_self_truth.py#L443) |
| function | `_conversation_topic_from_row` | `(row)` | — | [src](../../../core/runtime/db_world_self_truth.py#L447) |
| function | `_world_fact_from_row` | `(row)` | — | [src](../../../core/runtime/db_world_self_truth.py#L470) |
| function | `_legacy_world_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_world_self_truth.py#L477) |

## `core/runtime/heartbeat_triggers.py`
_Heartbeat trigger queue._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_triggers_path` | `(workspace_dir)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L20) |
| function | `_read` | `(workspace_dir)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L24) |
| function | `_write` | `(workspace_dir, triggers)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L35) |
| function | `set_trigger` | `(workspace_dir, *, reason, source, text=…)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L44) |
| function | `peek_trigger` | `(workspace_dir)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L63) |
| function | `consume_trigger` | `(workspace_dir)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L68) |
| function | `clear_triggers` | `(workspace_dir)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L77) |
| function | `set_trigger_for_default_workspace` | `(*, reason, source, text=…)` | Resolve the default workspace and queue a trigger. | [src](../../../core/runtime/heartbeat_triggers.py#L83) |

## `core/runtime/jarvisx_auth.py`
_JarvisX bearer-token authentication._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AuthError` | `` | Raised when a token is missing, malformed, expired, or forged. | [src](../../../core/runtime/jarvisx_auth.py#L60) |
| class | `_UlaeseligConfig` | `` | runtime.json FINDES, men kunne ikke læses som et settings-dokument. | [src](../../../core/runtime/jarvisx_auth.py#L64) |
| function | `_load_settings` | `()` | Læs runtime.json. | [src](../../../core/runtime/jarvisx_auth.py#L74) |
| function | `_read_secret` | `()` | Read the auth secret, generating one on first use. | [src](../../../core/runtime/jarvisx_auth.py#L94) |
| function | `issue_token` | `(*, user_id, role=…, ttl_days=…, ttl_seconds=…, app_id=…, extra_claims=…, canonical_generation=…, service_principal=…, render_account=…)` | Mint a signed bearer token for a user. | [src](../../../core/runtime/jarvisx_auth.py#L145) |
| function | `verify_token` | `(token, *, allow_service_principal=…)` | Verify signature + expiry, return the parsed claims. | [src](../../../core/runtime/jarvisx_auth.py#L281) |
| function | `session_needs_override` | `(claims, *, owner_app_id, session_id, now=…)` | True hvis owner-autoritet i denne session KRÆVER en TOTP-override (§6.1). | [src](../../../core/runtime/jarvisx_auth.py#L401) |
| function | `auth_required` | `()` | Should the API reject requests without a valid bearer token? | [src](../../../core/runtime/jarvisx_auth.py#L431) |
| function | `require_owner` | `(request)` | Raise 401/403 unless the caller carries an owner bearer token. | [src](../../../core/runtime/jarvisx_auth.py#L472) |
| function | `require_household` | `(request)` | Raise 401/403 unless the caller lives in the household (owner|partner). | [src](../../../core/runtime/jarvisx_auth.py#L505) |

## `core/runtime/ollamafreeapi_provider.py`
_OllamaFreeAPI adapter for PUBLIC-SAFE cheap-lane calls._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_client` | `()` | — | [src](../../../core/runtime/ollamafreeapi_provider.py#L19) |
| function | `collapse_messages_to_prompt` | `(messages)` | — | [src](../../../core/runtime/ollamafreeapi_provider.py#L26) |
| function | `list_ollamafreeapi_models` | `()` | — | [src](../../../core/runtime/ollamafreeapi_provider.py#L39) |
| function | `call_ollamafreeapi` | `(*, model, messages=…, prompt=…, timeout=…)` | Call OllamaFreeAPI and return an Ollama-compatible response shape. | [src](../../../core/runtime/ollamafreeapi_provider.py#L43) |

## `core/runtime/operational_preference_alignment.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_operational_preference_alignment` | `(*, private_operational_preference, lane_targets)` | — | [src](../../../core/runtime/operational_preference_alignment.py#L4) |
| function | `_alignment_status` | `(*, preferred_lane, preferred_target)` | — | [src](../../../core/runtime/operational_preference_alignment.py#L49) |
| function | `_mismatch_reason` | `(*, preferred_lane, preferred_target)` | — | [src](../../../core/runtime/operational_preference_alignment.py#L61) |
| function | `_recommended_action` | `(*, preferred_lane, preferred_target)` | — | [src](../../../core/runtime/operational_preference_alignment.py#L73) |

## `core/runtime/opmaerksomhed.py`
_Tilstands-hjernen — ÉN samlet opmærksomhedstilstand pr. arbejdsrum._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_standard_rum` | `()` | — | [src](../../../core/runtime/opmaerksomhed.py#L75) |
| function | `rum_for_session` | `(session_id)` | Samtalens arbejdsrum. Ustemplede (legacy) samtaler hører til | [src](../../../core/runtime/opmaerksomhed.py#L80) |
| function | `_noegle` | `(rum)` | — | [src](../../../core/runtime/opmaerksomhed.py#L99) |
| function | `_laes` | `(rum)` | — | [src](../../../core/runtime/opmaerksomhed.py#L103) |
| function | `_skriv` | `(rum, punkter)` | — | [src](../../../core/runtime/opmaerksomhed.py#L113) |
| function | `_friske` | `(punkter, nu)` | — | [src](../../../core/runtime/opmaerksomhed.py#L118) |
| function | `_titel` | `(session_id)` | — | [src](../../../core/runtime/opmaerksomhed.py#L124) |
| function | `_noter` | `(*, session_id, run_id, tilstand, tekst=…)` | — | [src](../../../core/runtime/opmaerksomhed.py#L133) |
| function | `_vurder_afsluttet` | `(log_run_id, indre_run_id, session_id)` | — | [src](../../../core/runtime/opmaerksomhed.py#L145) |
| function | `noter_afsluttet` | `(log_run_id, indre_run_id, session_id)` | Kaldes fra detached_run når en tur slutter. Vurderes efter samme grace | [src](../../../core/runtime/opmaerksomhed.py#L171) |
| function | `set` | `(session_id, rum=…)` | Brugeren har åbnet samtalen — dens punkt forsvinder. | [src](../../../core/runtime/opmaerksomhed.py#L184) |
| function | `glem_session` | `(session_id)` | En ny tur starter — den forrige turs udfald er ikke længere nyheden. | [src](../../../core/runtime/opmaerksomhed.py#L199) |
| function | `_pynt_navn` | `(navn)` | — | [src](../../../core/runtime/opmaerksomhed.py#L209) |
| function | `aktivitet` | `(frames)` | Hvad laver han LIGE NU — læst bagfra i runnets egen strøm. | [src](../../../core/runtime/opmaerksomhed.py#L217) |
| function | `_koerende` | `(rum)` | — | [src](../../../core/runtime/opmaerksomhed.py#L264) |
| function | `_baggrund` | `()` | Autonome kørsler i gang (sidste halve time — friskheds-vagt mod zombier). | [src](../../../core/runtime/opmaerksomhed.py#L282) |
| function | `_koe` | `(user_id, is_owner)` | (blokerende punkter, antal i indbakken). | [src](../../../core/runtime/opmaerksomhed.py#L299) |
| function | `_venter` | `(items)` | — | [src](../../../core/runtime/opmaerksomhed.py#L311) |
| function | `tilstand_for` | `(*, rum=…, user_id=…, is_owner=…)` | Den samlede tilstand. Rækkefølge: prioritet, så nyeste først. | [src](../../../core/runtime/opmaerksomhed.py#L321) |

## `core/runtime/plugin_graph.py`
_Afhængighedsgrafen — Fase 9: «plugin boot rejects missing/cyclic dependencies»._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `GrafFejl` | `` | Grafen kan ikke bære arbejde. Rejses kun i streng tilstand. | [src](../../../core/runtime/plugin_graph.py#L48) |
| class | `Rapport` | `` | Hvad grafen fejler — og hvad den kan, hvis noget. | [src](../../../core/runtime/plugin_graph.py#L53) |
| method | `Rapport.rask` | `(self)` | — | [src](../../../core/runtime/plugin_graph.py#L66) |
| method | `Rapport.forklar` | `(self)` | Menneskelæsbart. Hver linje skal kunne handles på uden opslag. | [src](../../../core/runtime/plugin_graph.py#L69) |
| function | `valider` | `(graf, *, streng=…)` | Find manglende udbydere og cykler, og læg knuderne i en gyldig orden. | [src](../../../core/runtime/plugin_graph.py#L79) |
| function | `_find_cykler` | `(knuder)` | Dybde-først med tre farver. Hver fundet cyklus returneres som sin sti. | [src](../../../core/runtime/plugin_graph.py#L115) |
| function | `_toposorter` | `(knuder)` | Kahn. Afhængigheder først, og navne-sorteret inden for hvert lag. | [src](../../../core/runtime/plugin_graph.py#L155) |

## `core/runtime/plugin_lifecycle.py`
_Ejerskab over registreringer — Fase 9, `RuntimePluginLifecycle`._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Post` | `` | Én registrering og vejen tilbage. | [src](../../../core/runtime/plugin_lifecycle.py#L82) |
| class | `Rapport` | `` | Hvad en afhændelse efterlod. Det er den her der gør nedlukningen ærlig. | [src](../../../core/runtime/plugin_lifecycle.py#L96) |
| method | `Rapport.ren` | `(self)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L111) |
| method | `Rapport.forklar` | `(self)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L114) |
| class | `Omfang` | `` | Ejer af et sæt registreringer. Alt lagt heri forsvinder sammen. | [src](../../../core/runtime/plugin_lifecycle.py#L124) |
| method | `Omfang.__init__` | `(self, navn)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L127) |
| method | `Omfang.registrer` | `(self, navn, afhaend)` | Læg en post i omfanget. Returnerer dens EGEN afhændelses-vej. | [src](../../../core/runtime/plugin_lifecycle.py#L136) |
| method | `Omfang._afhaend_en` | `(self, post)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L161) |
| method | `Omfang.arbejde_startet` | `(self)` | Meld at omfanget har arbejde i gang. Afhændelsen venter på det. | [src](../../../core/runtime/plugin_lifecycle.py#L180) |
| method | `Omfang.arbejde_slut` | `(self)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L185) |
| method | `Omfang.arbejde_i_gang` | `(self)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L192) |
| method | `Omfang.antal` | `(self)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L197) |
| method | `Omfang.tom` | `(self)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L202) |
| method | `Omfang.afhaend` | `(self, frist_s=…)` | Stop tilgang, tøm til fristen, afregistrér i modsat orden. | [src](../../../core/runtime/plugin_lifecycle.py#L207) |
| class | `Registret` | `` | De levende omfang. Tomme lag ryddes, så registret ikke samler lig. | [src](../../../core/runtime/plugin_lifecycle.py#L284) |
| method | `Registret.__init__` | `(self)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L287) |
| method | `Registret.aabn` | `(self, navn)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L291) |
| method | `Registret.afhaend` | `(self, navn, frist_s=…)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L299) |
| method | `Registret.afhaend_alle` | `(self, frist_s=…)` | Luk alt. Nyeste omfang først — samme modsatte orden som inden i ét. | [src](../../../core/runtime/plugin_lifecycle.py#L312) |
| method | `Registret.ryd_tomme` | `(self)` | Fjern omfang uden poster. Returnerer antallet der blev ryddet. | [src](../../../core/runtime/plugin_lifecycle.py#L318) |
| method | `Registret.navne` | `(self)` | — | [src](../../../core/runtime/plugin_lifecycle.py#L327) |
| method | `Registret.status` | `(self)` | Hvad Centralen skal kunne vise. | [src](../../../core/runtime/plugin_lifecycle.py#L331) |
| function | `koer_nedlukning` | `(trin, *, navn=…)` | Kør en håndholdt nedluknings-liste i DEN GIVNE orden, og rapportér. | [src](../../../core/runtime/plugin_lifecycle.py#L345) |

## `core/runtime/process_lifecycle.py`
_Lukker processen ned? Ét sted der ejer svaret._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `markér_nedlukning` | `(grund=…)` | Sig at processen er på vej ned. Idempotent. | [src](../../../core/runtime/process_lifecycle.py#L46) |
| function | `lukker_ned` | `()` | Er processen på vej ned? Spørg ved en naturlig grænse, ikke midt i noget. | [src](../../../core/runtime/process_lifecycle.py#L57) |
| function | `grund` | `()` | — | [src](../../../core/runtime/process_lifecycle.py#L63) |
| function | `installer_signalvagt` | `()` | Sæt flaget når SIGNALET ankommer — ikke når lifespan når sin shutdown. | [src](../../../core/runtime/process_lifecycle.py#L68) |
| function | `nulstil_til_test` | `()` | Kun til tests — en proces vender ikke tilbage fra nedlukning. | [src](../../../core/runtime/process_lifecycle.py#L115) |

## `core/runtime/process_lock.py`
_Lås på tværs af PROCESSER (api og runtime er to uvicorn-processer paa samme maskine)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `exclusive_file_lock` | `(path)` | — | [src](../../../core/runtime/process_lock.py#L20) |
| function | `run_exclusive_rebuild` | `(lock_path, artifact, build)` | Kør ``build`` hvis ingen anden proces har bygget ``artifact`` mens vi ventede paa laasen. | [src](../../../core/runtime/process_lock.py#L31) |

## `core/runtime/profile_composer.py`
_Profil-komponisten — Fase 9 i DeepSeek-harness-spec'en._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `EffektivProfil` | `` | Resultatet af en komposition — og det en kørsel gemmer om sig selv. | [src](../../../core/runtime/profile_composer.py#L66) |
| method | `EffektivProfil.hash` | `(self)` | Hash over det EFFEKTIVE resultat, ikke over navnet. | [src](../../../core/runtime/profile_composer.py#L75) |
| method | `EffektivProfil.forklar` | `(self)` | Hvad Mission Control skal kunne vise. Exit-kriteriet kræver at | [src](../../../core/runtime/profile_composer.py#L87) |
| method | `EffektivProfil.haandhaevelse` | `(self)` | Maalt virkelighed for de tre akser i kriterium 7. | [src](../../../core/runtime/profile_composer.py#L108) |
| method | `EffektivProfil.afvigelser` | `(self)` | Hvor holder virkeligheden ikke hvad profilen lover? | [src](../../../core/runtime/profile_composer.py#L121) |
| function | `_er_indsnaevring` | `(akse, fra, til)` | Bevæger `til` sig væk fra «mest tilladt» i forhold til `fra`? | [src](../../../core/runtime/profile_composer.py#L139) |
| function | `komponer` | `(lag, *, navn=…)` | Sæt lagene sammen i rækkefølge. Senere lag vinder — undtagen sikkerhed, | [src](../../../core/runtime/profile_composer.py#L154) |

## `core/runtime/profile_enforcement.py`
_ANMODET vs FAKTISK — Fase 9, exit-kriterium 7._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Skygge` | `` | Håndhæveren findes, men er slået fra. Hverken «mangler» eller «fejlet». | [src](../../../core/runtime/profile_enforcement.py#L52) |
| function | `_maal_sandkasse` | `()` | Sandkassen har en ægte håndhæver — samme kilde som exec-stien. | [src](../../../core/runtime/profile_enforcement.py#L65) |
| function | `_maal_kryds_session` | `()` | Findes der en gate på kontekst fra andre sessioner? | [src](../../../core/runtime/profile_enforcement.py#L94) |
| function | `_maal_telemetri` | `()` | Findes der en gate på udgående telemetri? | [src](../../../core/runtime/profile_enforcement.py#L111) |
| function | `maal` | `(anmodet=…)` | Anmodet vs faktisk for hver af de tre akser. | [src](../../../core/runtime/profile_enforcement.py#L132) |
| function | `afvigelser` | `(maalt)` | Hvor holder virkeligheden ikke hvad profilen lover? | [src](../../../core/runtime/profile_enforcement.py#L170) |

## `core/runtime/profiles.py`
_De navngivne profiler — Fase 9 i DeepSeek-harness-spec'en._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `byg` | `(navn, *, overstyring=…)` | Den effektive profil for `navn`, eventuelt med en kørselsspecifik | [src](../../../core/runtime/profiles.py#L105) |
| function | `kendte` | `()` | — | [src](../../../core/runtime/profiles.py#L122) |

## `core/runtime/provider_router.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_provider_router_registry` | `()` | — | [src](../../../core/runtime/provider_router.py#L21) |
| function | `configure_provider_router_entry` | `(*, provider, model, auth_mode, auth_profile, base_url, api_key, lane, set_visible)` | — | [src](../../../core/runtime/provider_router.py#L33) |
| function | `provider_router_summary` | `()` | — | [src](../../../core/runtime/provider_router.py#L128) |
| function | `main_agent_target` | `()` | — | [src](../../../core/runtime/provider_router.py#L165) |
| function | `main_agent_selection` | `()` | — | [src](../../../core/runtime/provider_router.py#L186) |
| function | `select_main_agent_target` | `(*, provider, model, auth_profile=…)` | — | [src](../../../core/runtime/provider_router.py#L203) |
| function | `resolve_provider_router_target` | `(*, lane)` | — | [src](../../../core/runtime/provider_router.py#L265) |
| function | `provider_router_lane_targets` | `()` | — | [src](../../../core/runtime/provider_router.py#L331) |
| function | `list_provider_router_targets` | `(*, lane)` | — | [src](../../../core/runtime/provider_router.py#L336) |
| function | `_provider_surface` | `(item)` | — | [src](../../../core/runtime/provider_router.py#L371) |
| function | `_model_surface` | `(item)` | — | [src](../../../core/runtime/provider_router.py#L389) |
| function | `_latest_model_for_lane` | `(*, registry, lane)` | — | [src](../../../core/runtime/provider_router.py#L399) |
| function | `_configured_main_agent_targets` | `(*, registry)` | — | [src](../../../core/runtime/provider_router.py#L416) |
| function | `_configured_target_match` | `(*, registry, provider, model)` | — | [src](../../../core/runtime/provider_router.py#L458) |
| function | `_readiness_hint` | `(*, provider, auth_mode, auth_profile)` | — | [src](../../../core/runtime/provider_router.py#L470) |
| function | `_provider_entry` | `(*, registry, provider)` | — | [src](../../../core/runtime/provider_router.py#L483) |
| function | `_provider_auth_mode` | `(*, provider, registry)` | — | [src](../../../core/runtime/provider_router.py#L494) |
| function | `_provider_base_url` | `(*, provider, registry)` | — | [src](../../../core/runtime/provider_router.py#L501) |
| function | `_credentials_ready` | `(*, provider, auth_profile)` | — | [src](../../../core/runtime/provider_router.py#L508) |
| function | `_upsert_provider` | `(items, entry)` | — | [src](../../../core/runtime/provider_router.py#L525) |
| function | `_upsert_model` | `(items, entry)` | — | [src](../../../core/runtime/provider_router.py#L534) |
| function | `_default_registry` | `()` | — | [src](../../../core/runtime/provider_router.py#L547) |
| function | `_normalize_simple_id` | `(value, *, label)` | — | [src](../../../core/runtime/provider_router.py#L554) |
| function | `_normalize_auth_mode` | `(value)` | — | [src](../../../core/runtime/provider_router.py#L561) |
| function | `_ollama_model_exists` | `(*, registry, model)` | Er *model* tilgængelig i den kørende Ollama? | [src](../../../core/runtime/provider_router.py#L568) |
| function | `_normalize_profile` | `(value)` | — | [src](../../../core/runtime/provider_router.py#L590) |
| function | `_normalize_lane` | `(value)` | — | [src](../../../core/runtime/provider_router.py#L597) |
| function | `_now` | `()` | — | [src](../../../core/runtime/provider_router.py#L604) |

## `core/runtime/readonly_shared.py`
_Een delt, skrivebeskyttet SQLite-forbindelse pr. traad til friske tjek paa hver request._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_SharedHandle` | `` | Ser ud som en forbindelse; ``close()`` afslutter en evt. aaben transaktion men lukker IKKE forbindelsen, | [src](../../../core/runtime/readonly_shared.py#L19) |
| method | `_SharedHandle.__init__` | `(self, conn)` | — | [src](../../../core/runtime/readonly_shared.py#L23) |
| method | `_SharedHandle.__getattr__` | `(self, name)` | — | [src](../../../core/runtime/readonly_shared.py#L26) |
| method | `_SharedHandle.close` | `(self)` | — | [src](../../../core/runtime/readonly_shared.py#L29) |
| function | `shared_readonly` | `(db_path)` | — | [src](../../../core/runtime/readonly_shared.py#L36) |

## `core/runtime/refresh_tokens.py`
_Refresh-token-rotation (spec §22.6)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hash` | `(token)` | — | [src](../../../core/runtime/refresh_tokens.py#L26) |
| function | `_now` | `()` | — | [src](../../../core/runtime/refresh_tokens.py#L30) |
| function | `_kv` | `()` | — | [src](../../../core/runtime/refresh_tokens.py#L34) |
| function | `_index_add` | `(user_id, h)` | — | [src](../../../core/runtime/refresh_tokens.py#L39) |
| function | `issue_refresh_token` | `(user_id, *, canonical_generation=…)` | Udsted en ny refresh-token til brugeren. Returnerer den RÅ token (vises kun | [src](../../../core/runtime/refresh_tokens.py#L51) |
| function | `_verified_refresh_record` | `(token)` | — | [src](../../../core/runtime/refresh_tokens.py#L90) |
| function | `verify_refresh_token` | `(token)` | Returnér user_id hvis refresh-token er gyldig (aktiv + ikke udløbet), ellers None. | [src](../../../core/runtime/refresh_tokens.py#L120) |
| function | `_deactivate` | `(h)` | — | [src](../../../core/runtime/refresh_tokens.py#L126) |
| function | `rotate_refresh_token` | `(token, *, app_id=…)` | Veksl en refresh-token til et nyt access+refresh-par. Den gamle refresh-token | [src](../../../core/runtime/refresh_tokens.py#L137) |
| function | `revoke_all` | `(user_id)` | Invalidér ALLE brugerens refresh-tokens (§22.6 + !revoke-override). Returnerer | [src](../../../core/runtime/refresh_tokens.py#L173) |

## `core/runtime/revision_guard.py`
_Kontrakt-revisionsvagt mod blandede revisioner i sikkerhedslaget._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MixedRevisionError` | `` | Rejses når sikkerhedslagets filer på disk ikke matcher en samlet revision. | [src](../../../core/runtime/revision_guard.py#L55) |
| method | `MixedRevisionError.__init__` | `(self, violations)` | — | [src](../../../core/runtime/revision_guard.py#L58) |
| class | `FileStamp` | `` | Målt tilstand (mtime + sha256) for én kontrakt-bærende fil på disk. | [src](../../../core/runtime/revision_guard.py#L65) |
| class | `RevisionSnapshot` | `` | Fastfrosset boot-øjebliksbillede af sikkerhedslagets kontrakt-filer. | [src](../../../core/runtime/revision_guard.py#L74) |
| function | `_sha256_file` | `(path)` | Beregn SHA-256 hex-digest af en fil uden skjulte sideeffekter. | [src](../../../core/runtime/revision_guard.py#L83) |
| function | `_git_head_sha` | `(repo_root)` | Returnér HEAD-SHA hvis `repo_root` er et git-repo, ellers None. | [src](../../../core/runtime/revision_guard.py#L92) |
| function | `_git_dirty_paths` | `(repo_root, rel_paths)` | Returnér de stier blandt `rel_paths` der afviger fra git HEAD (inkl. untracked). | [src](../../../core/runtime/revision_guard.py#L109) |
| function | `snapshot_contract_files` | `(repo_root, files=…, *, process_start_epoch=…)` | Læs mtime og SHA-256 for de angivne kontrakt-filer uden at afvise. | [src](../../../core/runtime/revision_guard.py#L140) |
| function | `assert_boot_revision_consistent` | `(repo_root, files=…, *, process_start_epoch=…, require_clean_head=…)` | Boot-vagt: nægt start hvis en kontrakt-bærende fil er nyere end processtart. | [src](../../../core/runtime/revision_guard.py#L172) |
| function | `assert_runtime_unchanged` | `(snapshot)` | Runtime-vagt: afvis hvis en kontrakt-fil er ændret på disk efter boot. | [src](../../../core/runtime/revision_guard.py#L207) |

## `core/runtime/run_profile.py`
_Hvilken profil koerer en given koersel under — Fase 9._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `profil_navn_for` | `(run, *, research=…)` | Profilnavnet for en koersel. Falder altid ud i noget kendt. | [src](../../../core/runtime/run_profile.py#L30) |
| function | `_synlig_profil` | `(run)` | Ejeren eller et husstandsmedlem? | [src](../../../core/runtime/run_profile.py#L45) |
| function | `profil_for` | `(run, *, research=…, overstyring=…)` | Den effektive profil for en koersel — klar til at gemmes paa raekken. | [src](../../../core/runtime/run_profile.py#L83) |

## `core/runtime/runtime_json_io.py`
_Safe read/merge/write helpers for runtime.json._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RuntimeJsonUlaeselig` | `` | runtime.json findes men er tom/ulæselig/ikke et JSON-objekt: skrivning nægtes (den bærer stadig nøglerne og må ikke overskrives). | [src](../../../core/runtime/runtime_json_io.py#L54) |
| class | `RuntimeJsonBackupFejl` | `` | Backup af den eksisterende fil kunne ikke gennemføres og verificeres: hovedfilen er IKKE rørt. | [src](../../../core/runtime/runtime_json_io.py#L58) |
| class | `RuntimeJsonStalePayload` | `` | Updaten ligner et helt (muligvis forældet) dokument i stedet for en ændring. | [src](../../../core/runtime/runtime_json_io.py#L62) |
| class | `RuntimeJsonKonflikt` | `` | ``forventet`` matcher ikke den nuværende værdi (compare-and-set). | [src](../../../core/runtime/runtime_json_io.py#L66) |
| function | `_sti` | `(path)` | Kalderens egen sti hvis angivet (moduler med egen SETTINGS_FILE, tests), ellers husets runtime.json (opløses ved KALD, ikke ved import). | [src](../../../core/runtime/runtime_json_io.py#L70) |
| function | `_laas` | `(sti)` | Cross-process-lås om læs-flet-skriv. Selve låsefilen er 0600. | [src](../../../core/runtime/runtime_json_io.py#L78) |
| function | `read_runtime_raw` | `()` | Return current runtime.json as a plain dict. Empty dict if file missing (LÆSNING; skrivning nægter ulæselige filer). | [src](../../../core/runtime/runtime_json_io.py#L92) |
| function | `_fsync_mappe` | `(mappe)` | fsync af den overliggende mappe: uden den kan en omdøbning/oprettelse gå tabt ved strømtab selv om filens indhold er fsync'et. | [src](../../../core/runtime/runtime_json_io.py#L102) |
| function | `_ryd_gamle_tmp` | `(mappe)` | Fjern efterladte skjulte tmp-filer (afbrudte skrivninger) ældre end en time. Rører aldrig endelige navne (backups/hovedfil). | [src](../../../core/runtime/runtime_json_io.py#L116) |
| function | `_prune_old_backups` | `(mappe=…)` | Rotation. Kaldes KUN efter en vellykket hovedskrivning — aldrig før (en fejlet skrivning må ikke koste en recovery-mulighed). | [src](../../../core/runtime/runtime_json_io.py#L130) |
| function | `_skriv_backup` | `(payload, mappe)` | Skriv, fsync, VERIFICÉR og publicér atomisk (hardlink) under det endelige navn. Fejl → ``RuntimeJsonBackupFejl`` (hovedfilen er urørt). | [src](../../../core/runtime/runtime_json_io.py#L147) |
| function | `_atomisk_skriv` | `(path, data)` | Unik midlertidig fil (``mkstemp`` → 0600 fra første øjeblik), fsync, atomisk ``os.replace``, fsync af mappen. Aldrig et fast tmp-navn, aldrig umask. | [src](../../../core/runtime/runtime_json_io.py#L180) |
| function | `_laes_eksisterende` | `(sti)` | (rå bytes, parset dict). MANGLER filen → (b"", {}). Findes den men er tom, kun whitespace, ulæselig eller ikke et objekt → ``RuntimeJsonUlaeselig`` | [src](../../../core/runtime/runtime_json_io.py#L197) |
| function | `_audit` | `(foer, efter, hvem)` | Auditspor: KUN nøglenavne, aldrig værdier. Skelner ny nøgle / ændret / sat til eksplicit null / ny nøgle med null, og registrerer afkortning. | [src](../../../core/runtime/runtime_json_io.py#L214) |
| function | `_skriv_flettet` | `(updates, hvem, kun_hvis_fraværende=…, path=…, *, forventet=…, tillad_helt_dokument=…)` | — | [src](../../../core/runtime/runtime_json_io.py#L242) |
| function | `write_runtime_merged` | `(updates, *, path=…, forventet=…, tillad_helt_dokument=…)` | Merge `updates` into runtime.json, writing atomically under an exclusive lock. | [src](../../../core/runtime/runtime_json_io.py#L267) |
| function | `set_if_absent` | `(key, value, *, path=…)` | Sæt ``key`` KUN hvis den mangler/er tom — under låsen — og returnér den værdi der nu gælder. Til engangsgenerering (KEK, auth-secret): | [src](../../../core/runtime/runtime_json_io.py#L277) |
| function | `create_if_missing` | `(text, *, path=…)` | Opret runtime.json (0600 fra første øjeblik) hvis den ikke findes (en EKSISTERENDE fil — også en tom — overskrives aldrig). True hvis oprettet. | [src](../../../core/runtime/runtime_json_io.py#L284) |

## `core/runtime/secrets.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MailConfig` | `` | — | [src](../../../core/runtime/secrets.py#L18) |
| function | `_backup_file` | `()` | — | [src](../../../core/runtime/secrets.py#L27) |
| function | `_missing_key_message` | `(key)` | — | [src](../../../core/runtime/secrets.py#L31) |
| function | `ensure_runtime_file_perms` | `()` | Garantér at runtime.json kun er læsbar af ejeren (0600). | [src](../../../core/runtime/secrets.py#L41) |
| function | `_parse_int` | `(value, key)` | — | [src](../../../core/runtime/secrets.py#L59) |
| function | `read_runtime_key` | `(key, env_override=…, *, as_int=…)` | Read a top-level key from ~/.jarvis-v2/config/runtime.json. | [src](../../../core/runtime/secrets.py#L68) |
| function | `mail_config` | `()` | — | [src](../../../core/runtime/secrets.py#L103) |

## `core/runtime/session_generation_live_fence.py`
_Experimental scoped SQL capability; no production trigger is installed here._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `pilot_enabled` | `()` | — | [src](../../../core/runtime/session_generation_live_fence.py#L12) |
| function | `reset` | `(conn)` | — | [src](../../../core/runtime/session_generation_live_fence.py#L17) |
| function | `authorize` | `(conn, *, table, operation, session_id, generation, owner, workspace)` | — | [src](../../../core/runtime/session_generation_live_fence.py#L24) |
| function | `event_insert_transaction` | `(conn, *, session_id, generation, owner, workspace, lease_owner, lease_token)` | Lock and verify the current session and lease before granting one table capability. | [src](../../../core/runtime/session_generation_live_fence.py#L51) |

## `core/runtime/session_generation_live_schema.py`
_Experimental event-table fence. It is never installed automatically._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `install_event_fence` | `(conn)` | — | [src](../../../core/runtime/session_generation_live_schema.py#L9) |

## `core/runtime/session_generation_stop.py`
_Explicit database stop for a future session-generation migration._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_transaction` | `(conn)` | — | [src](../../../core/runtime/session_generation_stop.py#L14) |
| function | `engage` | `(conn)` | Stop writes on the listed tables, including writes from old workers. | [src](../../../core/runtime/session_generation_stop.py#L19) |
| function | `release` | `(conn)` | Refuse to reopen until a persistent live generation fence exists. | [src](../../../core/runtime/session_generation_stop.py#L37) |

## `core/runtime/session_handle.py`
_`SessionHandle` — én ejer, én lease, én sekvens._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SessionFormatError` | `` | Sessionens format kan ikke åbnes. Bærer hvilken slags. | [src](../../../core/runtime/session_handle.py#L63) |
| method | `SessionFormatError.__init__` | `(self, verdict, besked)` | — | [src](../../../core/runtime/session_handle.py#L66) |
| class | `NotWritable` | `` | Der blev forsøgt en skrivning gennem et skrivebeskyttet håndtag. | [src](../../../core/runtime/session_handle.py#L71) |
| class | `SessionHeader` | `` | Uforanderlig. Skrives ÉN gang ved oprettelsen og ændres aldrig. | [src](../../../core/runtime/session_handle.py#L76) |
| method | `SessionHeader.as_json` | `(self)` | — | [src](../../../core/runtime/session_handle.py#L87) |
| function | `_ensure_header_column` | `(conn)` | — | [src](../../../core/runtime/session_handle.py#L93) |
| function | `write_header` | `(session_id, *, generation=…)` | Skriv headeren én gang. Et andet forsøg er en fejl, ikke en opdatering. | [src](../../../core/runtime/session_handle.py#L100) |
| function | `read_header` | `(session_id)` | — | [src](../../../core/runtime/session_handle.py#L119) |
| function | `classify_format` | `(session_id)` | Fire udfald der kan skelnes. En session uden header er `current`: | [src](../../../core/runtime/session_handle.py#L142) |
| class | `SessionHandle` | `` | Ejerskabet gjort til noget man holder. Brug som context manager. | [src](../../../core/runtime/session_handle.py#L159) |
| method | `SessionHandle.__init__` | `(self, session_id, *, owner, token, header, format_verdict, session_generation=…, session_owner=…, session_workspace=…)` | — | [src](../../../core/runtime/session_handle.py#L162) |
| method | `SessionHandle.writable` | `(self)` | — | [src](../../../core/runtime/session_handle.py#L179) |
| method | `SessionHandle.token` | `(self)` | — | [src](../../../core/runtime/session_handle.py#L183) |
| method | `SessionHandle.session_generation` | `(self)` | The session row captured at open; 0 means no row existed. | [src](../../../core/runtime/session_handle.py#L187) |
| method | `SessionHandle.session_owner` | `(self)` | The owner captured with the session generation at open. | [src](../../../core/runtime/session_handle.py#L192) |
| method | `SessionHandle.session_workspace` | `(self)` | The canonical owner's workspace, or None when provenance is unknown. | [src](../../../core/runtime/session_handle.py#L197) |
| method | `SessionHandle.seq` | `(self)` | — | [src](../../../core/runtime/session_handle.py#L201) |
| method | `SessionHandle.append` | `(self, event)` | Læg i kø. Intet rører databasen før `flush()` eller `close()`. | [src](../../../core/runtime/session_handle.py#L206) |
| method | `SessionHandle.flush` | `(self)` | Skriv køen som ÉN batch. Returnerer antal skrevne hændelser. | [src](../../../core/runtime/session_handle.py#L222) |
| method | `SessionHandle._projicer` | `(self)` | Kør projektionerne EFTER commit — kun for en kanonisk session. | [src](../../../core/runtime/session_handle.py#L245) |
| method | `SessionHandle.close` | `(self)` | Flush og GIV LEASE'N FRA DIG. Uden det venter næste proces på | [src](../../../core/runtime/session_handle.py#L274) |
| method | `SessionHandle.__enter__` | `(self)` | — | [src](../../../core/runtime/session_handle.py#L293) |
| method | `SessionHandle.__exit__` | `(self, *exc)` | — | [src](../../../core/runtime/session_handle.py#L296) |
| function | `_bedoem` | `(session_id)` | — | [src](../../../core/runtime/session_handle.py#L300) |
| function | `open_readonly` | `(session_id)` | Kig uden at tage noget. Skriver intet — heller ikke en lease-række. | [src](../../../core/runtime/session_handle.py#L312) |
| function | `open_for_write` | `(session_id, *, owner, ttl_s=…)` | Tag skriveretten. Returnerer et skrivebeskyttet håndtag hvis en anden | [src](../../../core/runtime/session_handle.py#L319) |

## `core/runtime/session_ledger_crypto.py`
_Protect private message payloads at the durable ledger boundary._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `protect_event` | `(session_id, event, *, conn=…, prepared_keys=…, expected_member=…)` | — | [src](../../../core/runtime/session_ledger_crypto.py#L12) |
| function | `prepare_event_keys` | `(session_id, events, *, expected_member_owner=…, existing_headless_only=…)` | Resolve keys before entering a transaction; encryption rechecks the member. | [src](../../../core/runtime/session_ledger_crypto.py#L42) |
| function | `reveal_event` | `(session_id, event, *, conn=…)` | — | [src](../../../core/runtime/session_ledger_crypto.py#L80) |

## `core/runtime/session_ledger_safe_reveal.py`
_Read scoped ledger ciphertext without creating replacement keys._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `reveal_stamped_event` | `(session_id, event)` | — | [src](../../../core/runtime/session_ledger_safe_reveal.py#L8) |

## `core/runtime/settings.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RuntimeSettings` | `` | — | [src](../../../core/runtime/settings.py#L11) |
| method | `RuntimeSettings.to_dict` | `(self)` | — | [src](../../../core/runtime/settings.py#L763) |
| function | `_som_bool` | `(v)` | Streng bool. bool("false") er True — og et flag i runtime.json skrevet | [src](../../../core/runtime/settings.py#L775) |
| function | `_som_felt` | `(data, defaults, navn)` | Læs ét felt med typen fra standardværdien. | [src](../../../core/runtime/settings.py#L786) |
| function | `load_settings` | `()` | — | [src](../../../core/runtime/settings.py#L819) |
| function | `update_visible_execution_settings` | `(*, visible_model_provider=…, visible_model_name=…, visible_auth_profile=…)` | — | [src](../../../core/runtime/settings.py#L1306) |

## `core/runtime/sqlite_writer_watch.py`
_Observe the main SQLite WAL writer without touching the database or logging SQL._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_site` | `(frame)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L27) |
| class | `ObservedConnection` | `` | Preserve native transaction semantics and the existing SQLite authorizer. | [src](../../../core/runtime/sqlite_writer_watch.py#L35) |
| method | `ObservedConnection._after_statement` | `(self, sql)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L41) |
| method | `ObservedConnection.execute` | `(self, sql, parameters=…)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L56) |
| method | `ObservedConnection.executemany` | `(self, sql, parameters)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L62) |
| method | `ObservedConnection.executescript` | `(self, sql_script)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L68) |
| method | `ObservedConnection.close` | `(self)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L72) |
| method | `ObservedConnection.commit` | `(self)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L76) |
| method | `ObservedConnection.rollback` | `(self)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L80) |
| method | `ObservedConnection.__exit__` | `(self, *args)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L84) |
| function | `_owner` | `(lines, device, inode)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L91) |
| function | `_read_owner` | `(shm)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L108) |
| function | `_caller` | `(frame)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L122) |
| function | `_inflight` | `()` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L128) |
| function | `_details` | `(pid, now)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L141) |
| function | `_observe` | `(shm, stop)` | — | [src](../../../core/runtime/sqlite_writer_watch.py#L158) |
| function | `start` | `(db_path)` | One sampler per API/runtime lifespan. Return its shutdown callback. | [src](../../../core/runtime/sqlite_writer_watch.py#L177) |

## `core/runtime/state_store.py`
_Tiny JSON-file state store for module-globals that must survive restart._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_path` | `(name)` | — | [src](../../../core/runtime/state_store.py#L37) |
| function | `_meld_fejl` | `(name, handling, exc)` | Gør en state-fejl SYNLIG: WARNING + anomali-kanal. Self-safe. | [src](../../../core/runtime/state_store.py#L41) |
| function | `load_json` | `(name, default)` | Read ``state/<name>.json``; return ``default`` if missing/corrupt. | [src](../../../core/runtime/state_store.py#L66) |
| function | `load_json_private_strict` | `(name, default)` | Strictly load an owner-only file, tightening legacy modes before reading. | [src](../../../core/runtime/state_store.py#L83) |
| function | `er_ulaesbar` | `(name)` | True naar filen findes, har indhold, men ikke kan parses som JSON. | [src](../../../core/runtime/state_store.py#L120) |
| function | `save_json` | `(name, data)` | Atomically persist ``data`` to ``state/<name>.json``. | [src](../../../core/runtime/state_store.py#L150) |
| function | `save_json_strict` | `(name, data)` | Atomically persist JSON and propagate failures to authoritative callers. | [src](../../../core/runtime/state_store.py#L166) |
| class | `PrivateStoreError` | `` | A private state file could not be written or is not private. Never carries the content. | [src](../../../core/runtime/state_store.py#L192) |
| function | `save_json_private` | `(name, data)` | Atomically persist JSON that must never be readable by anyone but the owner. FAILS CLOSED. | [src](../../../core/runtime/state_store.py#L196) |
| function | `load_json_private` | `(name, default)` | Read a private store, refusing to trust one that is not private: a file readable by group or others is | [src](../../../core/runtime/state_store.py#L233) |
| function | `med_laas` | `(name)` | Serialisér read-modify-write paa én state-fil paa tvaers af processer. | [src](../../../core/runtime/state_store.py#L251) |
| function | `aendret_ns` | `(name)` | Filens mtime i nanosekunder, eller 0 naar den ikke findes. | [src](../../../core/runtime/state_store.py#L273) |

## `core/runtime/token_renewal.py`
_Fornyelse af bearer-tokens — så en klient ikke låses ude af tiden alene._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/runtime/token_renewal.py#L80) |
| function | `_afkod_uden_udloeb` | `(raw)` | Verificér signatur + udsteder, men LAD udløb passere. | [src](../../../core/runtime/token_renewal.py#L84) |
| function | `_gemt_bruger` | `(user_id)` | Slå brugeren op i BEGGE kartoteker. | [src](../../../core/runtime/token_renewal.py#L106) |
| function | `_klem_rolle` | `(token_rolle, gemt)` | Laveste af (token-rolle, gemt rolle). Ukendt bruger → token-rollen. | [src](../../../core/runtime/token_renewal.py#L130) |
| function | `_husk_jti` | `(user_id, jti)` | Skriv jti'en i brugerens liste, så den kan sortlistes senere. | [src](../../../core/runtime/token_renewal.py#L145) |
| function | `udloebs_alder_dage` | `(raw_token)` | Hvor mange dage er tokenet udløbet? Kun til LOGNING. | [src](../../../core/runtime/token_renewal.py#L163) |
| function | `renew` | `(raw_token, *, now=…)` | Veksl et bearer-token til et friskt et. | [src](../../../core/runtime/token_renewal.py#L189) |
| function | `revoke_user_tokens` | `(user_id)` | Sortlist alle fornyede tokens for én bruger. Returnerer antallet. | [src](../../../core/runtime/token_renewal.py#L312) |

## `core/runtime/work_ref.py`
_Én præfikset reference til et stykke arbejde — og ét sted at opløse den._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `UgyldigReference` | `` | Referencen kan ikke opløses. Rejses hellere end at gætte en art. | [src](../../../core/runtime/work_ref.py#L62) |
| function | `lav` | `(art, id_)` | Byg en reference. Afviser ukendte arter og tomme id'er. | [src](../../../core/runtime/work_ref.py#L66) |
| function | `opløs` | `(reference)` | `art:id` → `(art, id)`. Afviser alt den ikke kan opløse. | [src](../../../core/runtime/work_ref.py#L88) |
| function | `er_gyldig` | `(reference)` | Kan referencen opløses? Til steder der skal filtrere, ikke fejle. | [src](../../../core/runtime/work_ref.py#L109) |
| function | `lager_for` | `(reference)` | Hvilket lager peger referencen ind i? Til fejlbeskeder og flader. | [src](../../../core/runtime/work_ref.py#L118) |
| function | `fra_run` | `(run_id)` | Genvej for den hyppigste rod: en synlig eller autonom kørsel. | [src](../../../core/runtime/work_ref.py#L124) |
| function | `fra_task` | `(task_id)` | — | [src](../../../core/runtime/work_ref.py#L129) |

## `core/runtime/workspace_paths.py`
_Workspace path resolver — single source of truth for filesystem layout._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `NoUserContextError` | `` | Raised when workspace_dir() is called without a resolvable user_id. | [src](../../../core/runtime/workspace_paths.py#L17) |
| function | `_jarvis_home` | `()` | JARVIS_HOME resolved at call time (so tests can override via env). | [src](../../../core/runtime/workspace_paths.py#L26) |
| function | `shared_dir` | `()` | Jarvis' own state. All users see the same instance. | [src](../../../core/runtime/workspace_paths.py#L31) |
| function | `workspace_dir` | `(user_id=…)` | Per-relation workspace. Defaults to current_user_id() from context. | [src](../../../core/runtime/workspace_paths.py#L40) |
| function | `heartbeat_home` | `()` | Heartbeatets hjem — Jarvis' EGEN rytme, ikke en brugers. | [src](../../../core/runtime/workspace_paths.py#L65) |
| function | `heartbeat_state_path` | `()` | Den fulde sti til heartbeatets tilstand. ÉT svar, ét sted. | [src](../../../core/runtime/workspace_paths.py#L87) |
| function | `heartbeat_policy_path` | `()` | Den fulde sti til heartbeatets policy (HEARTBEAT.md). | [src](../../../core/runtime/workspace_paths.py#L92) |
| function | `workspace_dir_or_owner` | `()` | workspace_dir() with an owner fallback, then shared/ as last resort. | [src](../../../core/runtime/workspace_paths.py#L97) |
| function | `_user_id_to_workspace_name` | `(user_id)` | Resolve user_id → workspace folder name. | [src](../../../core/runtime/workspace_paths.py#L121) |
| function | `rent_mappe_eller_filnavn` | `(navn)` | Et BLOT navn — ingen sti, ingen `..`. Tom streng når det ikke er det. | [src](../../../core/runtime/workspace_paths.py#L157) |
| function | `published_files_dir` | `(user_id=…, *, opret=…)` | Hvor ÉN brugers udgivne filer bor. `~/.jarvis-v2/files/u/<workspace>/`. | [src](../../../core/runtime/workspace_paths.py#L179) |
| function | `published_file_path` | `(filnavn, user_id=…, *, opret_mappe=…)` | Den fulde sti til ÉN brugers fil. Rejser ValueError på en sti. | [src](../../../core/runtime/workspace_paths.py#L226) |

## `core/runtime/ws_auth.py`
_Legitimation paa en WebSocket — uden at skrive tokenet i adgangsloggen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_foerste_bearer` | `(vaerdi)` | — | [src](../../../core/runtime/ws_auth.py#L41) |
| function | `token_fra_handshake` | `(headers)` | Find tokenet i et WS-handshake. | [src](../../../core/runtime/ws_auth.py#L48) |
| function | `verificer` | `(token)` | Verificér tokenet. Returnerer claims, eller None hvis det ikke holder. | [src](../../../core/runtime/ws_auth.py#L77) |
| function | `kraeves_auth` | `()` | Er auth slaaet til i denne runtime? | [src](../../../core/runtime/ws_auth.py#L94) |
| function | `_private_familier` | `()` | — | [src](../../../core/runtime/ws_auth.py#L129) |
| function | `er_ejer` | `(krav)` | Ejer = rollen «owner» i et verificeret token. Uden token (auth slået fra, | [src](../../../core/runtime/ws_auth.py#L139) |
| function | `til_klient` | `(item, *, ejer)` | Hvad der må sendes til denne klient, eller None. | [src](../../../core/runtime/ws_auth.py#L147) |

