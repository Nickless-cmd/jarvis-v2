# `core.services.27` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/projection_chat_messages.py`
_Kompatibilitets-projektoren — ledger-hændelser → `chat_messages`-rækker._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `message_id_for` | `(session_id, event_id)` | Udled et stabilt `message_id`. Samme hændelse → altid samme id. | [src](../../../core/services/projection_chat_messages.py#L69) |
| function | `_message_id` | `(session_id, e, payload)` | Et id sessionen allerede har, VINDER over et udledt. | [src](../../../core/services/projection_chat_messages.py#L81) |
| function | `valider` | `(payload)` | Returnér en grund hvis hændelsen ikke kan blive en række, ellers None. | [src](../../../core/services/projection_chat_messages.py#L95) |
| function | `_raekke` | `(session_id, e)` | — | [src](../../../core/services/projection_chat_messages.py#L108) |
| function | `_skriv` | `(raekke, *, event=…)` | — | [src](../../../core/services/projection_chat_messages.py#L130) |
| function | `start` | `()` | Formen ligger i STARTEN, ikke i den første fold. | [src](../../../core/services/projection_chat_messages.py#L240) |
| function | `fold` | `(state, e)` | Ren pr. hændelse og idempotent: samme hændelse igen ændrer ingenting. | [src](../../../core/services/projection_chat_messages.py#L249) |
| function | `register` | `()` | — | [src](../../../core/services/projection_chat_messages.py#L276) |
| function | `rebuild` | `(session_id)` | Genskab sessionens `chat_messages`-rækker fra ledgeren. | [src](../../../core/services/projection_chat_messages.py#L281) |
| function | `guard_direct_write` | `(session_id, *, conn=…)` | Afvis direkte `chat_messages`-skrivninger for en ledger-session. | [src](../../../core/services/projection_chat_messages.py#L310) |

## `core/services/projection_drift.py`
_Drift-detektion — er ledgeren og `chat_messages` enige?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_normaliser_json` | `(v)` | `content_json` kan være tekst ét sted og et objekt et andet. Det er | [src](../../../core/services/projection_drift.py#L46) |
| function | `_felt` | `(raekke, navn)` | — | [src](../../../core/services/projection_drift.py#L63) |
| function | `_modul` | `(projektion)` | Slå projektionen op. Et ukendt navn er en fejl, ikke et tomt svar — | [src](../../../core/services/projection_drift.py#L77) |
| function | `_samme_tid` | `(a, b)` | Samme øjeblik skrevet på to måder er ikke uenighed. | [src](../../../core/services/projection_drift.py#L88) |
| function | `_fra_ledger` | `(session_id, m)` | Fold i HUKOMMELSEN. At kalde projektoren ville skrive de rækker vi | [src](../../../core/services/projection_drift.py#L117) |
| function | `_fra_tabellen` | `(session_id, m)` | — | [src](../../../core/services/projection_drift.py#L132) |
| function | `compare` | `(session_id, projektion=…)` | Sammenlign de to sider. `enige` er svaret på om sessionen må skifte. | [src](../../../core/services/projection_drift.py#L144) |
| function | `_nyeste` | `(raekker)` | Tidsstemplet paa den nyeste raekke — saa en laeser kan se om «enige» | [src](../../../core/services/projection_drift.py#L199) |
| function | `may_cut_over` | `(session_id, projektion=…)` | Må denne session skifte til `ledger`? | [src](../../../core/services/projection_drift.py#L210) |

## `core/services/projection_guard.py`
_Vagten der gør et skifte til hovedbogen fortrydeligt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DirekteSkrivningAfvist` | `` | En ledger-session fik et direkte skrive-forsøg uden om projektoren. | [src](../../../core/services/projection_guard.py#L28) |
| function | `guard_direct_write` | `(session_id, *, projektion, tabel, conn=…)` | Afvis direkte skrivninger til `tabel` for en ledger-session. | [src](../../../core/services/projection_guard.py#L32) |

## `core/services/projection_runtime.py`
_Projektions-runtime — rene, versionerede folder over session-ledgeren._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Projection` | `` | — | [src](../../../core/services/projection_runtime.py#L53) |
| function | `register` | `(navn, *, version, fold, start=…)` | Registrér en projektion. Samme navn to gange er en fejl, ikke en erstatning. | [src](../../../core/services/projection_runtime.py#L66) |
| function | `registered` | `()` | — | [src](../../../core/services/projection_runtime.py#L82) |
| function | `_unregister_all_for_tests` | `()` | — | [src](../../../core/services/projection_runtime.py#L86) |
| function | `_ensure_checkpoint_table` | `(conn)` | — | [src](../../../core/services/projection_runtime.py#L92) |
| function | `checkpoint` | `(session_id, navn)` | Hvor langt er denne projektion foldet for denne session? | [src](../../../core/services/projection_runtime.py#L118) |
| function | `_gem_checkpoint` | `(session_id, navn, version, as_of_seq, *, expected_event=…, expected_scope=…, expected_checkpoint=…)` | — | [src](../../../core/services/projection_runtime.py#L142) |
| function | `project` | `(session_id, navn, *, force_refold=…, require_known_scope=…)` | Fold sessionens hændelser gennem projektionen og ryk markøren frem. | [src](../../../core/services/projection_runtime.py#L192) |
| function | `snapshot` | `(session_id, navne=…)` | Fold FLERE projektioner og giv dem ÉT fælles `as_of_seq`. | [src](../../../core/services/projection_runtime.py#L242) |
| function | `run_for_session` | `(session_id, navne=…)` | Kør alle registrerede projektioner for én session. | [src](../../../core/services/projection_runtime.py#L262) |

## `core/services/projection_tool_router.py`
_Projektion: `tool_router_decisions` foldet fra sessionens hændelser._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `decision_id_for` | `(session_id, event_id)` | Stabilt id: samme hændelse giver altid samme id. | [src](../../../core/services/projection_tool_router.py#L65) |
| function | `_decision_id` | `(session_id, e, payload)` | Et id hændelsen allerede bærer VINDER over et udledt. | [src](../../../core/services/projection_tool_router.py#L75) |
| function | `_json_tekst` | `(v)` | Lister og objekter gemmes som tekst; tekst gemmes uændret. | [src](../../../core/services/projection_tool_router.py#L86) |
| function | `valider` | `(payload)` | Returnér en grund hvis hændelsen ikke kan blive en række, ellers None. | [src](../../../core/services/projection_tool_router.py#L99) |
| function | `_raekke` | `(session_id, e)` | — | [src](../../../core/services/projection_tool_router.py#L115) |
| function | `_migrer` | `(conn)` | Doven migration: `decision_id` og dens unikke indeks. | [src](../../../core/services/projection_tool_router.py#L141) |
| function | `_skriv` | `(raekke, *, event=…)` | — | [src](../../../core/services/projection_tool_router.py#L167) |
| function | `start` | `()` | Formen ligger i STARTEN, ikke i den første fold — som `chat_messages`. | [src](../../../core/services/projection_tool_router.py#L214) |
| function | `fold` | `(state, e)` | Ren pr. hændelse og idempotent: samme hændelse igen ændrer ingenting. | [src](../../../core/services/projection_tool_router.py#L219) |
| function | `register` | `()` | — | [src](../../../core/services/projection_tool_router.py#L236) |
| function | `rebuild` | `(session_id)` | Genskab sessionens router-beslutninger fra hovedbogen. | [src](../../../core/services/projection_tool_router.py#L241) |
| function | `guard_direct_write` | `(session_id, *, conn=…)` | Afvis direkte `tool_router_decisions`-skrivninger for en ledger-session. | [src](../../../core/services/projection_tool_router.py#L261) |

## `core/services/promise_ledger.py`
_Promise-ledger (Bjørn-gate) — 16. jun 2026._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_promise` | `(session_id, text, *, now=…)` | Notér at Jarvis lovede en handling i `session_id`. Capper til de seneste N. | [src](../../../core/services/promise_ledger.py#L22) |
| function | `pending_promises` | `(session_id, *, within_s=…, now=…)` | Ikke-forældede løfter for `session_id` (nyeste sidst). [] ved fejl/tomt. | [src](../../../core/services/promise_ledger.py#L41) |
| function | `clear_promises` | `(session_id)` | Ryd løfterne for en session (fx når Bjørn bekræfter de er indfriet). | [src](../../../core/services/promise_ledger.py#L62) |

## `core/services/prompt_assembly_runtime.py`
_Turn-cache orchestration for visible prompt assembly._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `visible_prompt_assembly_active` | `()` | Whether this context is building a visible prompt, including workers. | [src](../../../core/services/prompt_assembly_runtime.py#L24) |
| function | `invalidate_owner_prompt_caches` | `(user_id)` | Make one owner's turn, attention, conductor and cognitive caches miss. | [src](../../../core/services/prompt_assembly_runtime.py#L29) |
| function | `_query_latest_user_msg_id` | `(session_id)` | — | [src](../../../core/services/prompt_assembly_runtime.py#L34) |
| function | `latest_user_msg_id` | `(session_id)` | — | [src](../../../core/services/prompt_assembly_runtime.py#L45) |
| function | `build_with_turn_cache` | `(*, builder, latest_message_id, provider, model, user_message, session_id, name, runtime_self_report_context, caller_phase)` | — | [src](../../../core/services/prompt_assembly_runtime.py#L55) |

## `core/services/prompt_assembly_telemetri.py`
_Telemetri for den synlige prompts assembly: hvad fylder, og hvad koster cache._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_opaque_key_hash` | `(key)` | — | [src](../../../core/services/prompt_assembly_telemetri.py#L36) |
| function | `rapporter_cache_lookup` | `(*, key, outcome, cache_age_ms, lookup_ms, build_ms, caller_phase)` | Publish one privacy-safe cache decision for every wrapper call. | [src](../../../core/services/prompt_assembly_telemetri.py#L42) |
| function | `_rapporter_cache_lookup` | `(*, key, outcome, cache_age_ms, lookup_ms, build_ms, caller_phase)` | — | [src](../../../core/services/prompt_assembly_telemetri.py#L65) |
| function | `label_of` | `(text)` | Stykkets navn, udledt af dets FOERSTE LINJE — som ikke kan komme ud af | [src](../../../core/services/prompt_assembly_telemetri.py#L97) |
| function | `hale_tegn` | `(assembled_text)` | Tegn i den DO-NOT-CACHE-hale som forbrugeren flytter ud af praefikset. | [src](../../../core/services/prompt_assembly_telemetri.py#L105) |
| function | `rangordn` | `(parts)` | (navn, tegn) pr. ikke-tomt stykke, stoerste foerst. Navnet er stykkets eget. | [src](../../../core/services/prompt_assembly_telemetri.py#L125) |
| function | `rapporter_assembly` | `(parts, *, assembled_text, compact, session_id, assembly_ms)` | Udsend event + journal-linjer + aflevér sektionerne til impact-telemetrien. | [src](../../../core/services/prompt_assembly_telemetri.py#L133) |

## `core/services/prompt_assembly_turn_cache.py`
_Small process-local cache for reusing one prompt assembly within a turn._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `CacheLookup` | `` | — | [src](../../../core/services/prompt_assembly_turn_cache.py#L20) |
| function | `lookup` | `(key, *, now=…)` | — | [src](../../../core/services/prompt_assembly_turn_cache.py#L26) |
| function | `store` | `(key, value, *, now=…)` | — | [src](../../../core/services/prompt_assembly_turn_cache.py#L39) |
| function | `clear` | `()` | — | [src](../../../core/services/prompt_assembly_turn_cache.py#L46) |

## `core/services/prompt_cache_probe.py`
_Prompt-cache-sonde — find hvad der bryder prefix-cachen MELLEM to rigtige ture._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ProbeVerdict` | `` | Resultatet af at sammenligne to beskeds-arrays. | [src](../../../core/services/prompt_cache_probe.py#L47) |
| method | `ProbeVerdict.as_line` | `(self)` | — | [src](../../../core/services/prompt_cache_probe.py#L61) |
| function | `flatten` | `(items)` | Fold provider-item-formen ud til (rolle, tekst). | [src](../../../core/services/prompt_cache_probe.py#L73) |
| function | `compare` | `(prev, cur)` | Find hvor langt det byte-identiske prefix rækker. Ren funktion. | [src](../../../core/services/prompt_cache_probe.py#L97) |
| function | `_nearby_sections` | `(text, offset)` | De sidste sektions-overskrifter før bruddet — peger på synderen. | [src](../../../core/services/prompt_cache_probe.py#L130) |
| function | `enabled` | `()` | Sonden er slukket med mindre gate-filen findes. | [src](../../../core/services/prompt_cache_probe.py#L147) |
| function | `probe` | `(items, *, session_id=…, source=…)` | Skriv turens beskeds-array og sammenlign med forrige tur. | [src](../../../core/services/prompt_cache_probe.py#L155) |

## `core/services/prompt_capture_guard.py`
_Serialize prompt capture with the classified-source pilot switch._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `allowed` | `()` | Hold the database writer lock through a capture; unknown means denied. | [src](../../../core/services/prompt_capture_guard.py#L10) |

## `core/services/prompt_capture_store.py`
_Private, bounded, run-allowlisted storage for prompt_dump audit captures._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_paths` | `()` | — | [src](../../../core/services/prompt_capture_store.py#L17) |
| function | `digest` | `(value)` | — | [src](../../../core/services/prompt_capture_store.py#L22) |
| function | `encoded` | `(value)` | — | [src](../../../core/services/prompt_capture_store.py#L26) |
| function | `redact_review` | `(value)` | Use the shared redactor plus explicit credential-key masking. | [src](../../../core/services/prompt_capture_store.py#L30) |
| function | `grant` | `(run_id)` | Exact IDs only; no fallback to another session or global sentinel. | [src](../../../core/services/prompt_capture_store.py#L43) |
| function | `_private_dir` | `(path)` | — | [src](../../../core/services/prompt_capture_store.py#L69) |
| function | `_write` | `(directory, name, data)` | — | [src](../../../core/services/prompt_capture_store.py#L79) |
| function | `write_record` | `(run_id, kind, record)` | — | [src](../../../core/services/prompt_capture_store.py#L85) |
| function | `_write_record_allowed` | `(run_id, kind, record)` | Append raw+redacted records under one quota lock; never logs raw data. | [src](../../../core/services/prompt_capture_store.py#L96) |

## `core/services/prompt_chat_slim.py`
_Live chat-only prompt policy; block ON restores its legacy representation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `current_mode` | `()` | — | [src](../../../core/services/prompt_chat_slim.py#L16) |
| function | `use_slim_block` | `(name, *, mode)` | True only for Chat with master ON and this legacy block OFF. | [src](../../../core/services/prompt_chat_slim.py#L26) |
| function | `section_visible` | `(label, *, mode)` | Leave unrelated sections and all non-chat callers unchanged. | [src](../../../core/services/prompt_chat_slim.py#L50) |

## `core/services/prompt_contract.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_track_relevance_decision` | `(decision)` | — | [src](../../../core/services/prompt_contract.py#L67) |
| function | `_track_memory_selection` | `(selection, mode, candidate_count)` | — | [src](../../../core/services/prompt_contract.py#L99) |
| function | `build_runtime_memory_selection_surface` | `(*, limit=…)` | — | [src](../../../core/services/prompt_contract.py#L122) |
| function | `build_runtime_relevance_decision_surface` | `(*, limit=…)` | — | [src](../../../core/services/prompt_contract.py#L149) |
| function | `build_runtime_inner_visible_prompt_bridge_surface` | `(*, limit=…)` | — | [src](../../../core/services/prompt_contract.py#L174) |
| class | `PromptAssembly` | `` | — | [src](../../../core/services/prompt_contract.py#L245) |
| class | `PromptRelevanceDecision` | `` | — | [src](../../../core/services/prompt_contract.py#L261) |
| function | `_phase_timeout` | `(elapsed, *, max_s=…)` | Deadline for én phase-future: cappet mod resten af det globale assembly-budget, | [src](../../../core/services/prompt_contract.py#L307) |
| function | `_permissive_relevance` | `(mode=…)` | All-on relevance-default når relevance-futuren timer ud — inkludér ALT (berigelse | [src](../../../core/services/prompt_contract.py#L315) |
| class | `InnerVisiblePromptBridgeDecision` | `` | — | [src](../../../core/services/prompt_contract.py#L333) |
| function | `_safe_build_cognitive_state_for_prompt` | `(*, compact, session_id=…)` | — | [src](../../../core/services/prompt_contract.py#L350) |
| function | `_safe_build_self_state_block` | `()` | — | [src](../../../core/services/prompt_contract.py#L369) |
| function | `_honesty_rules_section` | `(*, compact)` | Consolidated into VISIBLE_CHAT_RULES.md (2026-07-22, prompt audit #1). | [src](../../../core/services/prompt_contract.py#L378) |
| function | `_budgetter_index` | `(idx)` | Klip indekset til budgettet paa en LINJEGRAENSE og sig hvor meget der gik. | [src](../../../core/services/prompt_contract.py#L405) |
| function | `_curated_memory_index_section` | `(name=…)` | Kurateret memory-INDEX (spec 2026-07-10 Spec B): altid-loadet én-linjers for | [src](../../../core/services/prompt_contract.py#L426) |
| function | `build_visible_stable_prefix` | `(*, provider=…, model=…, name=…, compact=…)` | Build ONLY the stable cacheable prefix of a visible chat prompt. | [src](../../../core/services/prompt_contract.py#L479) |
| function | `_device_awareness_on` | `()` | — | [src](../../../core/services/prompt_contract.py#L670) |
| function | `_device_presence_line` | `(user_id)` | Hvilken enhed Bjørn er ved (routing-awareness). Killswitch-gatet, best-effort. | [src](../../../core/services/prompt_contract.py#L678) |
| function | `build_visible_chat_prompt_assembly` | `(*, provider, model, user_message, session_id=…, name=…, runtime_self_report_context=…, caller_phase=…)` | Turn-scoped cached wrapper — see _ASSEMBLY_TURN_CACHE. Reuses round 0's assembly for | [src](../../../core/services/prompt_contract.py#L737) |
| function | `_build_visible_chat_prompt_assembly_impl` | `(*, provider, model, user_message, session_id=…, name=…, runtime_self_report_context=…)` | — | [src](../../../core/services/prompt_contract.py#L760) |
| function | `build_heartbeat_prompt_assembly` | `(*, heartbeat_context=…, name=…)` | — | [src](../../../core/services/prompt_contract.py#L3689) |
| function | `build_future_agent_task_prompt_assembly` | `(*, task_brief, agent_context=…, name=…)` | — | [src](../../../core/services/prompt_contract.py#L3818) |
| function | `_relevance_cache_key` | `(text, mode, compact, name)` | Build a string cache key for shared_cache (cross-worker visibility). | [src](../../../core/services/prompt_contract.py#L3948) |
| function | `build_prompt_relevance_decision` | `(text, *, mode, compact, name=…)` | — | [src](../../../core/services/prompt_contract.py#L3955) |
| function | `_bounded_nl_relevance_backend` | `(*, text, mode, compact, name)` | — | [src](../../../core/services/prompt_contract.py#L4075) |
| function | `_track_inner_visible_prompt_bridge` | `(decision)` | — | [src](../../../core/services/prompt_contract.py#L4090) |
| function | `_build_inner_visible_prompt_bridge_decision` | `(*, user_message, mode, compact, relevance)` | — | [src](../../../core/services/prompt_contract.py#L4120) |
| function | `_latest_active_inner_visible_support_signal` | `()` | — | [src](../../../core/services/prompt_contract.py#L4199) |
| function | `_inner_visible_support_bridge_is_redundant` | `(signal)` | — | [src](../../../core/services/prompt_contract.py#L4207) |
| function | `_inner_visible_support_prompt_line` | `(signal)` | — | [src](../../../core/services/prompt_contract.py#L4217) |
| function | `_self_mutation_lineage_section` | `()` | Returns a compact section about recent self-changes, or None if none. | [src](../../../core/services/prompt_contract.py#L4278) |
| function | `_channel_workspace_path` | `()` | — | [src](../../../core/services/prompt_contract.py#L4310) |
| function | `_channel_context_section` | `(session_id)` | Returns current channel context for the prompt, or None. | [src](../../../core/services/prompt_contract.py#L4314) |
| function | `_visible_chat_rules_instruction` | `(*, workspace_dir)` | — | [src](../../../core/services/prompt_contract.py#L4396) |
| function | `_self_correction_nudges_section` | `(*, compact)` | Consolidated into VISIBLE_CHAT_RULES.md (2026-07-22, prompt audit #1). | [src](../../../core/services/prompt_contract.py#L4404) |
| function | `_flade_paamindelse_section` | `()` | Én linje når forrige svar bar en sammenligningstabel uden flade. | [src](../../../core/services/prompt_contract.py#L4415) |
| function | `_report_quick_facts_pressure` | `(msg, severity)` | — | [src](../../../core/services/prompt_contract.py#L4463) |
| function | `_quick_facts_capacity_notice` | `(text, *, max_chars, cut_at)` | — | [src](../../../core/services/prompt_contract.py#L4466) |
| function | `_quick_facts_section` | `(*, workspace_dir, max_chars=…, mode=…)` | — | [src](../../../core/services/prompt_contract.py#L4474) |
| function | `_local_model_behavior_instruction` | `(*, workspace_dir)` | — | [src](../../../core/services/prompt_contract.py#L4496) |
| function | `_visible_finitude_context_section` | `()` | — | [src](../../../core/services/prompt_contract.py#L4548) |
| function | `_visible_support_signal_sections` | `(*, compact, include, user_message=…, session_id=…, acc=…)` | Byg de 17 support-sektioner. | [src](../../../core/services/prompt_contract.py#L4558) |
| function | `_proactive_outbound_section` | `()` | Recent proactive messages Jarvis sent (substrate for user-reply context). | [src](../../../core/services/prompt_contract.py#L4617) |
| function | `_agreement_streak_section` | `()` | Surface last 3+ agreement-opener assistant replies as substrate. | [src](../../../core/services/prompt_contract.py#L4633) |
| function | `_experience_substrate_section` | `(*, user_message=…, session_id=…)` | Nylige lignende situationer (embedding-retrieval substrat). | [src](../../../core/services/prompt_contract.py#L4656) |
| function | `_delegated_continuity_summary` | `(context)` | — | [src](../../../core/services/prompt_contract.py#L4767) |
| function | `_should_include_memory` | `(text, *, mode)` | — | [src](../../../core/services/prompt_contract.py#L4795) |
| function | `_should_include_guidance` | `(text)` | — | [src](../../../core/services/prompt_contract.py#L4829) |
| function | `_should_include_transcript` | `(text)` | — | [src](../../../core/services/prompt_contract.py#L4847) |
| function | `_should_include_continuity` | `(text)` | — | [src](../../../core/services/prompt_contract.py#L4866) |
| function | `prompt_mode_loader_summary` | `()` | — | [src](../../../core/services/prompt_contract.py#L4879) |
| function | `_gem_kontekst_resume` | `(*, session_id, included_files, derived_inputs, excluded_files, chars, parts)` | Kompakt resumé af sidste turs prompt. Self-safe: fejl → ingenting. | [src](../../../core/services/prompt_contract.py#L4890) |
| function | `kontekst_resume` | `(session_id)` | Sidste turs prompt-sammensætning. Tom dict hvis der ingen tur var. | [src](../../../core/services/prompt_contract.py#L4915) |

## `core/services/prompt_curated_index.py`
_Curated-index rendering, separated from prompt assembly._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_archive_entry` | `(line)` | — | [src](../../../core/services/prompt_curated_index.py#L20) |
| function | `fold_archive_series` | `(index)` | Fold only exact dated archive titles, retaining unique/annotated topics. | [src](../../../core/services/prompt_curated_index.py#L44) |
| function | `_compact_curated_index` | `(raw)` | Render the stored curated INDEX.md compactly for the prompt (audit #2, | [src](../../../core/services/prompt_curated_index.py#L73) |

## `core/services/prompt_dump.py`
_core/services/prompt_dump.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_armed` | `()` | Er dumpet arméret? (sentinel-filen findes) | [src](../../../core/services/prompt_dump.py#L33) |
| function | `dump_payload` | `(*, provider, model, messages, tools=…, params=…, lane=…, round_index=…)` | Skriv HELE requesten til latest.json; forrige dump → prev.json. | [src](../../../core/services/prompt_dump.py#L41) |
| function | `_dump_payload_allowed` | `(*, provider, model, messages, tools, params, lane, round_index)` | — | [src](../../../core/services/prompt_dump.py#L67) |

## `core/services/prompt_dynamic_tail_layout.py`
_Cache-aware ordering for the visible prompt's dynamic tail._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `move_stable_blocks_first` | `(blocks)` | Flyt de byte-stabile hale-blokke foran de volatile — samme bytes, ny rækkefølge. | [src](../../../core/services/prompt_dynamic_tail_layout.py#L44) |
| function | `move_query_memory_to_tail_end` | `(tail)` | Move the contiguous query-selected memory group to the absolute end. | [src](../../../core/services/prompt_dynamic_tail_layout.py#L62) |

## `core/services/prompt_evolution.py`
_Prompt evolution — versioning + rollback safety net for workspace prompts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/prompt_evolution.py#L41) |
| function | `_ensure_table` | `()` | Create workspace_prompt_versions table if missing. Idempotent. | [src](../../../core/services/prompt_evolution.py#L45) |
| function | `snapshot_workspace_file` | `(*, filename, content, reason=…, workspace_id=…, created_by=…)` | Persist a snapshot of a workspace file. | [src](../../../core/services/prompt_evolution.py#L70) |
| function | `list_prompt_history` | `(*, filename, limit=…)` | Return recent versions of a file, newest first. Excludes content | [src](../../../core/services/prompt_evolution.py#L145) |
| function | `get_version` | `(*, version_id)` | Fetch a specific version including full content. | [src](../../../core/services/prompt_evolution.py#L171) |
| function | `rollback_to_version` | `(*, workspace_dir, filename, version_id, snapshot_current_first=…)` | Restore a workspace file to a specific historical version. | [src](../../../core/services/prompt_evolution.py#L190) |
| function | `recommend_rollback_after_change` | `(*, filename, hours=…)` | Score recent telemetry to assess whether the most recent change to | [src](../../../core/services/prompt_evolution.py#L248) |

## `core/services/prompt_evolution_runtime.py`
_Bounded runtime prompt evolution / self-authored prompt proposals light._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_prompt_evolution_runtime` | `(*, trigger=…, last_visible_at=…)` | Run one bounded prompt-evolution proposal pass. | [src](../../../core/services/prompt_evolution_runtime.py#L33) |
| function | `build_prompt_evolution_from_inputs` | `(*, dream_articulation, dream_influence, self_model_surface, inner_voice_state, emergent_surface, embodied_state, loop_runtime, adaptive_learning, guided_learning, adaptive_reasoning, now=…)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L229) |
| function | `build_prompt_evolution_runtime_surface` | `()` | — | [src](../../../core/services/prompt_evolution_runtime.py#L473) |
| function | `_load_runtime_inputs` | `()` | — | [src](../../../core/services/prompt_evolution_runtime.py#L535) |
| function | `_adjacent_producer_block` | `(*, now, trigger)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L573) |
| function | `_latest_prompt_evolution_proposal` | `()` | — | [src](../../../core/services/prompt_evolution_runtime.py#L597) |
| function | `_choose_proposal_type` | `(*, dream_articulation, dream_influence, self_model_surface, embodied_state, loop_runtime, adaptive_learning)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L604) |
| function | `_target_asset_from_proposal_type` | `(proposal_type)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L650) |
| function | `_prompt_target_from_proposal_type` | `(proposal_type)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L660) |
| function | `_build_semantic_key` | `(*, proposal_type, prompt_target, candidate_fragment)` | Stable dedup key: proposal_type + prompt_target + hash(normalized fragment). | [src](../../../core/services/prompt_evolution_runtime.py#L670) |
| function | `_build_anchor` | `(*, dream_articulation, self_model_surface, loop_runtime)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L688) |
| function | `_build_rationale` | `(*, proposal_type, target_asset, learning_influence, dream_influence, candidate_fragment, fragment_co_influence)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L718) |
| function | `_proposal_state_from_type` | `(proposal_type)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L772) |
| function | `_confidence_from_inputs` | `(*, proposal_type, source_input_count, self_model_surface)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L780) |
| function | `_build_learning_influence` | `(adaptive_learning)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L795) |
| function | `_build_dream_influence_summary` | `(dream_influence)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L805) |
| function | `_build_fragment_co_influence` | `(*, adaptive_learning, dream_influence)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L815) |
| function | `_build_candidate_fragment` | `(*, proposal_type, target_asset, prompt_target, adaptive_learning, dream_influence, guided_learning, adaptive_reasoning, embodied_state)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L839) |
| function | `_build_fragment_grounding` | `(*, adaptive_learning, dream_influence, guided_learning, adaptive_reasoning, fragment_co_influence)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L910) |
| function | `_build_review_light` | `(*, proposal_type, prompt_target, adaptive_learning, dream_influence, guided_learning, adaptive_reasoning, embodied_state, fragment_co_influence)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L941) |
| function | `_sanitize_fragment` | `(text)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L1048) |
| function | `_support_fields_from_latest` | `(latest)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L1052) |
| function | `_learning_influence_from_latest` | `(latest)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L1065) |
| function | `_fragment_grounding_from_latest` | `(latest)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L1078) |
| function | `_dream_influence_from_latest` | `(latest)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L1091) |
| function | `_review_light_from_latest` | `(latest)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L1103) |
| function | `_blocked` | `(*, reason, cadence_state, trigger, now, reference)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L1115) |
| function | `_parse_dt` | `(raw)` | — | [src](../../../core/services/prompt_evolution_runtime.py#L1157) |

## `core/services/prompt_feedback_tail.py`
_Per-turn memory grouping and scoped reaction feedback, outside cached prefix._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `append_memory_group` | `(tail, memories, session_id, section_error)` | Keep memory provenance tied to the actual assembled memory group. | [src](../../../core/services/prompt_feedback_tail.py#L10) |
| function | `append_reaction_feedback` | `(tail, session_id, derived_inputs, section_error)` | Resolve identity from runtime context; never accept a model-supplied UID. | [src](../../../core/services/prompt_feedback_tail.py#L22) |

## `core/services/prompt_future_resolution.py`
_Bounded future resolution extracted from prompt_contract (same deadlines)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_future` | `(future, name, *, started, phase_timeout, default=…, max_s=…)` | — | [src](../../../core/services/prompt_future_resolution.py#L10) |

## `core/services/prompt_heartbeat_self_knowledge.py`
_Heartbeat self-knowledge section builder._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_heartbeat_self_knowledge_section` | `()` | Build a compact self-knowledge section for the heartbeat prompt. | [src](../../../core/services/prompt_heartbeat_self_knowledge.py#L28) |
| function | `partition_heartbeat_self_knowledge_section` | `(section)` | Split the critical prefix from ordinary heartbeat self-knowledge. | [src](../../../core/services/prompt_heartbeat_self_knowledge.py#L779) |

## `core/services/prompt_memory_recall.py`
_Supplementary non-blocking recall during visible prompt assembly._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `append_background_recall` | `(user_message, session_id, _dyn_memory_recall, derived_inputs, _sec_err)` | Surface prepared associations only when they match the current message. | [src](../../../core/services/prompt_memory_recall.py#L18) |

## `core/services/prompt_meta_learning.py`
_Chat projection of explicitly classified, actionable behavior hypotheses._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `actionable_hypotheses` | `()` | Use memo provenance; unclassified history remains available in legacy views. | [src](../../../core/services/prompt_meta_learning.py#L7) |
| function | `append_meta_learning` | `(*, mode, add, on_error)` | Extracted awareness call; other modes and switches retain the original producer. | [src](../../../core/services/prompt_meta_learning.py#L48) |

## `core/services/prompt_mode_layout.py`
_Reversible prompt-layout policy for the visible chat and code lanes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mode_layout_v2_enabled` | `()` | Return whether the cache-first mode layout is active. | [src](../../../core/services/prompt_mode_layout.py#L21) |
| function | `scope_stable_blocks_v3_enabled` | `(*, scope=…)` | Route proven-stable blocks into the warmed chat/code prefix. | [src](../../../core/services/prompt_mode_layout.py#L43) |
| function | `_drop_workshop_rules_for_chat` | `(text)` | — | [src](../../../core/services/prompt_mode_layout.py#L100) |
| function | `filter_visible_rules` | `(text, *, scope)` | Keep universal rules in code mode and conversational rules in chat. | [src](../../../core/services/prompt_mode_layout.py#L111) |
| function | `recency_anchor` | `(*, scope)` | A short cache-late reminder; stable contracts live cache-first in V2. | [src](../../../core/services/prompt_mode_layout.py#L136) |

## `core/services/prompt_mutation_loop.py`
_Prompt Mutation Loop — apply, score, auto-rollback on negative score._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/prompt_mutation_loop.py#L55) |
| function | `_workspace_path` | `(target_file)` | — | [src](../../../core/services/prompt_mutation_loop.py#L59) |
| function | `_load` | `()` | — | [src](../../../core/services/prompt_mutation_loop.py#L63) |
| function | `_save` | `(items)` | — | [src](../../../core/services/prompt_mutation_loop.py#L77) |
| class | `PromptMutationError` | `` | — | [src](../../../core/services/prompt_mutation_loop.py#L91) |
| function | `_check_target` | `(target_file)` | Raise PromptMutationError if the target is not safely mutable. | [src](../../../core/services/prompt_mutation_loop.py#L95) |
| function | `_active_mutation_for_file` | `(items, target_file)` | — | [src](../../../core/services/prompt_mutation_loop.py#L111) |
| function | `_recent_mutation_for_file` | `(items, target_file, now)` | — | [src](../../../core/services/prompt_mutation_loop.py#L121) |
| function | `_snapshot_signals` | `()` | — | [src](../../../core/services/prompt_mutation_loop.py#L139) |
| function | `_score_mutation` | `(item)` | — | [src](../../../core/services/prompt_mutation_loop.py#L171) |
| function | `apply_mutation` | `(*, target_file, new_content, source=…, reason=…, metadata=…)` | Write new_content to target_file, snapshotting previous content. | [src](../../../core/services/prompt_mutation_loop.py#L194) |
| function | `rollback_mutation` | `(mutation_id, *, note=…, auto=…)` | Restore the file to its pre-mutation content. Returns True on success. | [src](../../../core/services/prompt_mutation_loop.py#L269) |
| function | `record_mutation` | `(*, target_file, source=…, reason=…, metadata=…)` | Record that a mutation was applied externally (no file write). | [src](../../../core/services/prompt_mutation_loop.py#L321) |
| function | `resolve_mutation` | `(mutation_id, *, outcome, note=…)` | — | [src](../../../core/services/prompt_mutation_loop.py#L359) |
| function | `_update_and_maybe_auto_rollback` | `(item, now)` | Returns 'unchanged' | 'updated' | 'auto_rolled_back'. | [src](../../../core/services/prompt_mutation_loop.py#L376) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/prompt_mutation_loop.py#L423) |
| function | `list_mutations` | `(*, status=…, limit=…)` | — | [src](../../../core/services/prompt_mutation_loop.py#L446) |
| function | `get_mutation` | `(mutation_id, *, include_snapshot=…)` | — | [src](../../../core/services/prompt_mutation_loop.py#L457) |
| function | `list_evolvable_files` | `()` | — | [src](../../../core/services/prompt_mutation_loop.py#L466) |
| function | `list_protected_files` | `()` | — | [src](../../../core/services/prompt_mutation_loop.py#L470) |
| function | `build_prompt_mutation_loop_surface` | `()` | — | [src](../../../core/services/prompt_mutation_loop.py#L476) |
| function | `_surface_summary` | `(monitoring, adopted, rolled_back, auto_rolled)` | — | [src](../../../core/services/prompt_mutation_loop.py#L509) |
| function | `build_prompt_mutation_loop_prompt_section` | `()` | — | [src](../../../core/services/prompt_mutation_loop.py#L529) |

## `core/services/prompt_observer.py`
_Prompt-cluster (Den Intelligente Central) — Phase 1: live on/off + trace for de_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_overrides` | `()` | Læs ALLE eksplicit satte prompt-sektion-switches i ÉN query (pr. build). | [src](../../../core/services/prompt_observer.py#L127) |
| function | `section_enabled` | `(label, *, blacklisted, overrides)` | Skal denne prompt-sektion med? | [src](../../../core/services/prompt_observer.py#L155) |
| function | `observe_discarded_content` | `(label, content)` | En slukket sektions indhold blev netop kasseret — prøvetag det. | [src](../../../core/services/prompt_observer.py#L165) |
| function | `observe_build` | `(*, lane, included, dropped_disabled, dropped_budget, dropped_error=…)` | Ét central.observe pr. prompt-build → trace af hvad der kom med + hvorfor noget | [src](../../../core/services/prompt_observer.py#L181) |
| function | `observe_section_error` | `(label, error, *, lane=…)` | En enkelt prompt-sektion-builder kastede → observe straks (synlig + pollbar). | [src](../../../core/services/prompt_observer.py#L207) |
| function | `set_section` | `(label, enabled)` | Slå en prompt-sektion ON/OFF LIVE (ingen genstart) — Bjørn/MC-kaldbar. | [src](../../../core/services/prompt_observer.py#L221) |
| function | `list_overrides` | `()` | Read-only projektion af aktive overrides (til MC/debug). | [src](../../../core/services/prompt_observer.py#L229) |

## `core/services/prompt_overhead.py`
_Den faste prompt-prefix' størrelse i tokens — DELT kilde for trigger og visning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_workspace_for_session` | `(session_id)` | Workspace-navnet der styrer hvilke identitetsfiler prefixen bærer. | [src](../../../core/services/prompt_overhead.py#L47) |
| function | `stable_prefix_tokens` | `(provider=…, model=…, session_id=…)` | Tokens i den stabile system-prefix. 0 når den ikke kan måles. | [src](../../../core/services/prompt_overhead.py#L69) |
| function | `reset_cache` | `()` | Ryd memoen. Bruges af tests; prefixen selv ændrer sig kun ved workspace-edit. | [src](../../../core/services/prompt_overhead.py#L96) |

## `core/services/prompt_owner_cache_epoch.py`
_Cross-process invalidation epoch for one owner's visible prompt caches._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_key` | `(user_id)` | — | [src](../../../core/services/prompt_owner_cache_epoch.py#L18) |
| function | `owner_prompt_cache_epoch` | `(user_id)` | Return this owner's epoch, or None when cache reuse is unsafe. | [src](../../../core/services/prompt_owner_cache_epoch.py#L23) |
| function | `bump_owner_prompt_cache_epoch` | `(user_id)` | Invalidate one owner's prompt caches in every process; fail on DB error. | [src](../../../core/services/prompt_owner_cache_epoch.py#L46) |

## `core/services/prompt_protected_sections.py`
_Navngivne prompt-sektioner der hverken må budgeteres eller slankes væk._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `register` | `(name, content)` | Husk ``content`` hvis ``name`` er en beskyttet sektion. | [src](../../../core/services/prompt_protected_sections.py#L52) |
| function | `find_spans` | `(text)` | Sorterede, ikke-overlappende ``(start, slut)`` for beskyttet indhold. | [src](../../../core/services/prompt_protected_sections.py#L64) |

## `core/services/prompt_quick_facts.py`
_Read and budget the stable QUICK_FACTS prompt block._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_quick_facts_sections` | `(text)` | Return (title, start, length) for each Markdown heading section. | [src](../../../core/services/prompt_quick_facts.py#L19) |
| function | `compact_quick_facts_evidence` | `(text)` | Drop only dated, long evidence narratives; retain facts and structure. | [src](../../../core/services/prompt_quick_facts.py#L46) |
| function | `_is_chat_code_only` | `(title)` | Match på præfiks — `_quick_facts_sections` trunkerer titler til 60 tegn. | [src](../../../core/services/prompt_quick_facts.py#L77) |
| function | `drop_code_only_sections_for_chat` | `(text)` | Drop whole QUICK_FACTS sections that only describe code-lane mechanics. | [src](../../../core/services/prompt_quick_facts.py#L83) |
| function | `_report_quick_facts_pressure` | `(msg, severity)` | Record a capacity incident on state changes only; never notify the owner. | [src](../../../core/services/prompt_quick_facts.py#L96) |
| function | `_quick_facts_capacity_notice` | `(text, *, max_chars, cut_at, reporter=…)` | Return a deterministic capacity notice or None below the warning threshold. | [src](../../../core/services/prompt_quick_facts.py#L113) |
| function | `quick_facts_section` | `(*, workspace_dir, max_chars=…, reporter=…, mode=…)` | Build the legacy secret-redacted QUICK_FACTS block byte-for-byte. | [src](../../../core/services/prompt_quick_facts.py#L158) |

## `core/services/prompt_relevance_backend.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_run_with_wall_clock_timeout` | `(fn, *, timeout)` | Run ``fn()`` in a daemon thread with a hard wall-clock deadline. | [src](../../../core/services/prompt_relevance_backend.py#L22) |
| class | `_BoundedLLMCall` | `` | Result of a bounded LLM call — neutral across Ollama / OllamaFreeAPI. | [src](../../../core/services/prompt_relevance_backend.py#L51) |
| function | `_call_bounded_relevance_llm` | `(prompt)` | Dispatch a bounded relevance/memory-selection prompt. | [src](../../../core/services/prompt_relevance_backend.py#L62) |
| function | `_call_openai_compat_relevance` | `(*, provider, prompt, model, timeout)` | Generic openai-compat relevance call (mistral, nim, openrouter, ...). | [src](../../../core/services/prompt_relevance_backend.py#L123) |
| function | `_call_opencode_relevance` | `(*, prompt, model, timeout)` | Call OpenCode Zen free models via the OpenAI-compatible cheap lane. | [src](../../../core/services/prompt_relevance_backend.py#L244) |
| function | `_call_ollamafreeapi_relevance` | `(*, prompt, model, timeout)` | OllamaFreeAPI silently drops its ``timeout`` kwarg, so we run the call | [src](../../../core/services/prompt_relevance_backend.py#L319) |
| function | `_call_local_ollama_relevance` | `(*, prompt)` | — | [src](../../../core/services/prompt_relevance_backend.py#L381) |
| class | `BoundedPromptRelevanceResult` | `` | — | [src](../../../core/services/prompt_relevance_backend.py#L462) |
| class | `BoundedPromptRelevanceAttempt` | `` | — | [src](../../../core/services/prompt_relevance_backend.py#L474) |
| class | `BoundedMemorySelectionResult` | `` | — | [src](../../../core/services/prompt_relevance_backend.py#L485) |
| class | `BoundedMemorySelectionAttempt` | `` | — | [src](../../../core/services/prompt_relevance_backend.py#L492) |
| function | `run_bounded_nl_prompt_relevance` | `(*, text, mode, compact, workspace_dir)` | — | [src](../../../core/services/prompt_relevance_backend.py#L502) |
| function | `bounded_nl_prompt_relevance_smoke` | `(*, text, workspace_dir, mode=…, compact=…)` | — | [src](../../../core/services/prompt_relevance_backend.py#L573) |
| function | `run_bounded_nl_memory_entry_selection` | `(*, user_message, entries, max_lines, workspace_dir, mode=…)` | — | [src](../../../core/services/prompt_relevance_backend.py#L598) |
| function | `load_visible_relevance_prompt` | `(*, workspace_dir)` | — | [src](../../../core/services/prompt_relevance_backend.py#L675) |
| function | `load_visible_memory_selection_prompt` | `(*, workspace_dir)` | — | [src](../../../core/services/prompt_relevance_backend.py#L689) |
| function | `_resolve_relevance_target` | `()` | — | [src](../../../core/services/prompt_relevance_backend.py#L703) |
| function | `_selected_relevance_model` | `()` | — | [src](../../../core/services/prompt_relevance_backend.py#L723) |
| function | `_build_relevance_prompt` | `(*, instructions, text, mode, compact)` | — | [src](../../../core/services/prompt_relevance_backend.py#L729) |
| function | `_build_memory_selection_prompt` | `(*, instructions, user_message, entries, max_lines, mode=…)` | — | [src](../../../core/services/prompt_relevance_backend.py#L750) |
| function | `_parse_relevance_response` | `(text, mode)` | — | [src](../../../core/services/prompt_relevance_backend.py#L775) |
| function | `_parse_memory_selection_response` | `(text, *, entry_count, max_lines)` | — | [src](../../../core/services/prompt_relevance_backend.py#L812) |
| function | `_bounded_memory_candidates` | `(entries)` | — | [src](../../../core/services/prompt_relevance_backend.py#L863) |
| function | `_coerce_bool` | `(value)` | — | [src](../../../core/services/prompt_relevance_backend.py#L874) |

## `core/services/prompt_request_capture.py`
_Final outbound request measurements used by the existing prompt_dump facade._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `source_provenance` | `()` | First-capture disk evidence; deliberately not a loaded-code attestation. | [src](../../../core/services/prompt_request_capture.py#L13) |
| class | `Capture` | `` | — | [src](../../../core/services/prompt_request_capture.py#L30) |
| function | `_run_id` | `(explicit=…)` | — | [src](../../../core/services/prompt_request_capture.py#L36) |
| function | `capture_request` | `(payload, *, provider, phase, encoding, run_id=…, round_index=…, wire_body=…)` | Observe an already-final payload without modifying it or request headers. | [src](../../../core/services/prompt_request_capture.py#L43) |
| function | `capture_result` | `(capture, *, usage, observed_model=…, first_event_ms=…, outcome=…)` | Separate append-only outcome; absent usage/latency stays unknown. | [src](../../../core/services/prompt_request_capture.py#L90) |
| function | `compare_wire` | `(a, b)` | Exact UTF-8/JSON byte difference, not a provider-token cache prediction. | [src](../../../core/services/prompt_request_capture.py#L106) |

## `core/services/prompt_section_accounting.py`
_Opt-in accounting of existing section decisions; never selects content._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Accounting` | `` | — | [src](../../../core/services/prompt_section_accounting.py#L12) |
| function | `note` | `(name, stage, outcome, content=…, *, reason=…)` | — | [src](../../../core/services/prompt_section_accounting.py#L20) |
| function | `collect` | `()` | — | [src](../../../core/services/prompt_section_accounting.py#L37) |
| function | `final_parts` | `(parts)` | — | [src](../../../core/services/prompt_section_accounting.py#L47) |
| function | `snapshot` | `(account)` | — | [src](../../../core/services/prompt_section_accounting.py#L53) |
| function | `persist` | `(assembly, *, cache_hit, provider, model, session_id)` | — | [src](../../../core/services/prompt_section_accounting.py#L60) |

## `core/services/prompt_section_impact.py`
_Lightweight prompt-section answer-impact telemetry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SectionImpact` | `` | — | [src](../../../core/services/prompt_section_impact.py#L19) |
| function | `_terms` | `(text)` | — | [src](../../../core/services/prompt_section_impact.py#L27) |
| function | `estimate_section_impact` | `(label, section_text, answer_text)` | — | [src](../../../core/services/prompt_section_impact.py#L35) |
| function | `observe_answer_impact` | `(*, run_id, answer_text, sections)` | — | [src](../../../core/services/prompt_section_impact.py#L50) |
| function | `remember_prompt_sections` | `(*, session_id, sections)` | — | [src](../../../core/services/prompt_section_impact.py#L75) |
| function | `observe_last_prompt_answer_impact` | `(*, session_id, run_id, answer_text)` | — | [src](../../../core/services/prompt_section_impact.py#L86) |

## `core/services/prompt_section_reevaluation.py`
_Revurderings-løkke for slukkede prompt-sektioner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_digest` | `(text)` | — | [src](../../../core/services/prompt_section_reevaluation.py#L54) |
| function | `_lines` | `(text)` | — | [src](../../../core/services/prompt_section_reevaluation.py#L58) |
| function | `substance` | `(text)` | Scorer om indholdet er værd at læse. ``{score: 0..1, reasons: [...]}``. | [src](../../../core/services/prompt_section_reevaluation.py#L62) |
| function | `observe_discarded` | `(label, content)` | Prøvetag indhold som blacklisten netop har forkastet. Gratis og selv-sikker. | [src](../../../core/services/prompt_section_reevaluation.py#L105) |
| function | `_read_samples` | `()` | — | [src](../../../core/services/prompt_section_reevaluation.py#L148) |
| function | `evaluate` | `()` | Vurdér alle prøvetagne, slukkede kanaler. Ren læsning — tænder intet. | [src](../../../core/services/prompt_section_reevaluation.py#L173) |
| function | `_review_enabled` | `()` | — | [src](../../../core/services/prompt_section_reevaluation.py#L225) |
| function | `_review` | `(candidates)` | Lad Jarvis dømme sine egne slukkede kanaler. Ét billigt kald pr. sweep (≤1/døgn). | [src](../../../core/services/prompt_section_reevaluation.py#L241) |
| function | `_propose` | `(candidates)` | Læg forslaget hvor Bjørn og Centralen kan se det — med sin egen begrundelse. | [src](../../../core/services/prompt_section_reevaluation.py#L303) |
| function | `maybe_run_sweep` | `()` | Kør vurderingen højst én gang i døgnet. Ren DB-læsning + aritmetik (~ms). | [src](../../../core/services/prompt_section_reevaluation.py#L337) |
| function | `reevaluation_surface` | `()` | Overflade til Centralen/MC: hvilke slukkede kanaler fortjener et nyt blik? | [src](../../../core/services/prompt_section_reevaluation.py#L363) |

## `core/services/prompt_section_stale_cache.py`
_Kort stale-while-revalidate-cache til dyre, brugeruafhængige promptdele._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Entry` | `` | — | [src](../../../core/services/prompt_section_stale_cache.py#L22) |
| function | `_default_spawn` | `(callback)` | — | [src](../../../core/services/prompt_section_stale_cache.py#L32) |
| function | `_store` | `(key, value, *, stored_at=…)` | — | [src](../../../core/services/prompt_section_stale_cache.py#L38) |
| function | `get_or_refresh` | `(key, builder, *, now=…, spawn=…)` | Hent snapshot; refresh stale data uden at blokere den synlige lane. | [src](../../../core/services/prompt_section_stale_cache.py#L48) |
| function | `context_key` | `(section, *, session_id=…, variant=…)` | Isolér snapshots pr. identitet/workspace/session og promptvariant. | [src](../../../core/services/prompt_section_stale_cache.py#L93) |
| function | `clear` | `()` | — | [src](../../../core/services/prompt_section_stale_cache.py#L109) |

## `core/services/prompt_self_signals.py`
_Self-signal assembly, preserving producer calls and legacy rendering._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_self_signals` | `(*, mode)` | — | [src](../../../core/services/prompt_self_signals.py#L5) |

## `core/services/prompt_sensory_state.py`
_Chat sensory state from bounded recorded fields, never mood-to-fact inference._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_age` | `(timestamp, now)` | — | [src](../../../core/services/prompt_sensory_state.py#L13) |
| function | `render_sensory_state` | `(*, visual, audio, now=…)` | Project known status and freshness, without claiming motion or room contents. | [src](../../../core/services/prompt_sensory_state.py#L27) |
| function | `build_sensory_state` | `()` | Read existing observations only; never capture, infer or write runtime state. | [src](../../../core/services/prompt_sensory_state.py#L58) |
| function | `append_sensory_context` | `(*, mode, add, on_error)` | Extracted orchestrator call, keeping producer exceptions observable. | [src](../../../core/services/prompt_sensory_state.py#L77) |

## `core/services/prompt_support_signals.py`
_Bounded inner-layer support signal builders._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_private_support_signal_instruction` | `()` | — | [src](../../../core/services/prompt_support_signals.py#L39) |
| function | `_growth_support_signal_instruction` | `()` | — | [src](../../../core/services/prompt_support_signals.py#L58) |
| function | `_self_model_support_signal_instruction` | `()` | — | [src](../../../core/services/prompt_support_signals.py#L78) |
| function | `_retained_memory_support_signal_instruction` | `()` | — | [src](../../../core/services/prompt_support_signals.py#L84) |
| function | `_reflection_support_signal_instruction` | `()` | — | [src](../../../core/services/prompt_support_signals.py#L115) |
| function | `_world_model_support_signal_instruction` | `()` | — | [src](../../../core/services/prompt_support_signals.py#L161) |
| function | `_goal_support_signal_instruction` | `()` | — | [src](../../../core/services/prompt_support_signals.py#L166) |
| function | `_runtime_awareness_support_signal_instruction` | `()` | — | [src](../../../core/services/prompt_support_signals.py#L213) |
| function | `_development_focus_support_signal_instruction` | `()` | — | [src](../../../core/services/prompt_support_signals.py#L259) |
| function | `_temporal_support_signal_instruction` | `()` | — | [src](../../../core/services/prompt_support_signals.py#L306) |
| function | `_reflection_direction_label` | `(signal_type)` | — | [src](../../../core/services/prompt_support_signals.py#L325) |
| function | `_world_model_direction_label` | `(signal_type)` | — | [src](../../../core/services/prompt_support_signals.py#L336) |
| function | `_goal_direction_label` | `(goal_type, canonical_key)` | — | [src](../../../core/services/prompt_support_signals.py#L345) |
| function | `_runtime_awareness_direction_label` | `(signal_type)` | — | [src](../../../core/services/prompt_support_signals.py#L353) |
| function | `_development_focus_direction_label` | `(focus_type, canonical_key)` | — | [src](../../../core/services/prompt_support_signals.py#L366) |

