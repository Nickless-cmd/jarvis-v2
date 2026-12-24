# `core.services.19` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/impulse_executor.py`
_Impulse Executor — konverterer impulser til konkrete handlinger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ExecutedAction` | `` | Record of an impulse that was executed as a concrete action. | [src](../../../core/services/impulse_executor.py#L96) |
| function | `select_action` | `(direction, strength)` | Select the most appropriate action for a given direction and strength. | [src](../../../core/services/impulse_executor.py#L122) |
| function | `execute_impulse` | `(impulse)` | Execute a single impulse — convert it to a concrete action. | [src](../../../core/services/impulse_executor.py#L145) |
| function | `_perform_action` | `(action_type, direction, topic, strength)` | Actually perform the selected action. Returns (result, detail). | [src](../../../core/services/impulse_executor.py#L215) |
| function | `_action_push_initiative` | `(direction, topic, strength)` | Push an initiative to the initiative queue. | [src](../../../core/services/impulse_executor.py#L246) |
| function | `_action_search_memory` | `(topic)` | Search memory for related information. | [src](../../../core/services/impulse_executor.py#L262) |
| function | `_action_deep_analyze` | `(topic)` | Trigger a deep analysis. | [src](../../../core/services/impulse_executor.py#L271) |
| function | `_action_propose_edit` | `(topic)` | Propose a source edit. | [src](../../../core/services/impulse_executor.py#L280) |
| function | `_action_notify` | `(action_type, direction, topic, strength)` | Notify the user about an impulse. | [src](../../../core/services/impulse_executor.py#L289) |
| function | `_action_adjust_mood` | `(direction)` | Adjust mood based on retreat impulse. | [src](../../../core/services/impulse_executor.py#L300) |
| function | `_action_journal` | `(topic, strength)` | Write a project journal entry. | [src](../../../core/services/impulse_executor.py#L309) |
| function | `_action_compose_outreach` | `(direction, topic, strength)` | Spor-1: compose and send an outreach message via outreach_composer. | [src](../../../core/services/impulse_executor.py#L318) |
| function | `_observe_impulse_tick` | `(*, pending, executed, starved)` | EGRESS-FRI liveness til Centralen (rettet 2026-07-01: var central().observe). Kaster aldrig. | [src](../../../core/services/impulse_executor.py#L344) |
| function | `run_impulse_executor_tick` | `()` | Run one tick of the impulse executor. | [src](../../../core/services/impulse_executor.py#L355) |
| function | `get_execution_log` | `(limit=…)` | Return recent execution log entries. | [src](../../../core/services/impulse_executor.py#L404) |
| function | `snapshot` | `()` | Return serializable snapshot of executor state. | [src](../../../core/services/impulse_executor.py#L409) |

## `core/services/in_flight_runs.py`
_In-flight run tracker for resume-after-interrupt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `StaleRecoveryClaim` | `` | A superseded recovery generation attempted to mutate durable truth. | [src](../../../core/services/in_flight_runs.py#L48) |
| function | `_med_laas` | `()` | Serialize recovery-journal read/modify/write across API and runtime. | [src](../../../core/services/in_flight_runs.py#L53) |
| function | `_proc_start_ticks` | `(pid)` | Start-tid for ``pid`` (Linux: ``/proc/<pid>/stat`` felt 22). | [src](../../../core/services/in_flight_runs.py#L74) |
| function | `current_owner` | `()` | Denne proces' identitet: ``<pid>:<starttime>``. | [src](../../../core/services/in_flight_runs.py#L102) |
| function | `_producer_process` | `()` | Stable service role for locating a run's process-local stream. | [src](../../../core/services/in_flight_runs.py#L112) |
| function | `owner_still_alive` | `(owner)` | Kører den proces der ejer posten stadig? | [src](../../../core/services/in_flight_runs.py#L123) |
| function | `_load` | `()` | — | [src](../../../core/services/in_flight_runs.py#L149) |
| function | `_save` | `(records)` | — | [src](../../../core/services/in_flight_runs.py#L160) |
| function | `_ryd_afsluttede` | `(records)` | Fjern afsluttede poster ældre end opbevaringen. Giver antallet fjernet. | [src](../../../core/services/in_flight_runs.py#L178) |
| function | `_mutate` | `(fn)` | — | [src](../../../core/services/in_flight_runs.py#L197) |
| function | `_record_key` | `(records, identity)` | — | [src](../../../core/services/in_flight_runs.py#L208) |
| function | `_family` | `(records, key)` | ``key`` og de poster der deler dens task_id eller run_id. | [src](../../../core/services/in_flight_runs.py#L218) |
| function | `_replay_uncommitted` | `(rec)` | Har posten gemt replay-evidens, hvis terminal endnu ikke er committet? | [src](../../../core/services/in_flight_runs.py#L227) |
| function | `_defer_completion` | `(records, key)` | Udskyd «completed», hvis et led i opgaven mangler sin gemte terminal. | [src](../../../core/services/in_flight_runs.py#L233) |
| function | `_promote_pending_completion` | `(records, key)` | Terminalen er gemt: frigiv den udskudte «completed» (inde i ``_mutate``). | [src](../../../core/services/in_flight_runs.py#L264) |
| function | `_iso` | `(value=…)` | — | [src](../../../core/services/in_flight_runs.py#L275) |
| function | `_parsed` | `(value)` | — | [src](../../../core/services/in_flight_runs.py#L279) |
| function | `_check_claim` | `(rec, *, expected_generation, expected_owner)` | — | [src](../../../core/services/in_flight_runs.py#L287) |
| function | `mark_started` | `(*, run_id, session_id, user_message, kind=…, provider=…, model=…, task_id=…, recovery_generation=…, recovery_attempt=…, recovery_limit=…, approval_mode=…, thinking_mode=…, tool_scope=…, surface=…, force_user_id=…, local_tool_exec=…)` | Record that a run is in flight. Keyed by run_id (unique). | [src](../../../core/services/in_flight_runs.py#L298) |
| function | `stempl_genoptagelse` | `(*, run_id, session_id=…, task_id=…, recovery_attempt=…, recovery_generation=…)` | Skriv kaedenummeret paa en genoptagelse FOER den journalfoerer sig selv. | [src](../../../core/services/in_flight_runs.py#L410) |
| function | `aktiv_kaede_nr` | `(session_id)` | Hvilket forsoeg i raekken er samtalens NYESTE synlige koersel? | [src](../../../core/services/in_flight_runs.py#L464) |
| function | `aktiv_kaede` | `(session_id)` | Samtalens aktive kæde: ``(kaedenummer, opgavens id)`` for den NYESTE post. | [src](../../../core/services/in_flight_runs.py#L492) |
| function | `aktiv_kaede_for_opgave` | `(session_id, task_id)` | Hvor langt er DENNE opgaves kæde nået? 0 = ingen post for opgaven. | [src](../../../core/services/in_flight_runs.py#L520) |
| function | `stempl_aktiv_kaede` | `(*, run_id, session_id, origin=…, task_id=…)` | Stempl samtalens aktive kæde paa et nyt run. True = der blev stemplet. | [src](../../../core/services/in_flight_runs.py#L567) |
| function | `_genoptagelse_opbrugt` | `(rec)` | Er genoptagelses-budgettet brugt op? Saa er posten OPGIVET, ikke i gang. | [src](../../../core/services/in_flight_runs.py#L637) |
| function | `recovery_snapshot` | `(session_id)` | Hvad er der at genoptage for DENNE samtale? `None` = ingenting. | [src](../../../core/services/in_flight_runs.py#L651) |
| function | `_kvitter_varsel` | `(task_id)` | Varslet er hentet — sig det ikke igen. | [src](../../../core/services/in_flight_runs.py#L747) |
| function | `queue_steer` | `(run_id, text)` | Gem en brugerbesked der ikke kunne leveres til en kørende tur. | [src](../../../core/services/in_flight_runs.py#L769) |
| function | `mark_tool` | `(run_id, tool_name)` | Update the last-tool-attempted hint for an in-flight run. | [src](../../../core/services/in_flight_runs.py#L795) |
| function | `mark_completed` | `(run_id)` | Clear an in-flight record on success/fail/cancel — all the same to us; | [src](../../../core/services/in_flight_runs.py#L815) |
| function | `mark_interrupted` | `(run_id, *, reason=…, summary=…)` | Keep an in-flight record as a resumable interrupted run. | [src](../../../core/services/in_flight_runs.py#L827) |
| function | `settle_recovering` | `(run_id, *, reason, summary=…, checkpoint_ref=…, recovery_limit=…, expected_generation=…, expected_owner=…, final_synthesis_pending=…)` | Durably make a run claimable without erasing its task identity. | [src](../../../core/services/in_flight_runs.py#L845) |
| function | `get_record` | `(identity)` | Return a copy of one task/run record without changing ownership. | [src](../../../core/services/in_flight_runs.py#L895) |
| function | `settle_waiting` | `(run_id, *, reason)` | Persist a user/approval wait without making the task dispatchable. | [src](../../../core/services/in_flight_runs.py#L902) |
| function | `settle_terminal` | `(run_id, *, status, reason=…, expected_generation=…, expected_owner=…)` | Persist a genuine terminal state and revoke every recovery claim. | [src](../../../core/services/in_flight_runs.py#L920) |
| function | `claim_due_recovery` | `(*, owner, lease_seconds=…, now=…)` | Atomically claim one due visible recovery task. | [src](../../../core/services/in_flight_runs.py#L1008) |
| function | `renew_recovery_lease` | `(task_id, generation, *, owner, lease_seconds=…, now=…)` | — | [src](../../../core/services/in_flight_runs.py#L1150) |
| function | `release_recovery_claim` | `(task_id, generation, *, owner, reason, retry_after_s, attempted=…, now=…)` | Giv kravet tilbage. | [src](../../../core/services/in_flight_runs.py#L1179) |
| function | `_friskere_end` | `(rec, graense)` | Er posten ung nok til at vaere en genoptagelses-kandidat? | [src](../../../core/services/in_flight_runs.py#L1276) |
| function | `interrupted_for_session` | `(session_id)` | Return the most recent in-flight record for this session, or None. | [src](../../../core/services/in_flight_runs.py#L1311) |
| function | `stopped_for_session` | `(session_id)` | Returnér det run brugeren stoppede i denne samtale — hvis stoppet stadig | [src](../../../core/services/in_flight_runs.py#L1371) |
| function | `list_running_orphans` | `(stale_after_s, *, dying_owner=…)` | Return ``running`` records whose OWNER is gone — i.e. genuine zombies. | [src](../../../core/services/in_flight_runs.py#L1424) |
| function | `levende_koersler` | `(*, session_id=…, max_alder_s=…)` | Records der LEVER lige nu — cross-proces. Ren læsning, ingen skrivning. | [src](../../../core/services/in_flight_runs.py#L1481) |
| function | `clear_session` | `(session_id)` | Drop all in-flight records for a session (used when user explicitly | [src](../../../core/services/in_flight_runs.py#L1537) |
| function | `classify_resume_intent` | `(user_message)` | Classify whether a user message should resume an interrupted run. | [src](../../../core/services/in_flight_runs.py#L1551) |
| function | `interruption_prompt_section` | `(session_id, user_message=…)` | Format an interrupted record as a system-prompt block, or None. | [src](../../../core/services/in_flight_runs.py#L1563) |
| function | `stopped_prompt_section` | `(session_id)` | Formatér et brugerstoppet run som system-prompt-blok — eller None. | [src](../../../core/services/in_flight_runs.py#L1629) |

## `core/services/inbox_agent_results_view.py`
_Read-only projection of scoped agent results into the canonical inbox collector._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `read_agent_results` | `(scope)` | — | [src](../../../core/services/inbox_agent_results_view.py#L5) |

## `core/services/inbox_binding.py`
_Exact inbox homes and closed source policy, backed by existing identity/state._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InboxScope` | `` | — | [src](../../../core/services/inbox_binding.py#L33) |
| class | `SourceAuthority` | `` | — | [src](../../../core/services/inbox_binding.py#L43) |
| class | `AdmissionDecision` | `` | — | [src](../../../core/services/inbox_binding.py#L58) |
| function | `register_source_authority` | `(kind, resolver)` | Install a reviewed source adapter; this cannot expand the source policy. | [src](../../../core/services/inbox_binding.py#L67) |
| function | `canonical_owner` | `(value)` | — | [src](../../../core/services/inbox_binding.py#L76) |
| function | `_session_scope` | `(owner, session)` | Only a durable session creation owner is binding evidence. | [src](../../../core/services/inbox_binding.py#L81) |
| function | `_validate_scope` | `(scope)` | — | [src](../../../core/services/inbox_binding.py#L110) |
| function | `validate_scope` | `(scope)` | — | [src](../../../core/services/inbox_binding.py#L121) |
| function | `capture_authenticated_scope` | `()` | — | [src](../../../core/services/inbox_binding.py#L128) |
| function | `capture_booking_scope` | `(origin_session_id=…)` | Validate an explicit authenticated booking address; never change read scope. | [src](../../../core/services/inbox_binding.py#L144) |
| function | `authority_from_dict` | `(raw)` | — | [src](../../../core/services/inbox_binding.py#L166) |
| function | `authority_dict` | `(authority)` | — | [src](../../../core/services/inbox_binding.py#L172) |
| function | `evaluate_authority` | `(kind, source_id, occurrence_id, *, expected=…, action=…)` | — | [src](../../../core/services/inbox_binding.py#L176) |
| function | `ejer_matcher` | `(row_owner, scope_owner)` | Tilhører rækkens ``bruger_id`` det scope-ejer-id den skal matche? Præcist match, ellers (flag ``inbox_alias_laesning``) kun et | [src](../../../core/services/inbox_binding.py#L231) |
| function | `decision_for_item` | `(post, *, action=…)` | — | [src](../../../core/services/inbox_binding.py#L244) |
| function | `item_in_scope` | `(post, scope)` | — | [src](../../../core/services/inbox_binding.py#L256) |
| function | `scoped_items` | `(scope, *, limit=…, offset=…)` | Scope before count/limit; unknown differs from empty. | [src](../../../core/services/inbox_binding.py#L261) |

## `core/services/inbox_decisions.py`
_Bounded source decisions (done/drop) for the unified inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SourceEffectResult` | `` | — | [src](../../../core/services/inbox_decisions.py#L20) |
| function | `_server_close_source` | `()` | Lazy server-owned lookup of inbox_state._luk_kilden; never caller-injectable. | [src](../../../core/services/inbox_decisions.py#L27) |
| function | `_spor_afgjort` | `(owner_id, post_id, action, source_kind, grund=…)` | — | [src](../../../core/services/inbox_decisions.py#L34) |
| function | `_adapter_decision_hook` | `(source_kind)` | — | [src](../../../core/services/inbox_decisions.py#L50) |
| function | `_plan_source_effect` | `(fresh, authority, action, *, bevis, reason)` | Closed lock-free source-decision policy; no blanket trust of arbitrary kinds. | [src](../../../core/services/inbox_decisions.py#L59) |
| function | `_interpret_source_response` | `(res, *, allow_bool_true=…)` | — | [src](../../../core/services/inbox_decisions.py#L103) |
| function | `_execute_source_effect` | `(reserved, authority, action, *, reason, bevis)` | Run source effect outside SQLite TX under the reserved durable fence. | [src](../../../core/services/inbox_decisions.py#L131) |
| function | `decide` | `(bruger_id, post_id, *, action, reason=…, bevis=…)` | Execute a bounded manual `done` or `drop` decision. | [src](../../../core/services/inbox_decisions.py#L186) |
| function | `done` | `(bruger_id, post_id, bevis=…)` | Kvittér en bunden indbakke-opgave i den aktuelle autentificerede session. | [src](../../../core/services/inbox_decisions.py#L341) |
| function | `drop` | `(bruger_id, post_id, reason)` | Afvis en bunden indbakke-opgave med begrundelse i den aktuelle autentificerede session. | [src](../../../core/services/inbox_decisions.py#L346) |

## `core/services/inbox_gate.py`
_Indbakkens to-trins forudsætning i mutationspunktet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_gate_tændt` | `()` | — | [src](../../../core/services/inbox_gate.py#L72) |
| function | `_foer_blok` | `()` | — | [src](../../../core/services/inbox_gate.py#L84) |
| function | `_aegte_kald` | `(vaerktoejsnavn, argumenter)` | Det ÆGTE navn OG de ægte argumenter, også ad en indpakket vej. | [src](../../../core/services/inbox_gate.py#L93) |
| function | `_gaar_til_en_anden` | `(navn, argumenter)` | Er dette en udgående besked til en ANDEN bruger end Bjørn? | [src](../../../core/services/inbox_gate.py#L129) |
| function | `_gatende_poster` | `(bruger_id)` | Åbne poster der MÅ gate. `None` = kunne ikke læses (fail-open). | [src](../../../core/services/inbox_gate.py#L151) |
| function | `_system_maerke` | `()` | — | [src](../../../core/services/inbox_gate.py#L216) |
| function | `_spor` | `(kind, payload)` | Publicér til eventbussen. Kaster aldrig. | [src](../../../core/services/inbox_gate.py#L229) |
| function | `_varsel` | `(poster)` | — | [src](../../../core/services/inbox_gate.py#L247) |
| function | `_naegtelse` | `(poster, navn)` | — | [src](../../../core/services/inbox_gate.py#L255) |
| function | `_ukvitterede_fejlede_agenter` | `(bruger_id)` | Pending same-scope terminale agent-resultater. `None` ved ukendt scope (blokerer aldrig globalt). | [src](../../../core/services/inbox_gate.py#L264) |
| function | `_agent_kvittering_naegtelse` | `(ider, navn, *, missing_recovery_tool=…)` | — | [src](../../../core/services/inbox_gate.py#L280) |
| function | `_flugtvej_findes` | `()` | Er det native kvitteringsvaerktoej (`inbox_ack`) tilgaengeligt i aktuelt scope? | [src](../../../core/services/inbox_gate.py#L303) |
| function | `_agent_kvittering_gate` | `(bruger_id, navn)` | Bloker alle tilsvarende mutationer (via `applicable_mutation`) ved ukvitterede | [src](../../../core/services/inbox_gate.py#L324) |
| function | `haandter_inbox_gate_fejl` | `(vaerktoejsnavn, argumenter, exc, *, tur=…)` | Smal fejlhaandtering for executor's inbox_gate-except: obligatoriske | [src](../../../core/services/inbox_gate.py#L386) |
| function | `evaluer_inbox_mutation` | `(bruger_id, vaerktoejsnavn, argumenter=…, *, tur=…)` | Skal `vaerktoejsnavn` nægtes, eller skal der bare påmindes? | [src](../../../core/services/inbox_gate.py#L430) |

## `core/services/inbox_gate_effect.py`
_Use existing effect classification equally across inbox mutation transports._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `applicable_mutation` | `(name, arguments)` | — | [src](../../../core/services/inbox_gate_effect.py#L7) |

## `core/services/inbox_identity.py`
_Ejer-identitet for indbakken: ÉN autoritativ vej, fail-closed, og en reviewet migrering af legacy-rækker._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ryd_cache` | `()` | — | [src](../../../core/services/inbox_identity.py#L42) |
| function | `kanonisk_ejer_cachet` | `(token)` | Som ``kanonisk_ejer`` men må svare fra den korte cache. KUN til visning/orientering — aldrig til en | [src](../../../core/services/inbox_identity.py#L47) |
| function | `kanonisk_ejer` | `(token, *, frisk=…)` | Det kanoniske bruger-id for ``token`` (kanonisk id eller verificeret ekstern id), ellers ``None``. | [src](../../../core/services/inbox_identity.py#L53) |
| function | `verificerede_aliaser` | `(kanonisk)` | Kanonisk id + de aliaser der slaar TILBAGE til det. Et alias der ikke gor det droppes (tvetydigt/uverificeret). | [src](../../../core/services/inbox_identity.py#L79) |
| function | `er_samme_ejer` | `(a, b)` | Sand kun hvis begge opløses til SAMME aktive kanoniske bruger. Ukendt/tvetydigt på en af siderne → falsk. | [src](../../../core/services/inbox_identity.py#L96) |

## `core/services/inbox_idle_waker.py`
_One automatic user-turn boundary: verified exact-home inbox admissions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_wakeup_records` | `()` | Fyrede, sprangte vækninger — nøglet på `wakeup_id`. | [src](../../../core/services/inbox_idle_waker.py#L25) |
| function | `_er_moden` | `(post, *, vaekninger)` | Er en dispatchbar post MODEN — melder kilden selv at den er klar? | [src](../../../core/services/inbox_idle_waker.py#L42) |
| function | `_task_id_fra_kilde` | `(kilde_id)` | Udtræk opgave-id'et fra en recurring-posts `kilde_id`. | [src](../../../core/services/inbox_idle_waker.py#L101) |
| function | `kandidater` | `(bruger_id)` | Åbne, gatende poster for brugeren — dem der må starte et run. | [src](../../../core/services/inbox_idle_waker.py#L112) |
| function | `_noget_koerer` | `()` | Kører der et run lige nu? Sensorfejl blokerer konservativt en vækning. | [src](../../../core/services/inbox_idle_waker.py#L192) |
| function | `_session_er_aktiv` | `(session_id)` | Tjek den konkrete målsamtale, ikke kun ejerens aktuelle standardsession. | [src](../../../core/services/inbox_idle_waker.py#L210) |
| function | `_alder_minutter` | `(post, *, nu=…)` | Hvor længe posten har været AKTUEL — ikke hvor længe rækken har eksisteret. | [src](../../../core/services/inbox_idle_waker.py#L242) |
| function | `_peer_vaek_session` | `()` | Den faste fælles samtale — oprettet idempotent, så der ALTID er en modtager. | [src](../../../core/services/inbox_idle_waker.py#L295) |
| function | `_maal_session` | `(post)` | Only the verified persisted home. No resolver may substitute a session. | [src](../../../core/services/inbox_idle_waker.py#L313) |
| function | `_kilde_maa_vaekke_chat` | `(post)` | — | [src](../../../core/services/inbox_idle_waker.py#L322) |
| function | `_exact_terminal_outcome` | `(run_id, callback_outcome)` | The autonomous wrapper can say completed for a cancelled visible run. | [src](../../../core/services/inbox_idle_waker.py#L328) |
| function | `_start_run` | `(tekst, *, session_id, user_id, task_id=…, permission_session=…, origin=…, max_tool_calls=…, max_seconds=…, tool_scope=…, kilde_id=…, kildetype=…, ekstra_kilde_ids=…, afregn=…, admission_claim=…)` | Start only a durable claimed occurrence in its verified home. | [src](../../../core/services/inbox_idle_waker.py#L352) |
| function | `_direktiv` | `(post)` | — | [src](../../../core/services/inbox_idle_waker.py#L540) |
| function | `_dispatch_tekst` | `(post)` | Run-direktivet for posten. | [src](../../../core/services/inbox_idle_waker.py#L557) |
| function | `_publicer_vaekning_startet` | `(post, kilde_id)` | Udgiv `self_wakeup.dispatched` NÅR runnet er startet — ikke før. | [src](../../../core/services/inbox_idle_waker.py#L606) |
| function | `_reconcile_sources` | `(bruger_id)` | — | [src](../../../core/services/inbox_idle_waker.py#L640) |
| function | `vaek_paa_aabne_poster` | `(*, bruger_id)` | Admit exact-home occurrences independently; unknown occupancy queues. | [src](../../../core/services/inbox_idle_waker.py#L696) |

## `core/services/inbox_importance.py`
_Shared importance and delivery policy for Jarvis' inbox surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `normalize_importance` | `(value, *, default=…)` | — | [src](../../../core/services/inbox_importance.py#L11) |
| function | `is_round_worthy` | `(value)` | — | [src](../../../core/services/inbox_importance.py#L16) |
| function | `prompt_order` | `(item)` | Unseen always wins, then importance, then durable creation order. | [src](../../../core/services/inbox_importance.py#L20) |

## `core/services/inbox_legacy_repair.py`
_Idempotent repair of open inbox rows that predate owner-binding (binding_version=0)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_journal_sources` | `(owner)` | kilde_id -> (kind, source_id, occurrence) fra durable wake-journal. | [src](../../../core/services/inbox_legacy_repair.py#L31) |
| function | `_set_reason` | `(row_id, reason)` | — | [src](../../../core/services/inbox_legacy_repair.py#L51) |
| function | `repair_legacy_unbound` | `(*, owner, dry_run=…)` | Bind det der kan bindes; markér resten. Idempotent (bundne rækker springes over). | [src](../../../core/services/inbox_legacy_repair.py#L62) |

## `core/services/inbox_operational_rules.py`
_One stable, role-aware inbox instruction shared by live and warmer prompts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `operational_rules` | `(*, role, scope)` | — | [src](../../../core/services/inbox_operational_rules.py#L5) |
| function | `visible_rules_instruction` | `(*, workspace_dir, template_dir, read_section)` | Existing visible rules plus one operational owner, with no inbox/store reads. | [src](../../../core/services/inbox_operational_rules.py#L42) |

## `core/services/inbox_owner_migration.py`
_Reviewet, idempotent migrering af indbakkeraekker fra ejerens legacy-id til det kanoniske bruger-id (rev. 2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MigreringAfvist` | `` | Migreringen må ikke starte (ukendt ejer, ændret plan, uafklaret kollision, …). INTET er skrevet. | [src](../../../core/services/inbox_owner_migration.py#L83) |
| class | `MigreringAfbrudt` | `` | Migreringen blev stoppet efter at være begyndt. ``rapport`` viser præcis hvad der allerede er committet. | [src](../../../core/services/inbox_owner_migration.py#L87) |
| method | `MigreringAfbrudt.__init__` | `(self, status, besked, rapport)` | — | [src](../../../core/services/inbox_owner_migration.py#L90) |
| function | `_db_sti` | `(db_path)` | — | [src](../../../core/services/inbox_owner_migration.py#L96) |
| function | `_laas_sti` | `()` | Låsidentiteten er DATABASEFILEN (opløst sti) — ikke en proces-, HOME- eller cache-mappe-afhængig sti. Alle processer og | [src](../../../core/services/inbox_owner_migration.py#L103) |
| function | `raekke_hash` | `(row)` | Hash over ALLE kolonner. Enhver ændring — også i en kolonne vi ikke tænker på — giver en anden hash. | [src](../../../core/services/inbox_owner_migration.py#L112) |
| function | `_aaben` | `(row)` | — | [src](../../../core/services/inbox_owner_migration.py#L117) |
| function | `_ro_forbindelse` | `(db_path)` | — | [src](../../../core/services/inbox_owner_migration.py#L121) |
| function | `_grupper` | `(conn, kanonisk, legacy)` | Alle kandidater pr. KILDEIDENTITET: rækker under hvert verificeret legacy-alias OG det kanoniske id. | [src](../../../core/services/inbox_owner_migration.py#L128) |
| function | `_noegle` | `(kt, kilde)` | — | [src](../../../core/services/inbox_owner_migration.py#L143) |
| function | `planlaeg` | `(owner, *, db_path=…, losninger=…, forelder_digest=…)` | Skrivebeskyttet plan over en EGEN read-only forbindelse. ``owner`` SKAL være et kanonisk id. | [src](../../../core/services/inbox_owner_migration.py#L147) |
| function | `_regnskab` | `(handlinger, kanonisk)` | Afstemning: ``i_alt`` tæller ALLE medlemmer i berørte grupper, altså legacy-rækker PLUS kanoniske kollisionspartnere. | [src](../../../core/services/inbox_owner_migration.py#L219) |
| function | `_ensure_log` | `(conn)` | — | [src](../../../core/services/inbox_owner_migration.py#L241) |
| function | `_log` | `(conn, plan, portion, handling, row, survivor, bekraeftelse=…)` | Dataminimering: ``raekke_hash`` (sha256 over HELE den uændrede række før handlingen) er den verificérbare lineage. For en | [src](../../../core/services/inbox_owner_migration.py#L255) |
| function | `_sletning_afventer` | `(owner)` | Ejeren er tombstonet eller har et erasure-job: migreringen må hverken starte eller commit'e (fail-closed). | [src](../../../core/services/inbox_owner_migration.py#L269) |
| function | `_frisk_identitet_ok` | `(plan)` | Identiteten genvalideres FRISKT: samme kanoniske ejer og PRÆCIS de aliaser planen blev godkendt med. | [src](../../../core/services/inbox_owner_migration.py#L279) |
| function | `_afbryd` | `(status, besked, ud)` | — | [src](../../../core/services/inbox_owner_migration.py#L287) |
| function | `_portion` | `(vaerdi)` | Portionsstørrelsen: et helt tal >= 1. Nul, negativ, bool, flydende og ugyldig afvises (aldrig stiltiende rettet). | [src](../../../core/services/inbox_owner_migration.py#L291) |
| function | `anvend` | `(owner, *, forventet_digest, losninger=…, portion=…, uafklarede=…, forelder_digest=…)` | Udfør PRÆCIS den plan der har ``forventet_digest``. Se modulets docstring for kontrakten. | [src](../../../core/services/inbox_owner_migration.py#L298) |
| function | `rest` | `(owner, *, db_path=…)` | Antal rækker der stadig ligger under et verificeret legacy-alias (0 = ingen rest). | [src](../../../core/services/inbox_owner_migration.py#L383) |
| function | `_laeseret_afvist` | `(owner)` | Tom streng = tilladt; ellers grunden. Kræver: eksplicit owner-rolle, ikke en ekstern agentkanal, samme KANONISKE identitet | [src](../../../core/services/inbox_owner_migration.py#L393) |
| function | `laes_log` | `(owner, *, db_path=…)` | Loggen for ``owner`` — KUN for den autentificerede ejer med eksplicit owner-authority. Alt andet afvises. | [src](../../../core/services/inbox_owner_migration.py#L412) |
| function | `slet_log_for` | `(owner)` | Slet en ejers logposter (kaldes af erasure-vejen). Kræver et kanonisk id; returnerer antal slettede. | [src](../../../core/services/inbox_owner_migration.py#L430) |

## `core/services/inbox_prompt_assembly.py`
_One read-only operational inbox projection at the dynamic prompt boundary._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `add_inbox_attention` | `(add, on_error)` | — | [src](../../../core/services/inbox_prompt_assembly.py#L5) |

## `core/services/inbox_prompt_section.py`
_Prompt section formatter for the unified inbox (bounded, read-only)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Candidate` | `` | — | [src](../../../core/services/inbox_prompt_section.py#L37) |
| class | `_SectionSummary` | `` | — | [src](../../../core/services/inbox_prompt_section.py#L49) |
| function | `_bruger_id` | `()` | Return the authenticated user id from inbox_state (or empty string). | [src](../../../core/services/inbox_prompt_section.py#L60) |
| function | `_sanitize_text` | `(value)` | — | [src](../../../core/services/inbox_prompt_section.py#L70) |
| function | `_is_safe_id` | `(raw_id)` | — | [src](../../../core/services/inbox_prompt_section.py#L79) |
| function | `_format_safe_line` | `(raw_id, raw_linje)` | — | [src](../../../core/services/inbox_prompt_section.py#L88) |
| function | `_parse_nonneg_int` | `(value)` | — | [src](../../../core/services/inbox_prompt_section.py#L103) |
| function | `_unknown_notice` | `(reason, *, status=…)` | — | [src](../../../core/services/inbox_prompt_section.py#L117) |
| function | `_render_section` | `(*, active_sections, selected, total_all, total_blockers, verified_gate_count, any_blockers_unknown, any_hidden_unknown, explicit_complete, explicit_partial, explicit_unknown, unknown_structure, excluded_counts_unknown)` | — | [src](../../../core/services/inbox_prompt_section.py#L126) |
| function | `inbox_prompt_section` | `()` | Build the bounded, read-only inbox prompt section, or None if verified empty. | [src](../../../core/services/inbox_prompt_section.py#L244) |

## `core/services/inbox_query.py`
_Bounded M4 native inbox read query layer (overview, items, detail)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bound_text` | `(text, limit=…)` | — | [src](../../../core/services/inbox_query.py#L76) |
| function | `_err` | `(code, message, **extra)` | — | [src](../../../core/services/inbox_query.py#L82) |
| function | `_validate_selectors` | `(arguments)` | — | [src](../../../core/services/inbox_query.py#L91) |
| function | `_classify_kind` | `(raw)` | — | [src](../../../core/services/inbox_query.py#L143) |
| function | `_classify_attention` | `(raw)` | — | [src](../../../core/services/inbox_query.py#L157) |
| function | `_namespaced_id` | `(raw)` | — | [src](../../../core/services/inbox_query.py#L179) |
| function | `_normalize_item` | `(raw)` | — | [src](../../../core/services/inbox_query.py#L190) |
| function | `_sort_key` | `(it)` | — | [src](../../../core/services/inbox_query.py#L231) |
| function | `_scope_hash` | `(snapshot)` | — | [src](../../../core/services/inbox_query.py#L243) |
| function | `_compute_snapshot_id` | `(snapshot, items, sc_hash)` | Clock-independent fingerprint invalidated by scope, binding, revision, item, or coverage changes. | [src](../../../core/services/inbox_query.py#L254) |
| function | `_encode_cursor` | `(sc_hash, kind, attention, snapshot_id, offset)` | — | [src](../../../core/services/inbox_query.py#L280) |
| function | `_decode_and_verify_cursor` | `(cursor, *, sc_hash, kind, attention, snapshot_id, total_filtered)` | — | [src](../../../core/services/inbox_query.py#L288) |
| function | `_compact_item` | `(it)` | — | [src](../../../core/services/inbox_query.py#L315) |
| function | `_detail_item` | `(it)` | — | [src](../../../core/services/inbox_query.py#L327) |
| function | `_coverage_summary` | `(snapshot)` | — | [src](../../../core/services/inbox_query.py#L342) |
| function | `_resolve_detail` | `(items, query_id)` | — | [src](../../../core/services/inbox_query.py#L353) |
| function | `_coverage_line` | `(snapshot)` | — | [src](../../../core/services/inbox_query.py#L370) |
| function | `_format_overview_text` | `(snapshot, counts, preview, has_more, sel)` | — | [src](../../../core/services/inbox_query.py#L379) |
| function | `_format_items_text` | `(snapshot, counts, page, offset, has_more)` | — | [src](../../../core/services/inbox_query.py#L409) |
| function | `_format_detail_text` | `(snapshot, item)` | — | [src](../../../core/services/inbox_query.py#L423) |
| function | `query_inbox` | `(bruger_id, arguments=…, *, nu_ts=…, kilder=…, collector=…)` | Execute a bounded native inbox read query over the canonical scoped snapshot. | [src](../../../core/services/inbox_query.py#L436) |

## `core/services/inbox_reminders_view.py`
_Read-only reminder projection into the existing scoped inbox collector._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `read_scoped_reminders` | `(scope)` | — | [src](../../../core/services/inbox_reminders_view.py#L7) |

## `core/services/inbox_routines_view.py`
_Read-only projection of exact-home canonical routines into the unified inbox (M4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_CorruptRecordError` | `` | Raised when a routine row has missing or malformed persisted payloads. | [src](../../../core/services/inbox_routines_view.py#L49) |
| function | `_decrypt_blob_readonly` | `(owner_user_id, blob, *, key)` | — | [src](../../../core/services/inbox_routines_view.py#L53) |
| function | `_open_json_readonly` | `(owner_user_id, blob, *, key)` | — | [src](../../../core/services/inbox_routines_view.py#L64) |
| function | `_valid_iso_due` | `(raw)` | — | [src](../../../core/services/inbox_routines_view.py#L72) |
| function | `_iso_to_ts` | `(iso_value)` | — | [src](../../../core/services/inbox_routines_view.py#L85) |
| function | `_schedule_summary` | `(trigger_kind, trigger_config)` | — | [src](../../../core/services/inbox_routines_view.py#L94) |
| function | `_read_persisted_next_due_readonly` | `(conn, tables, raw_rows)` | Extract actual persisted trigger next-due timestamps only; never invent due. | [src](../../../core/services/inbox_routines_view.py#L117) |
| function | `_read_owner_routine_rows_readonly` | `(owner_user_id, *, scope, principal)` | Single pure read-only SQLite scan + existing-key read on the same connection. | [src](../../../core/services/inbox_routines_view.py#L169) |
| function | `_project_routine_row` | `(*, routine_id, name, status, version, trigger_kind, trigger_config, next_due, booking, scope, scope_dict, auth, created_at, updated_at, stopped_at)` | — | [src](../../../core/services/inbox_routines_view.py#L286) |
| function | `read_scoped_routines` | `(scope)` | Canonical read-only M4 source collector for current-home booked routines. | [src](../../../core/services/inbox_routines_view.py#L366) |

## `core/services/inbox_source_adapters.py`
_Fixed server-owned source integrations; no caller-injected lifecycle code._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `adapter` | `(kind)` | — | [src](../../../core/services/inbox_source_adapters.py#L20) |
| function | `resolver` | `(kind)` | — | [src](../../../core/services/inbox_source_adapters.py#L25) |
| function | `source_event` | `(post, event)` | — | [src](../../../core/services/inbox_source_adapters.py#L30) |

## `core/services/inbox_state.py`
_Proveniens og bogføring for indbakken._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_spor` | `(kind, payload)` | Publicér til eventbussen. Kaster aldrig — se `inbox_gate._spor`. | [src](../../../core/services/inbox_state.py#L69) |
| function | `kan_dispatch` | `(kildetype)` | Må denne kildetype starte et run når intet kører? Rent opslag. | [src](../../../core/services/inbox_state.py#L188) |
| function | `_autentificeret_bruger_matcher` | `(bruger_id)` | Er den autentificerede principal netop `bruger_id`? | [src](../../../core/services/inbox_state.py#L193) |
| function | `_ejer_workspace` | `()` | Ejerens workspace-navn — `workspace_context`'s EGEN standard. | [src](../../../core/services/inbox_state.py#L240) |
| function | `_ejer_id` | `()` | Ejerens rigtige bruger-id, med workspace-navnet som sidste udvej. | [src](../../../core/services/inbox_state.py#L255) |
| function | `_advar_om_ubundet_fald` | `(rolle)` | Sig ÉN gang at læsningen kørte uden bundet bruger. | [src](../../../core/services/inbox_state.py#L279) |
| function | `bruger_for_workspace` | `(navn)` | Oversæt et workspace-NAVN til et bruger-id. Tom streng når det ikke går. | [src](../../../core/services/inbox_state.py#L298) |
| function | `normaliser_indbakke_bruger` | `(bruger_id)` | Opløs en kendt identitet til den indbakke personen faktisk læses i. | [src](../../../core/services/inbox_state.py#L331) |
| function | `laese_bruger` | `()` | An explicit bound principal, never the default workspace/implicit owner. | [src](../../../core/services/inbox_state.py#L374) |
| function | `verificeret_jarvis_run` | `(oprettende_run_id, bruger_id)` | Er dette Jarvis' EGET arbejde, i et run der kører nu, for denne bruger? | [src](../../../core/services/inbox_state.py#L384) |
| function | `_levende_run_for_bruger` | `(run_id, bruger_id)` | Står dette run i den DELTE journal som levende — for denne bruger? | [src](../../../core/services/inbox_state.py#L422) |
| function | `_kilde_ejer_kan_loefte` | `(kildetype, kilde_ejer)` | Må KILDENS egen ejer sætte etiketten til `jarvis`? | [src](../../../core/services/inbox_state.py#L450) |
| function | `registrer_kilde` | `(*, bruger_id, kildetype, kilde_id, oprettende_run_id=…, paastaaet_ejer=…, kilde_ejer=…, beskrivelse=…, output_sti=…, output_bytes=…, expires_at=…, afsluttet_ved_registrering=…, bloker=…, session_id=…, importance=…)` | Registrér en kilde i indbakken. Idempotent per (bruger, kildetype, kilde_id). | [src](../../../core/services/inbox_state.py#L465) |
| function | `flag_fra_bruger` | `(*, bruger_id, titel, beskrivelse=…, bloker=…)` | Et menneske flagger noget. Den FJERDE skriver. | [src](../../../core/services/inbox_state.py#L663) |
| function | `_luk_kilden` | `(post)` | Kør kildens egen kvitterings-mekanisme, hvis den har én. | [src](../../../core/services/inbox_state.py#L741) |
| function | `_find_i_kilderne` | `(bruger_id, post_id)` | (kildetype, beskrivelse) for et id visningen VISER men tabellen ikke har. | [src](../../../core/services/inbox_state.py#L814) |
| function | `_hent_eller_optag` | `(bruger_id, post_id)` | Postens række — og opret den hvis KILDEN findes men rækken ikke gør. | [src](../../../core/services/inbox_state.py#L865) |
| function | `_afgoer_sideopgave` | `(bruger_id, post_id, *, decision, reason=…, bevis=…)` | Route en sideopgave til dens eget lager; skriv aldrig inbox_items. | [src](../../../core/services/inbox_state.py#L894) |
| function | `done` | `(bruger_id, post_id, bevis=…)` | Kvittér en ALLEREDE UDFØRT opgave gennem den bundne beslutningsgrænse. | [src](../../../core/services/inbox_state.py#L924) |
| function | `drop` | `(bruger_id, post_id, reason)` | Afvis en åben post med begrundelse gennem den bundne beslutningsgrænse. | [src](../../../core/services/inbox_state.py#L930) |
| function | `afslut_efter_run` | `(bruger_id, post_id, *, udfald, run_id=…, error=…)` | Afregn en post automatisk når det run den vækkede er terminalt. | [src](../../../core/services/inbox_state.py#L936) |
| function | `afregn_doede_vaekninger` | `(bruger_id=…, *, mindste_alder_s=…)` | Afregn vækninger hvis run døde med processen (12/11-2026). | [src](../../../core/services/inbox_state.py#L1036) |
| function | `afregn_terminale_claims` | `(bruger_id=…)` | Afregn ``accepted``-claims hvis admitted run er terminalt i ``visible_runs``. | [src](../../../core/services/inbox_state.py#L1129) |

## `core/services/inbox_view.py`
_Indbakken som LÆSEFLADE. Otte sektioner, én linje per post, aldrig payload._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_aegte_poster` | `(bruger_id)` | Åbne poster PLUS de nyligt afgjorte. | [src](../../../core/services/inbox_view.py#L66) |
| function | `_aegte_side_opgaver` | `(bruger_id)` | Kun ejerens åbne sideopgaver; status bliver i side_tasks-lageret. | [src](../../../core/services/inbox_view.py#L80) |
| function | `_aegte_vaekninger` | `(bruger_id)` | `list_wakeups()` er GLOBAL — den har intet brugerfilter. | [src](../../../core/services/inbox_view.py#L88) |
| function | `planlagte_vaekning_ids` | `(bruger_id, kilder=…)` | Vækninger der er PLANLAGT (`pending`) — de venter ikke på nogen. | [src](../../../core/services/inbox_view.py#L110) |
| function | `afgjorte_vaekning_ids` | `(bruger_id, kilder=…)` | Vækninger KILDEN selv har afgjort — deres post skal ikke staa aaben. | [src](../../../core/services/inbox_view.py#L153) |
| function | `_aegte_jobs` | `(bruger_id)` | De TRE rene job-læsninger. Aldrig `liste()`, aldrig shell-sessionerne. | [src](../../../core/services/inbox_view.py#L194) |
| function | `_aegte_godkendelser` | `(bruger_id)` | `recent_tool_intent_approval_requests` med EKSPLICIT bruger. | [src](../../../core/services/inbox_view.py#L211) |
| function | `_aegte_backlog_tal` | `()` | Hvor mange står i backloggen — ÉT tal, med en adresse. | [src](../../../core/services/inbox_view.py#L227) |
| function | `_aegte_backlog_handling_tal` | `()` | Hvor mange af backloggen der FAKTISK kræver handling. | [src](../../../core/services/inbox_view.py#L259) |
| function | `_aegte_proces_lever` | `(pid)` | Lever processen? `None` = kan ikke afgøres HER. | [src](../../../core/services/inbox_view.py#L290) |
| function | `_std_poster` | `(b)` | — | [src](../../../core/services/inbox_view.py#L315) |
| function | `_std_side_opgaver` | `(b)` | — | [src](../../../core/services/inbox_view.py#L319) |
| function | `_std_vaekninger` | `(b)` | — | [src](../../../core/services/inbox_view.py#L323) |
| function | `_std_jobs` | `(b)` | — | [src](../../../core/services/inbox_view.py#L327) |
| function | `_std_godkendelser` | `(b)` | — | [src](../../../core/services/inbox_view.py#L331) |
| function | `_std_proces_lever` | `(p)` | — | [src](../../../core/services/inbox_view.py#L335) |
| function | `_std_turens_wakeup_id` | `()` | — | [src](../../../core/services/inbox_view.py#L339) |
| function | `_std_backlog_tal` | `()` | — | [src](../../../core/services/inbox_view.py#L343) |
| function | `_std_backlog_handling_tal` | `()` | — | [src](../../../core/services/inbox_view.py#L347) |
| function | `_std_planlagte` | `(_b)` | — | [src](../../../core/services/inbox_view.py#L351) |
| function | `_std_gentagende` | `(_b)` | — | [src](../../../core/services/inbox_view.py#L355) |
| class | `Kilder` | `` | Rene, bruger-afgrænsede læsninger. Ingen af dem muterer. | [src](../../../core/services/inbox_view.py#L360) |
| function | `_indenfor_workspace` | `(sti, bruger_id, *, workspace_navn=…)` | Må stien vises? Uden for brugerens autoriserede workspace: nej. | [src](../../../core/services/inbox_view.py#L400) |
| function | `_ejer_id` | `()` | Ejerens id — ÉN definition, i `inbox_state`. Aldrig en kopi her. | [src](../../../core/services/inbox_view.py#L449) |
| function | `_min_post` | `(r, bruger_id)` | Er denne rå kilde-post min? | [src](../../../core/services/inbox_view.py#L462) |
| function | `_dubletter_sammen` | `(poster)` | Grupper PRÆSENTATIONEN på (kildetype, beskrivelse) — bevar alle id'er. | [src](../../../core/services/inbox_view.py#L491) |
| function | `_ordn` | `(poster)` | Ældste først, med id som sekundær nøgle. | [src](../../../core/services/inbox_view.py#L569) |
| function | `_med_loft` | `(navn, poster)` | (viste, skjulte). Et loft der ikke siger hvad det skjuler er selv en tavshed. | [src](../../../core/services/inbox_view.py#L583) |
| function | `_med_loft_detaljer` | `(navn, poster)` | (viste, skjulte, blokerende_skjulte, ordnet). | [src](../../../core/services/inbox_view.py#L589) |
| function | `_render_indbakke` | `(bruger_id, *, nu_ts, alle_poster, side_opgaver_raekker, vaekning_raekker, job_raekker, godkendelse_raekker, planlagte_raekker, gentagende_raekker, proces_lever, turens_wake=…, planlagte_vaek_ids=…, afgjorte_vaek_ids=…, ekstra_afgjorte=…, inkluder_sideopgaver=…, filter_min_post=…, backlog_tal=…, backlog_handling_tal=…, workspace_navn=…, kilde_meta=…, group_similar_titles=…, apply_caps=…)` | Delt ren renderer til indbakke-sektioner. Kaldes efter scope-filter. | [src](../../../core/services/inbox_view.py#L606) |
| function | `_byg_indbakke_ren` | `(bruger_id, *, nu_ts=…, kilder=…)` | Privat ren renderer-indgang til legacy/pure-renderer unit tests. | [src](../../../core/services/inbox_view.py#L1124) |
| function | `byg_indbakke` | `(bruger_id, *, nu_ts=…, kilder=…)` | Scope-autoriseret session-indbakke via M1 `current_inbox_scope`. | [src](../../../core/services/inbox_view.py#L1178) |

## `core/services/inbox_view_format.py`
_Pure row formatting shared by the existing inbox projection._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kort` | `(tekst, loft)` | Afkort på et ordskel. Den GEMTE post afkortes aldrig — kun linjen. | [src](../../../core/services/inbox_view_format.py#L28) |
| function | `_bytes_tekst` | `(b)` | `None` ⇒ «stoerrelse ukendt», aldrig «0 B». | [src](../../../core/services/inbox_view_format.py#L37) |
| function | `_alder_dage` | `(fra_iso, nu_ts)` | Hele dage siden `fra_iso`. `None` når tidsstemplet ikke kan læses. | [src](../../../core/services/inbox_view_format.py#L55) |
| function | `_post` | `(*, post_id, status, beskrivelse, ejer, nu_ts, kildetype=…, udfald=…, output_sti=…, output_bytes=…, har_artefakt=…, forfalden_dage=…, alder_dage=…, tid_tekst=…, bloker=…, udloebet=…, importance=…, vist_at=…, created_at=…)` | Byg én post med de seks felter — og ÉN linje, uden payload. | [src](../../../core/services/inbox_view_format.py#L77) |
| function | `_meta_source_id` | `(raekke, kilde_meta)` | — | [src](../../../core/services/inbox_view_format.py#L165) |
| function | `_tilfoej_kilde_meta` | `(post, raekke, kilde_meta, *, kilde_id=…)` | — | [src](../../../core/services/inbox_view_format.py#L177) |

## `core/services/inbox_view_scope.py`
_Scope-before-count read boundary for the unified inbox view (M4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SourceCoverage` | `` | — | [src](../../../core/services/inbox_view_scope.py#L75) |
| method | `SourceCoverage.to_dict` | `(self)` | — | [src](../../../core/services/inbox_view_scope.py#L88) |
| class | `_SourceReadResult` | `` | — | [src](../../../core/services/inbox_view_scope.py#L104) |
| function | `_freshness_iso` | `(nu_ts)` | — | [src](../../../core/services/inbox_view_scope.py#L116) |
| function | `_scope_dict` | `(scope)` | — | [src](../../../core/services/inbox_view_scope.py#L120) |
| function | `_authority_meta` | `(auth)` | — | [src](../../../core/services/inbox_view_scope.py#L131) |
| function | `_empty_section_counts` | `()` | — | [src](../../../core/services/inbox_view_scope.py#L142) |
| function | `_unknown_scope_view` | `(*, reason, nu_ts)` | — | [src](../../../core/services/inbox_view_scope.py#L157) |
| function | `_error_reason` | `(exc)` | — | [src](../../../core/services/inbox_view_scope.py#L201) |
| function | `_safe_er_udloebet` | `(post)` | — | [src](../../../core/services/inbox_view_scope.py#L207) |
| function | `_capture_verified_scope` | `(bruger_id)` | — | [src](../../../core/services/inbox_view_scope.py#L214) |
| function | `_safe_decision_for_item` | `(post)` | — | [src](../../../core/services/inbox_view_scope.py#L246) |
| function | `_safe_evaluate_authority` | `(kind, source_id, occurrence_id, *, expected=…)` | — | [src](../../../core/services/inbox_view_scope.py#L254) |
| function | `_authorize_durable_row` | `(post, scope)` | Verify a durable inbox_items row without touching body/summary fields. | [src](../../../core/services/inbox_view_scope.py#L274) |
| function | `_extract_native_id` | `(raw, id_keys)` | — | [src](../../../core/services/inbox_view_scope.py#L289) |
| function | `_authorize_raw_record` | `(raw, scope, *, default_kind, id_keys)` | Verify a raw source dict through fresh M1 authority. | [src](../../../core/services/inbox_view_scope.py#L297) |
| function | `_compose_reason` | `(*parts)` | — | [src](../../../core/services/inbox_view_scope.py#L346) |
| function | `_filter_raw_rows` | `(source, raw_rows, scope, *, default_kind, id_keys, capped=…, cap_reason=…, extra_errors=…, subsource_failed=…)` | — | [src](../../../core/services/inbox_view_scope.py#L354) |
| function | `_failed_source` | `(source, reason)` | — | [src](../../../core/services/inbox_view_scope.py#L407) |
| function | `_read_default_poster` | `(scope)` | Prefer M1 `scoped_items`, requesting all locally authorized rows in one scan. | [src](../../../core/services/inbox_view_scope.py#L427) |
| function | `_read_injected_poster` | `(scope, reader)` | — | [src](../../../core/services/inbox_view_scope.py#L514) |
| function | `_read_vaekninger` | `(scope, reader)` | — | [src](../../../core/services/inbox_view_scope.py#L579) |
| function | `_read_side_opgaver` | `(scope, reader)` | — | [src](../../../core/services/inbox_view_scope.py#L622) |
| function | `_read_jobs` | `(scope, reader)` | — | [src](../../../core/services/inbox_view_scope.py#L664) |
| function | `_read_godkendelser` | `(scope, reader)` | — | [src](../../../core/services/inbox_view_scope.py#L724) |
| function | `_read_optional_list_source` | `(source, scope, reader, *, default_kind)` | — | [src](../../../core/services/inbox_view_scope.py#L764) |
| function | `_read_gentagende` | `(scope, reader)` | — | [src](../../../core/services/inbox_view_scope.py#L795) |
| class | `ScopedInboxSnapshot` | `` | — | [src](../../../core/services/inbox_view_scope.py#L809) |
| function | `_unknown_snapshot` | `(*, reason, nu_ts)` | — | [src](../../../core/services/inbox_view_scope.py#L836) |
| function | `collect_scoped_inbox` | `(bruger_id, *, nu_ts=…, kilder=…)` | Canonical M4 collector: reads each source once, scoped before count/limit. | [src](../../../core/services/inbox_view_scope.py#L855) |
| function | `project_bounded_view` | `(snapshot)` | Project canonical uncapped snapshot into the bounded public inbox view. | [src](../../../core/services/inbox_view_scope.py#L1082) |
| function | `byg_scoped_indbakke` | `(bruger_id, *, nu_ts=…, kilder=…)` | Public M4 scope-before-count unified inbox read entrypoint. | [src](../../../core/services/inbox_view_scope.py#L1145) |

## `core/services/inbox_vist.py`
_«Vist» = posten stod i en prompt der blev AFSENDT til modeludbyderen. Hverken mere eller mindre._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `aktiv` | `()` | — | [src](../../../core/services/inbox_vist.py#L39) |
| function | `_kanonisk` | `(bruger)` | — | [src](../../../core/services/inbox_vist.py#L48) |
| function | `registrer_sektion` | `(tekst, *, bruger_id, ids)` | Kaldes af prompt-sektionen med den tekst den lige har renderet. Skriver intet i databasen. | [src](../../../core/services/inbox_vist.py#L53) |
| function | `stempl_afsendt` | `(message, *, session_id=…)` | Stempl de poster hvis sektion står ordret i den afsendte prompt. Returnerer antal NYE stempler. Kaster aldrig. | [src](../../../core/services/inbox_vist.py#L67) |
| function | `ryd_til_test` | `()` | — | [src](../../../core/services/inbox_vist.py#L106) |

## `core/services/inbox_wake_common.py`
_Fælles byggeklodser til de fire «system»-vækningskilders inbox-adaptere._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `digest` | `(*parts)` | Stabilt, kort fingeraftryk til occurrence_id (samme input → samme id). | [src](../../../core/services/inbox_wake_common.py#L23) |
| function | `operator_owner` | `()` | Kanonisk ejer-id for systemkilder, eller "" hvis ejeren ikke kan udledes. | [src](../../../core/services/inbox_wake_common.py#L29) |
| function | `silo_scope` | `(owner)` | Ejerens system-silo; kun hvis brugeren findes, ikke er slettet og har workspace. | [src](../../../core/services/inbox_wake_common.py#L39) |
| function | `scope_for` | `(owner, session=…)` | Verificeret session-scope hvis sessionen er ejerens, ellers silo'en. | [src](../../../core/services/inbox_wake_common.py#L52) |
| function | `authority` | `(kind, source_id, occurrence_id, scope, *, lineage, active=…)` | — | [src](../../../core/services/inbox_wake_common.py#L61) |
| function | `wake_gate` | `(kind, auth)` | — | [src](../../../core/services/inbox_wake_common.py#L72) |

## `core/services/indre_puls.py`
_Hjertet må hverken stå stille eller løbe løbsk — og bøgerne skal passe._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Puls` | `` | En tilstand der skal slå i en kendt takt. | [src](../../../core/services/indre_puls.py#L51) |
| class | `Afstemning` | `` | To bøger over det samme arbejde. De skal stemme. | [src](../../../core/services/indre_puls.py#L76) |
| class | `Haendelsesdrevet` | `` | En tilstand der skrives NÅR noget sker — ikke på et ur. | [src](../../../core/services/indre_puls.py#L94) |
| function | `_nu` | `()` | — | [src](../../../core/services/indre_puls.py#L164) |
| function | `_alder_af_kv` | `(noegle)` | Sekunder siden nøglen sidst blev skrevet. `None` = kan ikke aflæses. | [src](../../../core/services/indre_puls.py#L168) |
| function | `_antal` | `(tabel, tidskolonne, siden, hvor=…)` | Rækker i et vindue. `None` = kan ikke tælles (tabellen findes måske ikke). | [src](../../../core/services/indre_puls.py#L185) |
| function | `maal_puls` | `(p, *, vindue_s=…)` | Mål én puls. ``tilstand`` er "frisk", "stille", "loebsk" eller "ukendt". | [src](../../../core/services/indre_puls.py#L202) |
| function | `maal_afstemning` | `(a, *, vindue_s=…)` | Sammenlign to bøger over det samme arbejde. | [src](../../../core/services/indre_puls.py#L243) |
| function | `maal_haendelsesdrevet` | `(h)` | Fyrede driveren uden at tilstanden fulgte med? | [src](../../../core/services/indre_puls.py#L269) |
| function | `_kvitterede` | `()` | Hvad har vi allerede meldt om? | [src](../../../core/services/indre_puls.py#L315) |
| function | `_gem_kvitterede` | `(navne)` | — | [src](../../../core/services/indre_puls.py#L334) |
| function | `tjek` | `(*, meld=…, foerste_koersel=…)` | Mål alt, og meld det der er nyt galt. | [src](../../../core/services/indre_puls.py#L342) |
| function | `_meld` | `(m)` | Send én melding gennem feeden. | [src](../../../core/services/indre_puls.py#L379) |
| function | `build_indre_puls_surface` | `()` | Centralens flade. Læser kun — den melder ikke. | [src](../../../core/services/indre_puls.py#L417) |

## `core/services/inference_identity.py`
_Hvem lavede dette inferenskald, og hvorfor — båret gennem trådskift._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `new_attempt_id` | `()` | En ny intern forsøgs-nøgle. Kollisionsfri uden at spørge nogen. | [src](../../../core/services/inference_identity.py#L61) |
| function | `current_identity` | `()` | Identiteten som den står i DENNE kontekst. Kaster aldrig. | [src](../../../core/services/inference_identity.py#L66) |
| function | `attempt` | `(producer, purpose, *, attempt_id=…)` | Markér ét inferenskald. Yield forsøgs-nøglen så kalderen kan logge den. | [src](../../../core/services/inference_identity.py#L85) |
| function | `bind` | `(producer, purpose, *, attempt_id=…)` | Sæt identiteten for RESTEN af denne kontekst — uden en ``with``-blok. | [src](../../../core/services/inference_identity.py#L113) |
| function | `unbind` | `()` | Ryd identiteten i denne kontekst — husarbejde for en genbrugt tråd. | [src](../../../core/services/inference_identity.py#L139) |
| function | `note_provider_request_id` | `(request_id)` | Gem providerens eget id på det igangværende forsøg. Returnerer det satte. | [src](../../../core/services/inference_identity.py#L148) |
| function | `propagated` | `(fn)` | Bind ``fn`` til den kontekst der er aktiv NU. Kald den derefter i tråden. | [src](../../../core/services/inference_identity.py#L164) |
| function | `spawn` | `(target, *args, **kwargs)` | ``threading.Thread`` der arver identiteten. Drop-in for den rå konstruktør. | [src](../../../core/services/inference_identity.py#L180) |
| function | `export_env` | `()` | Skriv den aktive identitet til miljoeet, saa en subprocess kan arve den. | [src](../../../core/services/inference_identity.py#L212) |
| function | `from_env` | `()` | Laes identiteten fra miljoeet — i en proces der ARVEDE den. | [src](../../../core/services/inference_identity.py#L239) |

## `core/services/infra_sense.py`
_core/services/infra_sense.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tcp_probe` | `(host, port, timeout=…)` | (oppe, latency_ms) — TCP-connect. Undgår ICMP-privilegier; åben port = servicen lever. | [src](../../../core/services/infra_sense.py#L52) |
| function | `poll_reachability` | `()` | Puls på huset: op/ned + latency for hver host → observe(cluster=infra). Self-safe. | [src](../../../core/services/infra_sense.py#L62) |
| function | `_http_json` | `(url, *, headers=…, method=…, body=…, timeout=…)` | — | [src](../../../core/services/infra_sense.py#L83) |
| function | `poll_pihole` | `()` | PiHole DNS-helbred: blok-rate + klienter (spike = mulig malware). Self-safe. | [src](../../../core/services/infra_sense.py#L96) |
| function | `poll_pfsense` | `()` | pfSense gateway-liveness + uptime via REST API (X-API-Key). Read-only. Self-safe. | [src](../../../core/services/infra_sense.py#L128) |
| function | `_ssh_run` | `(target, remote_cmd, timeout=…)` | — | [src](../../../core/services/infra_sense.py#L210) |
| function | `_parse_kv` | `(s)` | — | [src](../../../core/services/infra_sense.py#L221) |
| function | `_check_host_vitals` | `(name, kv)` | Flag ÉN gang pr. tilstand naar en vaerts vitals gaar ud af normalen. Self-safe. | [src](../../../core/services/infra_sense.py#L255) |
| function | `poll_ssh_hosts` | `()` | Dyb health (disk/services/guests) via read-only SSH. Self-safe pr. host. | [src](../../../core/services/infra_sense.py#L282) |
| function | `poll_ha` | `()` | Home Assistant: tilstedeværelse + enheder offline (netværks-/device-signal). Self-safe. | [src](../../../core/services/infra_sense.py#L318) |
| function | `_notify_owner_security` | `(title, message)` | — | [src](../../../core/services/infra_sense.py#L344) |
| function | `_varsle_trusler` | `(dets)` | Én notifikation pr. trussels-TYPE — ikke én pr. kilde-IP. | [src](../../../core/services/infra_sense.py#L379) |
| function | `_pfsense_syslogd_running` | `()` | Lever syslogd-PROCESSEN på pfSense? Via REST-API command_prompt (root-shell, read-only ps). | [src](../../../core/services/infra_sense.py#L422) |
| function | `_pfsense_restart_syslogd` | `()` | AUTO-HEAL: genstart syslogd på pfSense via REST-API command_prompt (root) og bekræft | [src](../../../core/services/infra_sense.py#L445) |
| function | `_syslogd_doedsattest` | `()` | Hvad var der sket lige foer syslogd doede? Samles FOER genstarten. | [src](../../../core/services/infra_sense.py#L462) |
| function | `poll_syslog` | `()` | Dræn pfSense-syslog-detektioner (port-scan/brute-force) → Centralen: observe + incident | [src](../../../core/services/infra_sense.py#L510) |
| function | `_safe` | `(fn)` | — | [src](../../../core/services/infra_sense.py#L613) |
| function | `run_infra_sense_tick` | `(*, trigger=…, last_visible_at=…)` | Cadence-producer: sans huset read-only. Bulletproof — kaster ALDRIG. | [src](../../../core/services/infra_sense.py#L620) |
| function | `register_infra_sense_producer` | `()` | Registrér infra-sansningen som cadence-producer (~hvert 3 min). Read-only. | [src](../../../core/services/infra_sense.py#L636) |

## `core/services/infra_state_surface.py`
_Samlet flade for drifts- og infrastruktur-lagene — de build_*_surface ingen læser havde._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `producer_names` | `()` | Navnene i kald-raekkefoelge — til test og introspektion. | [src](../../../core/services/infra_state_surface.py#L53) |
| function | `_is_live` | `(surface)` | — | [src](../../../core/services/infra_state_surface.py#L58) |
| function | `build_infra_state_surface` | `()` | Kald alle producenter og returnér deres egne signaler. Kaster ALDRIG. | [src](../../../core/services/infra_state_surface.py#L66) |

## `core/services/infra_weather_daemon.py`
_Infra Weather Daemon — "The atmosphere of my system"._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_psutil` | `()` | — | [src](../../../core/services/infra_weather_daemon.py#L67) |
| function | `_system_load` | `()` | — | [src](../../../core/services/infra_weather_daemon.py#L75) |
| function | `_disk_pressure` | `()` | Mål hver sti og afgør niveau — ikke kun den højeste procent. | [src](../../../core/services/infra_weather_daemon.py#L90) |
| function | `_network_latency` | `()` | Lightweight network health check. | [src](../../../core/services/infra_weather_daemon.py#L143) |
| function | `_api_cost_today` | `()` | Sum of TODAY's API costs. | [src](../../../core/services/infra_weather_daemon.py#L186) |
| function | `_process_health` | `()` | Check some expected child processes / threads are alive. | [src](../../../core/services/infra_weather_daemon.py#L213) |
| function | `_weather_label` | `(load, disk_pct, cost)` | Return (label, emoji) — ☀️ clear, 🌧 under pressure, ⛈ critical. | [src](../../../core/services/infra_weather_daemon.py#L232) |
| function | `_compose_report` | `()` | — | [src](../../../core/services/infra_weather_daemon.py#L256) |
| function | `_maybe_emit_critical` | `(report)` | Send ÉN alarm pr. cooldown-vindue — på tværs af processer og genstarter. | [src](../../../core/services/infra_weather_daemon.py#L302) |
| function | `get_weather` | `()` | — | [src](../../../core/services/infra_weather_daemon.py#L358) |
| function | `tick` | `(_seconds=…)` | Dæmonens eget slag — og det ENESTE sted der alarmerer. | [src](../../../core/services/infra_weather_daemon.py#L367) |
| function | `build_infra_weather_surface` | `()` | — | [src](../../../core/services/infra_weather_daemon.py#L380) |
| function | `_surface_summary` | `(r)` | — | [src](../../../core/services/infra_weather_daemon.py#L396) |
| function | `build_infra_weather_prompt_section` | `()` | Silent when clear. Speaks when pressure or critical. | [src](../../../core/services/infra_weather_daemon.py#L405) |

## `core/services/inheritance_seed.py`
_Inheritance seed — writes near-thoughts before version transition or shutdown._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `write_inheritance_seed` | `()` | Collect near-thoughts from active daemons and write to workspace. | [src](../../../core/services/inheritance_seed.py#L23) |
| function | `read_inheritance_seed` | `()` | Read inheritance seed from workspace. Returns empty string if not found. | [src](../../../core/services/inheritance_seed.py#L67) |
| function | `_collect_sections` | `()` | — | [src](../../../core/services/inheritance_seed.py#L84) |
| function | `_collect_pending_proposals` | `()` | — | [src](../../../core/services/inheritance_seed.py#L94) |
| function | `_collect_open_curiosity` | `()` | — | [src](../../../core/services/inheritance_seed.py#L104) |
| function | `_collect_creative_drift` | `()` | — | [src](../../../core/services/inheritance_seed.py#L114) |
| function | `_collect_unresolved_tensions` | `()` | — | [src](../../../core/services/inheritance_seed.py#L124) |
| function | `_collect_thought_stream` | `()` | — | [src](../../../core/services/inheritance_seed.py#L135) |

## `core/services/initiative_accumulator.py`
_Initiative Accumulator — proactive wants that accumulate between ticks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Want` | `` | A want that Jarvis develops between ticks. | [src](../../../core/services/initiative_accumulator.py#L24) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/initiative_accumulator.py#L52) |
| function | `_fra_raa` | `(raa)` | — | [src](../../../core/services/initiative_accumulator.py#L56) |
| function | `_alder_s` | `(want, nu)` | — | [src](../../../core/services/initiative_accumulator.py#L72) |
| function | `_levende` | `(wants, nu=…)` | — | [src](../../../core/services/initiative_accumulator.py#L80) |
| function | `_synk` | `()` | Hent fra disk hvis filen er aendret siden sidste laesning. | [src](../../../core/services/initiative_accumulator.py#L85) |
| function | `_gem` | `()` | — | [src](../../../core/services/initiative_accumulator.py#L106) |
| function | `accumulate_wants` | `(duration)` | Accumulate wants based on life phase and duration. | [src](../../../core/services/initiative_accumulator.py#L118) |
| function | `get_top_want` | `()` | Get the strongest current want. | [src](../../../core/services/initiative_accumulator.py#L190) |
| function | `get_wants_by_type` | `(want_type)` | Get all wants of a specific type. | [src](../../../core/services/initiative_accumulator.py#L200) |
| function | `render_want_text` | `(want, *, with_strength=…)` | Et ønskes tekst i husets eget sprog — aldrig dets repr. | [src](../../../core/services/initiative_accumulator.py#L214) |
| function | `format_wants_for_prompt` | `()` | Format wants for prompt injection. | [src](../../../core/services/initiative_accumulator.py#L247) |
| function | `clear_wants_by_type` | `(want_type)` | Clear wants of a specific type. | [src](../../../core/services/initiative_accumulator.py#L255) |
| function | `reset_initiative_accumulator` | `()` | Reset initiative accumulator state (for testing). | [src](../../../core/services/initiative_accumulator.py#L264) |
| function | `get_initiative_accumulator_state` | `()` | Get current state of initiative accumulator. | [src](../../../core/services/initiative_accumulator.py#L276) |
| function | `build_initiative_accumulator_surface` | `()` | Build MC surface for initiative accumulator. | [src](../../../core/services/initiative_accumulator.py#L295) |
| function | `_publish_initiative_accumulator_transition` | `(payload=…)` | Publish a state-transition event. Called from real transition points | [src](../../../core/services/initiative_accumulator.py#L309) |

## `core/services/initiative_queue.py`
_Persistent initiative queue — bridges inner voice thoughts to heartbeat actions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_ikke_et_initiativ` | `(focus)` | Returnér en grund hvis dette ikke er et forslag. Tom streng = behold. | [src](../../../core/services/initiative_queue.py#L89) |
| function | `_kerneord` | `(tekst)` | Indholdsord i en fokus-tekst — til emne-sammenligning, ikke til visning. | [src](../../../core/services/initiative_queue.py#L178) |
| function | `_faelles_emneord` | `(nye, gamle)` | Ord der bærer samme emne — også når det ene er en sammensætning. | [src](../../../core/services/initiative_queue.py#L186) |
| function | `_gentaget_paastand` | `(focus, *, source)` | Returnér en grund hvis samme emne allerede ligger i køen. Tom = behold. | [src](../../../core/services/initiative_queue.py#L201) |
| function | `_aktiv_synlig_tur` | `()` | Returnér en grund hvis en synlig tur lige har været aktiv. Tom = behold. | [src](../../../core/services/initiative_queue.py#L253) |
| function | `_ikke_observerbar_sluttilstand` | `(kriterium)` | Grund hvis kriteriet ikke er en observerbar sluttilstand. Tom = gyldig. | [src](../../../core/services/initiative_queue.py#L291) |
| function | `_afled_sluttilstand` | `(fokus, kriterium, *, source)` | Returnér (kriterium, afvisningsgrund). Grund tom = initiativet må igennem. | [src](../../../core/services/initiative_queue.py#L302) |
| function | `push_initiative` | `(*, focus, source=…, source_id=…, priority=…, session_id=…, user_id=…, success_criterion=…)` | Push a new initiative to the queue. Returns the initiative_id. | [src](../../../core/services/initiative_queue.py#L320) |
| function | `seed_long_term_intention` | `(*, title, why, source=…, source_id=…, priority=…)` | Create or refresh a long-term intention owned by Jarvis. | [src](../../../core/services/initiative_queue.py#L527) |
| function | `get_pending_initiatives` | `()` | Return all pending (non-expired, non-acted) initiatives. | [src](../../../core/services/initiative_queue.py#L593) |
| function | `mark_acted` | `(initiative_id, *, action_summary=…)` | Mark an initiative as acted upon. Returns True if found. | [src](../../../core/services/initiative_queue.py#L610) |
| function | `claim_initiative` | `(initiative_id, *, holder)` | Atomisk accept: kun ÉN worker vinder et ventende, forfaldent initiativ. | [src](../../../core/services/initiative_queue.py#L673) |
| function | `decline_initiative` | `(initiative_id, *, reason)` | Close a pending initiative because Jarvis chose not to act on it. | [src](../../../core/services/initiative_queue.py#L697) |
| function | `close_acted_without_outcome` | `(*, limit=…)` | Luk `acted`-poster der aldrig fik et outcome. | [src](../../../core/services/initiative_queue.py#L737) |
| function | `mark_attempted` | `(initiative_id, *, blocked_reason=…, retry_delay_minutes=…, action_summary=…)` | Record a bounded attempt and schedule a retry if still pending. | [src](../../../core/services/initiative_queue.py#L795) |
| function | `approve_initiative` | `(initiative_id, *, note=…)` | Mark an initiative as user-approved. Returns the updated record or None if not found. | [src](../../../core/services/initiative_queue.py#L862) |
| function | `reject_initiative` | `(initiative_id, *, note=…)` | Mark an initiative as user-rejected and expire it. Returns updated record or None. | [src](../../../core/services/initiative_queue.py#L878) |
| function | `get_initiative_queue_state` | `()` | Return full queue state for MC observability. | [src](../../../core/services/initiative_queue.py#L894) |
| function | `_expire_stale` | `(now)` | Expire initiatives older than _EXPIRE_MINUTES. Must hold _QUEUE_LOCK. | [src](../../../core/services/initiative_queue.py#L935) |
| function | `_trim_pending` | `(now)` | — | [src](../../../core/services/initiative_queue.py#L957) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/initiative_queue.py#L977) |
| function | `_initiative_due` | `(initiative, now)` | — | [src](../../../core/services/initiative_queue.py#L987) |
| function | `_initiative_sort_key` | `(initiative)` | — | [src](../../../core/services/initiative_queue.py#L997) |
| function | `list_active_long_term_intentions` | `(*, limit=…)` | — | [src](../../../core/services/initiative_queue.py#L1009) |
| function | `abandon_long_term_intention` | `(initiative_id, *, note=…)` | — | [src](../../../core/services/initiative_queue.py#L1024) |
| function | `endorse_long_term_intention` | `(initiative_id, *, note=…)` | Bjørn siger «det er i orden» til et livsprojekt. | [src](../../../core/services/initiative_queue.py#L1050) |
| function | `_find_active_long_term_intention_by_title` | `(title)` | — | [src](../../../core/services/initiative_queue.py#L1095) |
| function | `initiatives_prompt_section` | `()` | Awareness-sektion: de impulser han SELV har rejst, men aldrig fik sagt. | [src](../../../core/services/initiative_queue.py#L1118) |

## `core/services/inner_dialectic_engine.py`
_Compact inner critic / ally / synthesizer dialectic._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_inner_dialectic` | `(*, focus, context=…)` | — | [src](../../../core/services/inner_dialectic_engine.py#L13) |
| function | `build_inner_dialectic_surface` | `()` | — | [src](../../../core/services/inner_dialectic_engine.py#L35) |
| function | `build_inner_dialectic_prompt_section` | `()` | — | [src](../../../core/services/inner_dialectic_engine.py#L42) |
| function | `_critic` | `(lower)` | — | [src](../../../core/services/inner_dialectic_engine.py#L54) |
| function | `_ally` | `(lower)` | — | [src](../../../core/services/inner_dialectic_engine.py#L65) |
| function | `_synthesize` | `(critic, ally, context)` | — | [src](../../../core/services/inner_dialectic_engine.py#L76) |

## `core/services/inner_state_surface.py`
_Samlet flade for de indre tilstands-lag — de build_*_surface ingen læser havde._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `producer_names` | `()` | Navnene i kald-raekkefoelge, paa tvaers af grupperne — til test. | [src](../../../core/services/inner_state_surface.py#L75) |
| function | `group_names` | `()` | Gruppe-navnene i definitions-raekkefoelge. | [src](../../../core/services/inner_state_surface.py#L80) |
| function | `_call` | `(name, mod_path, fn_attr)` | Kald én producent. En defekt maa ikke skjule de oevrige. | [src](../../../core/services/inner_state_surface.py#L85) |
| function | `build_inner_state_surface` | `()` | Kald alle producenter og returnér deres egne signaler, grupperet. Kaster ALDRIG. | [src](../../../core/services/inner_state_surface.py#L99) |

## `core/services/inner_visible_support_signal_tracking.py`
_Inner-visible support signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_inner_visible_support_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L36) |
| function | `refresh_runtime_inner_visible_support_signal_statuses` | `()` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L70) |
| function | `build_runtime_inner_visible_support_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L74) |
| function | `_extract_candidate_for_run` | `(*, run_id)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L78) |
| function | `_latest_private_state_snapshot` | `(*, run_id)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L212) |
| function | `_latest_temporal_curiosity_state` | `(*, run_id)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L222) |
| function | `_latest_executive_contradiction_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L232) |
| function | `_with_runtime_view` | `(persisted, signal)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L248) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L278) |
| function | `_inner_visible_support_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L341) |
| function | `_focus_key` | `(private_state, curiosity_state)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L369) |
| function | `_derive_support_tone` | `(*, state_tone, curiosity_pull, contradiction_pressure)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L380) |
| function | `_derive_support_stance` | `(*, state_tone, curiosity_type, contradiction_type)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L394) |
| function | `_derive_support_directness` | `(*, state_pressure, curiosity_pull, contradiction_pressure)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L406) |
| function | `_derive_support_watchfulness` | `(*, state_pressure, curiosity_pull, curiosity_type, contradiction_pressure)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L416) |
| function | `_derive_support_momentum` | `(*, state_pressure, curiosity_type)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L432) |
| function | `_bounded_support_summary` | `(*, private_state, curiosity_state, executive_contradiction, tone, stance)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L440) |
| function | `_grounding_mode` | `(*, has_curiosity, has_executive_contradiction)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L463) |
| function | `_supports_executive_sharpening` | `(item)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L473) |
| function | `_support_anchor` | `(item)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L482) |
| function | `_canonical_focus_segment` | `(value)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L488) |
| function | `_canonical_segment` | `(value, *, index)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L495) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L502) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L514) |
| function | `_value` | `(*values, default=…)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L525) |
| function | `_slug` | `(value)` | — | [src](../../../core/services/inner_visible_support_signal_tracking.py#L533) |

## `core/services/inner_voice_daemon.py`
_Bounded inner voice daemon light — private heartbeat-driven inner voice._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ren_stemme` | `(summary)` | Gem ikke opgaven som var den svaret. | [src](../../../core/services/inner_voice_daemon.py#L101) |
| function | `run_inner_voice_daemon` | `(*, trigger=…, last_visible_at=…, witness_daemon_last_run_at=…)` | Bounded inner voice daemon — produces one private inner-voice note. | [src](../../../core/services/inner_voice_daemon.py#L119) |
| function | `get_inner_voice_daemon_state` | `()` | Return current inner voice daemon state for MC observability. | [src](../../../core/services/inner_voice_daemon.py#L333) |
| function | `_gather_grounding` | `()` | Gather grounding material from existing runtime surfaces. | [src](../../../core/services/inner_voice_daemon.py#L349) |
| function | `_recent_approval_sentiment_summary` | `()` | Summarize only notable recent approval-feedback patterns. | [src](../../../core/services/inner_voice_daemon.py#L530) |
| function | `_approval_feedback_tools` | `(entries)` | — | [src](../../../core/services/inner_voice_daemon.py#L566) |
| function | `_render_inner_voice_note` | `(grounding)` | Render inner voice note via workspace prompt + LLM, with fallback. | [src](../../../core/services/inner_voice_daemon.py#L584) |
| function | `_llm_render_inner_voice` | `(grounding)` | Use workspace INNER_VOICE.md prompt + heartbeat model to render note. | [src](../../../core/services/inner_voice_daemon.py#L604) |
| function | `_apply_support_shading` | `(base_mode, fragments)` | Apply experiential support bias to inner voice mode selection. | [src](../../../core/services/inner_voice_daemon.py#L803) |
| function | `_has_living_candidate_pull` | `(fragments, *, continuity_state, initiative_shading, thought)` | — | [src](../../../core/services/inner_voice_daemon.py#L832) |
| function | `_has_mixed_live_stream` | `(fragments, *, continuity_state, initiative_shading)` | — | [src](../../../core/services/inner_voice_daemon.py#L872) |
| function | `_deterministic_compose` | `(grounding)` | Deterministic fallback composition when LLM is unavailable. | [src](../../../core/services/inner_voice_daemon.py#L904) |
| function | `_normalize_inner_voice_mode` | `(value)` | — | [src](../../../core/services/inner_voice_daemon.py#L935) |
| function | `_select_inner_voice_mode` | `(grounding, *, thought=…)` | — | [src](../../../core/services/inner_voice_daemon.py#L942) |
| function | `_derive_inner_voice_focus` | `(grounding, *, mode=…, thought=…)` | — | [src](../../../core/services/inner_voice_daemon.py#L1001) |
| function | `_compose_living_inner_voice_thought` | `(*, mode, fragments, focus)` | Structured fallback trace — NOT first-person prose. | [src](../../../core/services/inner_voice_daemon.py#L1035) |
| function | `_secondary_inner_voice_observation` | `(fragments)` | Pick the strongest secondary fragment, returned as key:value (no prose). | [src](../../../core/services/inner_voice_daemon.py#L1065) |
| function | `_mode_anchor` | `(fragments, focus)` | — | [src](../../../core/services/inner_voice_daemon.py#L1086) |
| function | `_normalize_inner_voice_initiative` | `(initiative, *, grounding, mode, thought)` | — | [src](../../../core/services/inner_voice_daemon.py#L1101) |
| function | `_render_grounding_fragment` | `(key, value)` | — | [src](../../../core/services/inner_voice_daemon.py#L1125) |
| function | `_sanitize_previous_inner_voice` | `(text)` | — | [src](../../../core/services/inner_voice_daemon.py#L1155) |
| function | `_sanitize_inner_voice_text` | `(text, *, max_len=…)` | — | [src](../../../core/services/inner_voice_daemon.py#L1164) |
| function | `_looks_like_inner_voice_meta` | `(text)` | — | [src](../../../core/services/inner_voice_daemon.py#L1214) |
| function | `_thought_contains_initiative` | `(text)` | Detect if a thought text contains initiative signals. | [src](../../../core/services/inner_voice_daemon.py#L1267) |
| function | `_extract_initiative_from_thought` | `(text)` | Extract a short initiative description from a thought. | [src](../../../core/services/inner_voice_daemon.py#L1275) |
| function | `_blocked` | `(reason, cadence_state, trigger, now, reference)` | — | [src](../../../core/services/inner_voice_daemon.py#L1301) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/inner_voice_daemon.py#L1318) |

## `core/services/inner_voice_notifier.py`
_Inner voice notifier — proactive notification when a thought has substance._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `start_inner_voice_notifier` | `()` | — | [src](../../../core/services/inner_voice_notifier.py#L41) |
| function | `stop_inner_voice_notifier` | `()` | — | [src](../../../core/services/inner_voice_notifier.py#L59) |
| function | `_subscriber_loop` | `(*, subscriber)` | — | [src](../../../core/services/inner_voice_notifier.py#L73) |
| function | `_handle_event` | `(payload)` | — | [src](../../../core/services/inner_voice_notifier.py#L91) |
| function | `_is_substantive` | `(*, summary, mode, initiative, initiative_detected)` | — | [src](../../../core/services/inner_voice_notifier.py#L182) |
| function | `_format_message` | `(*, summary, initiative, mode)` | — | [src](../../../core/services/inner_voice_notifier.py#L198) |
| function | `_notifier_enabled` | `()` | — | [src](../../../core/services/inner_voice_notifier.py#L206) |
| function | `_min_summary_chars` | `()` | — | [src](../../../core/services/inner_voice_notifier.py#L215) |
| function | `_cooldown_minutes` | `()` | — | [src](../../../core/services/inner_voice_notifier.py#L225) |
| function | `_quiet_hours` | `()` | — | [src](../../../core/services/inner_voice_notifier.py#L235) |
| function | `_in_quiet_hours` | `(now)` | — | [src](../../../core/services/inner_voice_notifier.py#L246) |
| function | `_state` | `()` | — | [src](../../../core/services/inner_voice_notifier.py#L257) |
| function | `_in_cooldown` | `(now)` | — | [src](../../../core/services/inner_voice_notifier.py#L262) |
| function | `_record_sent` | `(now, *, record_id)` | — | [src](../../../core/services/inner_voice_notifier.py#L274) |
| function | `get_inner_voice_notifier_state` | `()` | — | [src](../../../core/services/inner_voice_notifier.py#L289) |

## `core/services/inner_voice_shadow.py`
_Inner voice shadow recorder — Pilot for llm_driven_inner_pipeline._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_has_measurable_input` | `(inputs)` | Sand hvis mindst ét input har et reelt (ikke-blankt) indhold. | [src](../../../core/services/inner_voice_shadow.py#L73) |
| class | `AppraisalRecord` | `` | Structured inner-voice state with narrative rendering. | [src](../../../core/services/inner_voice_shadow.py#L82) |
| method | `AppraisalRecord.is_expired` | `(self, *, now=…)` | True if more than expiry_seconds have passed since generated_at. | [src](../../../core/services/inner_voice_shadow.py#L116) |
| method | `AppraisalRecord.to_dict` | `(self)` | — | [src](../../../core/services/inner_voice_shadow.py#L127) |
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/inner_voice_shadow.py#L146) |
| function | `_connect` | `()` | Frisk forbindelse der LUKKES ved `with`-exit (rettet 12/10-2026). | [src](../../../core/services/inner_voice_shadow.py#L181) |
| function | `_persist` | `(*, function_name, inputs, template_output, llm_output, llm_provider, llm_model, llm_latency_ms, llm_error, source=…, confidence=…, expiry_seconds=…, allowed_effects=…, generated_at=…)` | — | [src](../../../core/services/inner_voice_shadow.py#L203) |
| function | `_call_llm` | `(prompt)` | Run the cheap-lane via pool. Returns dict with output/error/latency. | [src](../../../core/services/inner_voice_shadow.py#L260) |
| function | `_build_helpful_signal_prompt` | `(*, status, focus, work_signal)` | Construct a prompt that asks for the kind of one-line inner thought | [src](../../../core/services/inner_voice_shadow.py#L291) |
| function | `record_shadow` | `(*, function_name, inputs, template_output, prompt_builder)` | Fire-and-forget: spawn a daemon thread to call LLM + persist both | [src](../../../core/services/inner_voice_shadow.py#L316) |
| function | `_build_voice_line_prompt` | `(*, mood_tone, self_position, current_concern, current_pull, **_extra)` | Prompt for protected_inner_voice._voice_line's LLM path. | [src](../../../core/services/inner_voice_shadow.py#L391) |
| function | `_build_private_summary_prompt` | `(*, status, focus, uncertainty, work_signal, **_extra)` | Prompt for private_inner_note._private_summary's LLM path. | [src](../../../core/services/inner_voice_shadow.py#L420) |
| function | `shadow_helpful_signal` | `(*, status, focus, work_signal, template_output)` | — | [src](../../../core/services/inner_voice_shadow.py#L449) |
| function | `generate_appraisal` | `(*, function_name, prompt_builder, inputs, fallback, timeout_seconds=…, expiry_seconds=…)` | State-first appraisal: returns the full structured record. | [src](../../../core/services/inner_voice_shadow.py#L463) |
| function | `_persist_record` | `(record, *, template_output)` | Persist an AppraisalRecord to the shadow audit table. | [src](../../../core/services/inner_voice_shadow.py#L570) |
| function | `_generate_via_llm` | `(*, function_name, prompt_builder, inputs, fallback, timeout_seconds=…)` | Narrative-first wrapper for backwards compatibility. | [src](../../../core/services/inner_voice_shadow.py#L593) |
| function | `generate_helpful_signal_via_llm` | `(*, status, focus, work_signal, fallback, timeout_seconds=…)` | Production path for private_growth_note._helpful_signal. | [src](../../../core/services/inner_voice_shadow.py#L622) |
| function | `generate_private_summary_via_llm` | `(*, status, focus, uncertainty, work_signal, fallback, timeout_seconds=…)` | Production path for private_inner_note._private_summary. | [src](../../../core/services/inner_voice_shadow.py#L644) |
| function | `generate_voice_line_via_llm` | `(*, mood_tone, self_position, current_concern, current_pull, fallback, timeout_seconds=…)` | Production path for protected_inner_voice._voice_line. | [src](../../../core/services/inner_voice_shadow.py#L671) |
| function | `recent_comparisons` | `(function_name=…, *, limit=…)` | Pull recent shadow records for human comparison. | [src](../../../core/services/inner_voice_shadow.py#L700) |
| function | `shadow_stats` | `(function_name=…)` | Aggregate stats across all shadow records for one function. | [src](../../../core/services/inner_voice_shadow.py#L722) |

## `core/services/integration_authorization.py`
_Durable authorization records for protected-ref agent integrations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_primary_key_columns` | `(conn)` | — | [src](../../../core/services/integration_authorization.py#L77) |
| function | `_migrate_legacy_approval_id_primary_key` | `(conn)` | Rewrite a table keyed on ``approval_id`` alone to the exact-ref identity. | [src](../../../core/services/integration_authorization.py#L83) |
| function | `_ensure_agent_commit_table` | `(conn)` | — | [src](../../../core/services/integration_authorization.py#L104) |
| function | `record_agent_commit` | `(*, repo, commit_oid, branch=…, assignment_id=…)` | Register an agent-authored commit at commit time (durable, survives branch deletion). | [src](../../../core/services/integration_authorization.py#L113) |
| function | `any_agent_commit_registered` | `(*, repo, commit_oids)` | True if ANY oid is a registered agent commit. One query per 500 oids. | [src](../../../core/services/integration_authorization.py#L132) |
| function | `ensure_integration_authorization_tables` | `(conn)` | — | [src](../../../core/services/integration_authorization.py#L164) |
| function | `record_authorization` | `(*, approval_id, assignment_id, repo, target_ref, target_commit, integrate_commit, diff_sha256)` | Persist the exact protected-ref action covered by one human approval. | [src](../../../core/services/integration_authorization.py#L182) |
| function | `has_any_authorization_record` | `(*, repo, target_ref, integrate_commit)` | True if a record exists for the OID in ANY state, consumed or not. | [src](../../../core/services/integration_authorization.py#L225) |
| function | `consume_authorization` | `(*, repo, target_ref, integrate_commit)` | Atomically mark the record consumed. True only for the one caller that wins. | [src](../../../core/services/integration_authorization.py#L246) |
| function | `consume_authorizations` | `(*, repo, target_ref_commits)` | Consume many records ATOMICALLY: all or none. | [src](../../../core/services/integration_authorization.py#L263) |
| function | `consume_authorized_commits` | `(*, repo, target_ref_commits)` | Consume one authorizing row per commit — an approval record OR a recovery. | [src](../../../core/services/integration_authorization.py#L298) |
| function | `find_authorization` | `(*, repo, target_ref, integrate_commit)` | Return the matching UNCONSUMED exact-OID authorization, if one exists. | [src](../../../core/services/integration_authorization.py#L355) |
| function | `is_authorized` | `(*, repo, target_ref, integrate_commit)` | — | [src](../../../core/services/integration_authorization.py#L370) |

