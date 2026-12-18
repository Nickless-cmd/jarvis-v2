# `core.services.16` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/flade_stream_gate.py`
_Flade-frigivelsesgate — én autoritativ præsentationskontrakt på udgangen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FladeFejl` | `` | Én udsendt markør: den rå blok og validatorens fejl. Kun i hukommelsen. | [src](../../../core/services/flade_stream_gate.py#L60) |
| class | `SurfaceOccurrence` | `` | Identity and Python-character span in one released text result. | [src](../../../core/services/flade_stream_gate.py#L76) |
| class | `GateResult` | `` | — | [src](../../../core/services/flade_stream_gate.py#L86) |
| class | `_Fragments` | `` | List with the length of emitted text maintained in constant time. | [src](../../../core/services/flade_stream_gate.py#L93) |
| method | `_Fragments.__init__` | `(self)` | — | [src](../../../core/services/flade_stream_gate.py#L96) |
| method | `_Fragments.append` | `(self, text)` | — | [src](../../../core/services/flade_stream_gate.py#L100) |
| function | `_uafsluttet_markor` | `(tekst)` | Længden af den længste hale der er et ufuldstændigt fence-prefix. | [src](../../../core/services/flade_stream_gate.py#L105) |
| function | `_scan_fence_end` | `(text, pos, in_string, escaped, marker=…)` | Find a fence outside JSON strings, retaining at most two pending ticks. | [src](../../../core/services/flade_stream_gate.py#L119) |
| function | `_uafsluttet_kodehegn` | `(tekst, *, linjestart)` | Hold an unfinished fence line until its complete delimiter is known. | [src](../../../core/services/flade_stream_gate.py#L141) |
| function | `_uafsluttet_bar_markor` | `(tekst, *, linjestart, i_andet_hegn)` | Længden af en hale ved linjestart der kan blive en bar ``jarvis-ui``-blok. | [src](../../../core/services/flade_stream_gate.py#L163) |
| function | `_kan_blive_json_fortsaettelse` | `(del_linje)` | True hvis en ufærdig linje stadig kan udvikle sig til JSON-fortsættelse. | [src](../../../core/services/flade_stream_gate.py#L193) |
| function | `_find_bar_blok_slut_i_hold` | `(hold)` | Returnér slut-indeks (ekskl. afsluttende ``\n``) hvis bar blok er færdig. | [src](../../../core/services/flade_stream_gate.py#L203) |
| class | `FladeReleaseGate` | `` | Holder uafsluttede ``jarvis-ui``-blokke tilbage og validerer dem ved luk. | [src](../../../core/services/flade_stream_gate.py#L246) |
| method | `FladeReleaseGate.__init__` | `(self, *, run_id=…, maks_hold=…, identity_enabled=…, fail_closed=…, fejlsink=…)` | — | [src](../../../core/services/flade_stream_gate.py#L254) |
| method | `FladeReleaseGate.degraderet` | `(self)` | Antal blokke denne gate har degraderet. Til telemetri og tests. | [src](../../../core/services/flade_stream_gate.py#L291) |
| method | `FladeReleaseGate.holder` | `(self)` | True når der lige nu ligger en uafsluttet flade tilbage. | [src](../../../core/services/flade_stream_gate.py#L296) |
| method | `FladeReleaseGate.pending` | `(self)` | Whether text is buffered or being discarded across a boundary. | [src](../../../core/services/flade_stream_gate.py#L301) |
| method | `FladeReleaseGate._discard_overflow` | `(self)` | Discard without buffering until a provable close; preserve following prose. | [src](../../../core/services/flade_stream_gate.py#L305) |
| method | `FladeReleaseGate._avancer_tilstand` | `(self, tekst)` | Opdatér linjestart og evt. omgivende ikke-jarvis-ui kodehegn. | [src](../../../core/services/flade_stream_gate.py#L361) |
| method | `FladeReleaseGate._find_foerste_bar_start` | `(self, tekst)` | Find indeks for første bare ``jarvis-ui``-blok i ``tekst``. | [src](../../../core/services/flade_stream_gate.py#L431) |
| method | `FladeReleaseGate._find_alternative_surface` | `(self, text)` | Find a complete top-level Markdown header, skipping outer code. | [src](../../../core/services/flade_stream_gate.py#L493) |
| method | `FladeReleaseGate.feed` | `(self, text)` | Tilføj tekst og returnér den del der må frigives nu. | [src](../../../core/services/flade_stream_gate.py#L523) |
| method | `FladeReleaseGate.feed_structured` | `(self, text)` | Return released text and optional identities relative to that text. | [src](../../../core/services/flade_stream_gate.py#L527) |
| method | `FladeReleaseGate._feed` | `(self, text, *, structured)` | — | [src](../../../core/services/flade_stream_gate.py#L531) |
| method | `FladeReleaseGate._feed_piece` | `(self, piece, *, structured)` | — | [src](../../../core/services/flade_stream_gate.py#L560) |
| method | `FladeReleaseGate._append_surface` | `(self, ud, surfaces, degradations, blok)` | — | [src](../../../core/services/flade_stream_gate.py#L744) |
| method | `FladeReleaseGate._identity` | `(self, start, end)` | — | [src](../../../core/services/flade_stream_gate.py#L767) |
| method | `FladeReleaseGate.flush` | `(self)` | Frigiv det sidste. En uafsluttet fence degraderes; en bar blok valideres. | [src](../../../core/services/flade_stream_gate.py#L774) |
| method | `FladeReleaseGate.flush_structured` | `(self)` | Flush with identities for complete bare blocks, if enabled. | [src](../../../core/services/flade_stream_gate.py#L778) |
| method | `FladeReleaseGate._flush` | `(self, *, structured)` | — | [src](../../../core/services/flade_stream_gate.py#L782) |
| method | `FladeReleaseGate._kan_repareres` | `(self)` | En degraderet blok skal have identitet når den kan repareres, også uden pilot. | [src](../../../core/services/flade_stream_gate.py#L816) |
| method | `FladeReleaseGate._frigiv` | `(self, blok)` | Validér en komplet blok med den autoritative kontrakt. | [src](../../../core/services/flade_stream_gate.py#L820) |
| method | `FladeReleaseGate._release_block` | `(self, blok, *, certify)` | — | [src](../../../core/services/flade_stream_gate.py#L835) |
| method | `FladeReleaseGate._noter_fejl` | `(self, blok)` | — | [src](../../../core/services/flade_stream_gate.py#L847) |
| method | `FladeReleaseGate._frigiv_certified` | `(self, blok)` | Preserve legacy output while failing closed on uncertain validation. | [src](../../../core/services/flade_stream_gate.py#L860) |
| method | `FladeReleaseGate._noter_gate_fejl` | `(self)` | Tæl en gate-fejl (guarden kastede) uden at røre fejlsinken eller leveringen. | [src](../../../core/services/flade_stream_gate.py#L892) |
| method | `FladeReleaseGate._degrader` | `(self, *, rapportér=…)` | — | [src](../../../core/services/flade_stream_gate.py#L900) |

## `core/services/flade_surface_provenance.py`
_Bounded process-local proof from producer gate to exact public v2 release._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SurfaceProvenance` | `` | — | [src](../../../core/services/flade_surface_provenance.py#L17) |
| method | `SurfaceProvenance.__init__` | `(self, *, clock=…, capacity=…, ttl=…)` | — | [src](../../../core/services/flade_surface_provenance.py#L18) |
| method | `SurfaceProvenance._prune` | `(self)` | — | [src](../../../core/services/flade_surface_provenance.py#L28) |
| method | `SurfaceProvenance.remember` | `(self, run, surface, text)` | — | [src](../../../core/services/flade_surface_provenance.py#L38) |
| method | `SurfaceProvenance.bind` | `(self, producer_run, wire_run, source, raw, mapped)` | — | [src](../../../core/services/flade_surface_provenance.py#L57) |
| method | `SurfaceProvenance.verify` | `(self, wire_run, surfaces)` | — | [src](../../../core/services/flade_surface_provenance.py#L96) |
| method | `SurfaceProvenance.verified_digest` | `(self, wire_run, surface, *, producer_run=…)` | Return the digest for exact coordinates and, if supplied, producer. | [src](../../../core/services/flade_surface_provenance.py#L116) |
| method | `SurfaceProvenance.locate` | `(self, wire_run, surface_id, revision)` | Resolve one already-bound identity to its exact public coordinates. | [src](../../../core/services/flade_surface_provenance.py#L135) |
| method | `SurfaceProvenance.verify_stream` | `(self, wire_run, surfaces, capability)` | — | [src](../../../core/services/flade_surface_provenance.py#L149) |

## `core/services/flade_surface_release_binding.py`
_One authority for binding producer surface identity to public wire placement._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `remember_release` | `(producer_run, source, raw, *, registry=…)` | Remember exact producer spans before any projection can bind them. | [src](../../../core/services/flade_surface_release_binding.py#L8) |
| function | `bind_release` | `(producer_run, wire_run, source, raw, *, block_index, start, text, registry=…)` | Map and bind a gate-issued identity; return nothing on uncertain proof. | [src](../../../core/services/flade_surface_release_binding.py#L25) |
| function | `correction_target` | `(wire_run, surface_id, revision, *, registry=…)` | Resolve correction placement only through the provenance registry. | [src](../../../core/services/flade_surface_release_binding.py#L43) |

## `core/services/flade_surface_remap.py`
_Conservative mapping of one gate release through order-preserving transforms._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_utf16_length` | `(text)` | — | [src](../../../core/services/flade_surface_remap.py#L15) |
| class | `TextPart` | `` | — | [src](../../../core/services/flade_surface_remap.py#L20) |
| class | `MappedSurface` | `` | — | [src](../../../core/services/flade_surface_remap.py#L27) |
| function | `remap_surfaces` | `(result, parts)` | Map only proven, unchanged releases in linear time; otherwise return (). | [src](../../../core/services/flade_surface_remap.py#L41) |

## `core/services/flade_surface_wire.py`
_Translate a verified terminal release into conservative v2 surface offsets._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `map_terminal_release` | `(source, raw, block_index, start, text)` | — | [src](../../../core/services/flade_surface_wire.py#L12) |

## `core/services/flade_terminal_provenance.py`
_Private object-identity evidence for an authoritative terminal frame._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Origin` | `` | — | [src](../../../core/services/flade_terminal_provenance.py#L15) |
| class | `_ProducerTerminal` | `` | — | [src](../../../core/services/flade_terminal_provenance.py#L22) |
| class | `_DeliveredTerminal` | `` | — | [src](../../../core/services/flade_terminal_provenance.py#L26) |
| function | `_put` | `(registry, key, value, now)` | — | [src](../../../core/services/flade_terminal_provenance.py#L37) |
| function | `origin` | `(run, session, capability, *, producer_run=…)` | — | [src](../../../core/services/flade_terminal_provenance.py#L43) |
| function | `register_detached` | `(source)` | — | [src](../../../core/services/flade_terminal_provenance.py#L51) |
| function | `detached_origin` | `(run, session)` | Resolve only the verified producer alias belonging to this live log. | [src](../../../core/services/flade_terminal_provenance.py#L59) |
| function | `producer_terminal` | `(frame, source, *, outcome)` | — | [src](../../../core/services/flade_terminal_provenance.py#L73) |
| function | `transfer` | `(frame, source, producer_capability, subscriber_capability, *, destination_run=…)` | Transfer only the intact producer object to one subscriber capability. | [src](../../../core/services/flade_terminal_provenance.py#L84) |
| function | `delivered` | `(frame, run, session, subscriber_capability)` | — | [src](../../../core/services/flade_terminal_provenance.py#L102) |

## `core/services/flow_state_detection.py`
_Flow State Detection — when everything clicks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `update_flow_detection` | `(*, recent_outcomes, correction_count=…, sustained_minutes=…)` | — | [src](../../../core/services/flow_state_detection.py#L11) |
| function | `get_flow_state` | `()` | — | [src](../../../core/services/flow_state_detection.py#L33) |
| function | `build_flow_state_surface` | `()` | — | [src](../../../core/services/flow_state_detection.py#L37) |

## `core/services/followup_observer.py`
_Followup-cluster — gør den agentiske followup-loop synlig i Den Intelligente Central._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe` | `(nerve, run_id, **data)` | — | [src](../../../core/services/followup_observer.py#L24) |
| function | `note_round` | `(run_id, round_num, provider=…, model=…, *, exchanges=…)` | En agentisk followup-runde startede. Metadata-only. | [src](../../../core/services/followup_observer.py#L33) |
| function | `note_round_failed` | `(run_id, round_num, provider=…, error=…, **data)` | En followup-runde fejlede (provider-fejl) → synlig. Det er her copilot-400 / | [src](../../../core/services/followup_observer.py#L41) |
| function | `note_round_retry` | `(run_id, round_num, attempt, reason=…, *, outcome=…, **data)` | RUND-NIVEAU RETRY (spec §4.1/S7): en forbigående runde-fejl blev retry'et | [src](../../../core/services/followup_observer.py#L49) |
| function | `note_lean_prompt` | `(run_id, round_num, *, provider=…, model=…, before_chars=…, after_chars=…, saved_tokens=…, applied=…)` | LEAN AGENTIC-PROMPT (spec §4.7/I7): på runde ≥2 trimmede vi den tunge per-turn- | [src](../../../core/services/followup_observer.py#L67) |
| function | `note_loop_complete` | `(run_id, *, rounds=…, exit_reason=…, provider=…, model=…)` | Followup-loopet sluttede → observe runder kørt + exit-grund (completed/ | [src](../../../core/services/followup_observer.py#L81) |
| function | `note_empty_completion` | `(run_id, *, provider=…, model=…, rounds=…, tools_executed=…, session_id=…, path=…)` | TAVS CUT-OFF: loopet sluttede 'completed' men producerede INTET synligt svar. | [src](../../../core/services/followup_observer.py#L90) |
| function | `note_truncation` | `(run_id, *, provider=…, model=…, text_len=…, round_num=…)` | AFKORTET SVAR (finish_reason='length'): provideren lukkede streamen tidligt, | [src](../../../core/services/followup_observer.py#L129) |
| function | `note_hollow_promise` | `(run_id, *, provider=…, model=…, round_index=…, session_id=…, resolved=…)` | TOM LØFTE (4. jul): modellen lovede imminent handling men kaldte NUL værktøj hele | [src](../../../core/services/followup_observer.py#L163) |
| function | `note_resend` | `(run_id, *, provider=…, model=…, recovered=…)` | RESEND-PÅ-TOM (Bjørn option 1): runtimen fangede en transient tom completion | [src](../../../core/services/followup_observer.py#L206) |
| function | `note_leak` | `(run_id, *, provider=…, model=…, chars=…, reason=…)` | LEAK/DUMP: modellen echoede et råt (kæmpe) tool-result som prosa-svar i stedet | [src](../../../core/services/followup_observer.py#L215) |
| function | `note_degeneration` | `(run_id, *, provider=…, model=…, reason=…, chars=…)` | MODEL-LOOP: streaming-laget fangede en runaway-repetition og dræbte den ved | [src](../../../core/services/followup_observer.py#L234) |
| function | `followup_summary` | `(*, window=…)` | Read-only: nylig followup-loop-aktivitet (til MC). Self-safe. | [src](../../../core/services/followup_observer.py#L253) |

## `core/services/followup_output_budget.py`
_Output-token budget for agentic follow-up rounds + the "reasoning ate the_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `followup_max_tokens` | `(provider, model=…)` | Output budget for one follow-up round on ``provider``. | [src](../../../core/services/followup_output_budget.py#L35) |
| function | `reasoning_exhausted` | `(*, finish_reason, text, tool_calls)` | True when the provider stopped for length and nothing usable came out: | [src](../../../core/services/followup_output_budget.py#L43) |
| function | `supports_nonthinking_retry` | `(provider, model)` | Only DeepSeek thinking models can be re-run with thinking disabled. | [src](../../../core/services/followup_output_budget.py#L53) |
| function | `nonthinking_retry_body` | `()` | Extra request fields that disable DeepSeek thinking for the retry round. | [src](../../../core/services/followup_output_budget.py#L61) |

## `core/services/forced_tool_choice_probe.py`
_Måling: honorerer providerne `tool_choice="required"`?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `note_forced_round` | `(*, run_id, provider, model, round_index, finish_reason, tool_calls, text_chars, reasoning_chars, tools_advertised, thinking_disabled)` | Registrér udfaldet af én runde kørt med ``tool_choice="required"``. | [src](../../../core/services/forced_tool_choice_probe.py#L50) |

## `core/services/forgetting_curve.py`
_Forgetting Curve — det jeg bliver ved at se, bliver. Resten falmer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `emne_for` | `(source)` | Emne-noeglen er KILDEN, ikke teksten. | [src](../../../core/services/forgetting_curve.py#L81) |
| function | `_ts` | `(iso)` | ISO-tidsstempel -> epoch-sekunder. None naar det ikke kan laeses. | [src](../../../core/services/forgetting_curve.py#L99) |
| function | `_emne_poster_indenfor` | `(reg, emne, nu_ts)` | (tidsstempel, noegle) for poster med SAMME emne inden for vinduet. | [src](../../../core/services/forgetting_curve.py#L110) |
| function | `_load` | `()` | — | [src](../../../core/services/forgetting_curve.py#L131) |
| function | `_save` | `(reg)` | — | [src](../../../core/services/forgetting_curve.py#L141) |
| function | `noegle_for` | `(focus, summary)` | Stabil identitet for et erindrings-udtraek. Udtraek baerer intet id. | [src](../../../core/services/forgetting_curve.py#L149) |
| function | `_normaliser` | `(preview)` | Sammenligningsform: smaa bogstaver, ingen tegnsaetning, eet mellemrum. | [src](../../../core/services/forgetting_curve.py#L173) |
| function | `_uden_praefiks` | `(preview)` | Fjern `focus`-praefikset («tankestroem: …») fra en `content_preview`. | [src](../../../core/services/forgetting_curve.py#L186) |
| function | `_find_dublet` | `(reg, tekst)` | Noeglen paa en post med SAMME normaliserede indhold, hvis nogen. | [src](../../../core/services/forgetting_curve.py#L199) |
| function | `register_memory` | `(*, memory_key, content_preview=…, initial_decay=…, source=…)` | Register a memory for decay tracking. | [src](../../../core/services/forgetting_curve.py#L247) |
| function | `reinforce_memory` | `(memory_key)` | Reinforce a memory — reset decay, increment reinforcement count. | [src](../../../core/services/forgetting_curve.py#L303) |
| function | `apply_decay_tick` | `(decay_increment=…)` | Apply one decay tick to all registered memories. | [src](../../../core/services/forgetting_curve.py#L315) |
| function | `get_active_memories` | `()` | Return memories with decay < 0.9 (still active). | [src](../../../core/services/forgetting_curve.py#L355) |
| function | `get_faded_memories` | `()` | Return memories with decay >= 0.9 (faded but archived). | [src](../../../core/services/forgetting_curve.py#L364) |
| function | `_is_carried` | `(payload)` | Baerer denne post indhold om mig/relationen — eller er den telemetri? | [src](../../../core/services/forgetting_curve.py#L400) |
| function | `carried_integrity` | `()` | Hvor meget af det baarne er stadig intakt — laest af laengslen. | [src](../../../core/services/forgetting_curve.py#L406) |
| function | `build_forgetting_curve_surface` | `()` | — | [src](../../../core/services/forgetting_curve.py#L470) |
| function | `tick` | `(_seconds=…)` | Hjerteslags-krog: se hvad der ER i sind nu, og lad resten falme. | [src](../../../core/services/forgetting_curve.py#L492) |

## `core/services/forgetting_engine.py`
_Forgetting engine — Lag 11 deletion logic._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_fredet_path` | `(path)` | — | [src](../../../core/services/forgetting_engine.py#L64) |
| function | `is_fredet_table` | `(table)` | — | [src](../../../core/services/forgetting_engine.py#L68) |
| function | `compute_period_label` | `(released_at, now)` | Render an aged period as a human label. | [src](../../../core/services/forgetting_engine.py#L76) |
| function | `_id_column_for` | `(table)` | Return the primary-key column name for a fade-eligible table. | [src](../../../core/services/forgetting_engine.py#L105) |
| function | `_scan_table_for_candidates` | `(*, table, workspace_id, decay_threshold, min_age_days, limit)` | Find IDs of rows that should fade. | [src](../../../core/services/forgetting_engine.py#L112) |
| function | `_soft_delete_row` | `(table, row_id)` | Mark row as soft-deleted. Returns True if updated. | [src](../../../core/services/forgetting_engine.py#L158) |
| function | `_hard_delete_expired_rows` | `(table, grace_days)` | Hard-delete rows whose grace window has expired. | [src](../../../core/services/forgetting_engine.py#L171) |
| function | `run_auto_cycle` | `(*, workspace_id)` | One auto-track cycle: scan, soft-delete, grace-sweep. | [src](../../../core/services/forgetting_engine.py#L185) |
| function | `release_memory` | `(*, memory_kind, memory_id, workspace_id=…, why=…)` | Self-track release: hard-delete + marker. Irrevocable. | [src](../../../core/services/forgetting_engine.py#L261) |
| function | `_is_anniversary` | `(released_at, now)` | True if the age of released_at is within 1 day of a round-number bucket. | [src](../../../core/services/forgetting_engine.py#L361) |
| function | `_is_proximity` | `(released_at, now)` | True if released_at is in the active 14–90 day window. | [src](../../../core/services/forgetting_engine.py#L368) |
| function | `format_forgetting_section_for_heartbeat` | `(*, workspace_id=…)` | Compact prompt-injection lines for the heartbeat awareness section. | [src](../../../core/services/forgetting_engine.py#L378) |

## `core/services/forgetting_runtime.py`
_Daemon for the forgetting (Lag 11) auto-track._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get_workspace_lock` | `(workspace_id)` | Lazy per-workspace lock. | [src](../../../core/services/forgetting_runtime.py#L24) |
| function | `_run_one_cycle` | `(workspace_id)` | Acquire workspace lock, run engine, release. Never raises. | [src](../../../core/services/forgetting_runtime.py#L34) |
| function | `_list_active_workspaces` | `()` | Phase 1: only the default workspace. | [src](../../../core/services/forgetting_runtime.py#L63) |
| function | `_resolve_interval_seconds` | `()` | Read cadence from settings each loop entry — picks up edits. | [src](../../../core/services/forgetting_runtime.py#L68) |
| function | `_loop` | `()` | — | [src](../../../core/services/forgetting_runtime.py#L78) |
| function | `start_forgetting_runtime` | `()` | Start the periodic forgetting daemon. Idempotent. | [src](../../../core/services/forgetting_runtime.py#L98) |
| function | `stop_forgetting_runtime` | `()` | Signal the loop to exit. | [src](../../../core/services/forgetting_runtime.py#L111) |

## `core/services/gate_adapters.py`
_Gate-adaptere (unified-gate A.5) — wrapper EKSISTERENDE gates som Verdict-returnerende._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `claim_scanner_adapter` | `(ctx)` | claim_scanner.scan_response: repareret tekst ≠ input → claims fanget (YELLOW). | [src](../../../core/services/gate_adapters.py#L20) |
| function | `fabricated_claim_adapter` | `(ctx)` | detect_fabricated_work_claims: work-claim uden tool-evidens → YELLOW. | [src](../../../core/services/gate_adapters.py#L35) |
| function | `fact_gate_adapter` | `(ctx)` | fact_gate_enforce: uverificerede tal-/status-påstande → YELLOW (warn/fodnote). | [src](../../../core/services/gate_adapters.py#L82) |
| function | `_publish_diagnosis_event` | `(kind, result, session_id, run_id)` | Publicér det signal mood-regulatoren abonnerer på. | [src](../../../core/services/gate_adapters.py#L124) |
| function | `diagnosis_adapter` | `(ctx)` | Uverificeret completion-claim ELLER diagnose → YELLOW 'warn'. | [src](../../../core/services/gate_adapters.py#L141) |
| function | `register_truthgate_adapters` | `(k)` | Registrér TruthGate-cluster-adapterne i kernen (post_output, kognitiv). | [src](../../../core/services/gate_adapters.py#L183) |
| function | `register_truthgate_adapters_once` | `(k)` | Idempotent — registrér KUN hvis ikke allerede registreret (kaldes pr. run i | [src](../../../core/services/gate_adapters.py#L190) |

## `core/services/gate_auth.py`
_Auth-cluster gate 🔒 — tool-access (rolle-håndhævelse), SECURITY fail-CLOSED._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `auth_gate` | `(ctx)` | ctx: {role, scope, name}. Returnér ét SECURITY-Verdict for tool-access. | [src](../../../core/services/gate_auth.py#L25) |

## `core/services/gate_commit.py`
_Commit-cluster gate (beslutnings-disciplin)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `commit_gate` | `(ctx)` | Kør Commit-clusterens decision-conflict-check og returnér ét GRADERET Verdict. | [src](../../../core/services/gate_commit.py#L18) |
| function | `veto_gate` | `(ctx)` | Commit-cluster: affektiv bruger-pushback gater tool-eksekvering. | [src](../../../core/services/gate_commit.py#L44) |

## `core/services/gate_enforcement.py`
_Governed per-gate enforce-kill-switch for PRE-eksekverings-gates._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_enforced` | `(nerve, klass)` | True hvis gatens håndhævelse er aktiv. | [src](../../../core/services/gate_enforcement.py#L32) |
| function | `note_suppressed_block` | `(nerve, cluster, reason, *, detected_text=…, trigger_pattern=…, source_file=…, source_line=…, session_id=…, run_id=…)` | En gate ville have blokeret, men håndhævelsen er governed-OFF → registrér det som | [src](../../../core/services/gate_enforcement.py#L47) |

## `core/services/gate_eval.py`
_Gate-eval & paritets-harness (unified-gate Task 0.2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_as_verdict` | `(name, raw)` | Normalisér en gate-returværdi til Verdict (genbruger kernens parser). | [src](../../../core/services/gate_eval.py#L35) |
| function | `_replay_marked` | `(turns, gate_fn, *, name=…)` | Kør gate_fn over hver turns `ctx`. Returnér verdicts + ét fejl-flag pr. turn. | [src](../../../core/services/gate_eval.py#L40) |
| function | `replay` | `(turns, gate_fn, *, name=…)` | Kør gate_fn over hver turns `ctx` og returnér normaliserede verdicts. | [src](../../../core/services/gate_eval.py#L60) |
| function | `parity` | `(turns, old_fn, new_fn)` | Sammenlign to gate-implementeringer pr. turn. Grøn paritet = nul mismatches | [src](../../../core/services/gate_eval.py#L65) |
| function | `score` | `(turns, gate_fn, *, label_key=…)` | Mål en gates beslutning mod ground-truth-labels pr. turn. | [src](../../../core/services/gate_eval.py#L88) |
| function | `load_fixtures` | `(path)` | Læs et jsonl-fixturset (én turn pr. linje). Tomme/kommenterede linjer ignoreres. | [src](../../../core/services/gate_eval.py#L120) |

## `core/services/gate_execution.py`
_Execution-cluster gate 🔒 — én graderet SECURITY-gate for ALLE tool-eksekverings-_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_red` | `(nerve, reason, classification)` | — | [src](../../../core/services/gate_execution.py#L46) |
| function | `_yellow` | `(nerve, classification)` | — | [src](../../../core/services/gate_execution.py#L51) |
| function | `_green` | `(nerve, classification)` | — | [src](../../../core/services/gate_execution.py#L56) |
| function | `_rapporter_fail_open` | `(nerve, hvad, exc)` | En SECURITY-gate der fejler ÅBENT må aldrig gøre det tavst. | [src](../../../core/services/gate_execution.py#L62) |
| function | `_spor_run_id` | `()` | Hvilken koersel fyrede gaten. Self-safe: et manglende spor maa aldrig | [src](../../../core/services/gate_execution.py#L95) |
| function | `_spor_session_id` | `()` | — | [src](../../../core/services/gate_execution.py#L102) |
| function | `execution_gate` | `(ctx)` | Én SECURITY-gate, dispatch på ctx['action']. Returnér ét graderet Verdict. | [src](../../../core/services/gate_execution.py#L108) |
| class | `ExecCheck` | `` | — | [src](../../../core/services/gate_execution.py#L226) |
| function | `_to_check` | `(v)` | — | [src](../../../core/services/gate_execution.py#L233) |
| function | `_decide` | `(nerve, ctx)` | Route gennem Den Intelligente Central (SECURITY). Defense-in-depth: hvis central- | [src](../../../core/services/gate_execution.py#L249) |
| function | `check_command` | `(command, session_id=…, *, blocked_only=…)` | — | [src](../../../core/services/gate_execution.py#L295) |
| function | `check_file` | `(path, session_id=…, *, kind=…, blocked_only=…)` | — | [src](../../../core/services/gate_execution.py#L302) |
| function | `check_workspace_trust` | `(tool_name)` | — | [src](../../../core/services/gate_execution.py#L309) |
| function | `check_operator` | `(path, session_id=…, *, file_exists=…)` | — | [src](../../../core/services/gate_execution.py#L314) |
| function | `check_upload` | `(path, *, block_on_unavailable=…)` | Malware-scan en uploadet fil GENNEM Centralen (SECURITY). .allowed=False ⇔ infected/ | [src](../../../core/services/gate_execution.py#L321) |
| function | `_gate_repeat_key` | `(gate, subject)` | — | [src](../../../core/services/gate_execution.py#L355) |
| function | `gate_observation` | `(check, *, gate, subject, remedy=…, status=…)` | Byg et IN-LOOP tool-resultat ud af en gate-dom — brugbart nok til selvkorrektion. | [src](../../../core/services/gate_execution.py#L361) |
| function | `reset_gate_repeat_counts` | `()` | Nulstil gentagelses-tællere (tests + sessionsskift). | [src](../../../core/services/gate_execution.py#L438) |

## `core/services/gate_kernel.py`
_GateKernel — central orchestrator for alle gates (spec 2026-06-21)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Decision` | `` | — | [src](../../../core/services/gate_kernel.py#L24) |
| class | `GateClass` | `` | — | [src](../../../core/services/gate_kernel.py#L31) |
| class | `Verdict` | `` | — | [src](../../../core/services/gate_kernel.py#L40) |
| method | `Verdict.is_blocking` | `(self)` | — | [src](../../../core/services/gate_kernel.py#L59) |
| function | `worst` | `(verdicts)` | Aggregeret beslutning efter præcedens RED>YELLOW>GREEN>SKIP. | [src](../../../core/services/gate_kernel.py#L63) |
| class | `_Gate` | `` | — | [src](../../../core/services/gate_kernel.py#L71) |
| function | `_source_loc` | `(fn)` | Gatens egen registrerings-placering (fil + firstlineno) via inspect. Self-safe: | [src](../../../core/services/gate_kernel.py#L82) |
| class | `GateKernel` | `` | — | [src](../../../core/services/gate_kernel.py#L103) |
| method | `GateKernel.__init__` | `(self, *, flag_reader=…, emit=…)` | — | [src](../../../core/services/gate_kernel.py#L104) |
| method | `GateKernel.register` | `(self, name, phase, fn, *, klass=…, timeout_ms=…, flag_key=…)` | — | [src](../../../core/services/gate_kernel.py#L112) |
| method | `GateKernel.gates_for` | `(self, phase)` | — | [src](../../../core/services/gate_kernel.py#L120) |
| method | `GateKernel._fail_verdict` | `(self, g, reason)` | — | [src](../../../core/services/gate_kernel.py#L124) |
| method | `GateKernel._run_one` | `(self, g, ctx)` | — | [src](../../../core/services/gate_kernel.py#L130) |
| method | `GateKernel.run_phase` | `(self, phase, ctx)` | Kør alle gates i en fase isoleret; emit ÉT event; returnér verdicts. | [src](../../../core/services/gate_kernel.py#L173) |
| function | `_normalize` | `(g, raw)` | Tillad gates at returnere en færdig Verdict, et dict, eller None (=GREEN). | [src](../../../core/services/gate_kernel.py#L204) |
| function | `_default_flag_reader` | `(flag_key)` | Returnér True/False hvis flag'et er EKSPLICIT sat i shared_cache, ellers None | [src](../../../core/services/gate_kernel.py#L223) |
| function | `_default_emit` | `(kind, payload)` | — | [src](../../../core/services/gate_kernel.py#L238) |
| function | `kernel` | `()` | — | [src](../../../core/services/gate_kernel.py#L250) |

## `core/services/gate_loop.py`
_Loop-cluster gate — agentisk loop-kontrol, GRADERET._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `loop_gate` | `(ctx)` | ctx: {round, max_rounds, consecutive_empty, max_empty, consecutive_tool_only, | [src](../../../core/services/gate_loop.py#L25) |

## `core/services/gate_memory.py`
_Memory-cluster gate — promotion til identitets-filer, GRADERET._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_candidate_text` | `(candidate)` | — | [src](../../../core/services/gate_memory.py#L25) |
| function | `memory_promotion_gate` | `(ctx)` | ctx: {candidate, kind: 'user_md'|'memory_md'}. Returnér ét GRADERET Verdict. | [src](../../../core/services/gate_memory.py#L32) |

## `core/services/gate_mutation.py`
_Mutation-cluster gate 🔒 — én graderet SECURITY-gate + ÉN kanonisk kilde for de_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hits` | `(target, blocklist)` | — | [src](../../../core/services/gate_mutation.py#L60) |
| function | `mutation_gate` | `(ctx)` | Én SECURITY-gate, dispatch på ctx['kind']: 'module' | 'prompt' | 'record'. | [src](../../../core/services/gate_mutation.py#L66) |
| class | `MutCheck` | `` | — | [src](../../../core/services/gate_mutation.py#L128) |
| function | `_decide` | `(nerve, ctx)` | Route gennem Den Intelligente Central (SECURITY, fail-CLOSED). Defense-in-depth: | [src](../../../core/services/gate_mutation.py#L133) |
| function | `check_module` | `(target)` | auto_improvement_proposer._is_safe_target — True ⇔ sikkert at foreslå. | [src](../../../core/services/gate_mutation.py#L147) |
| function | `check_prompt_target` | `(name)` | prompt_mutation_loop._check_target — allowed + besked (kald-stedet raiser). | [src](../../../core/services/gate_mutation.py#L152) |
| function | `check_record` | `(target_path)` | identity_mutation_log.record_mutation — allowed + blok-grund. | [src](../../../core/services/gate_mutation.py#L158) |

## `core/services/gate_override.py`
_Per-kald gate-override — Jarvis' eksplicitte, loggede tilsidesættelse af en gate._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Armed` | `` | Én armeret one-shot. Forbruges ved første kald der matcher nøglen. | [src](../../../core/services/gate_override.py#L69) |
| function | `_expire_locked` | `(now)` | Fjern udløbne armeringer. Kaldes KUN med ``_LOCK`` taget. Returnerer antal fjernet. | [src](../../../core/services/gate_override.py#L80) |
| function | `_note_key_miss` | `(tool_name, feeling, armed_keys)` | En armering findes for samme værktøj men en ANDEN feeling. | [src](../../../core/services/gate_override.py#L88) |
| function | `arm_override` | `(event_id, reason, *, nerve=…, ttl_seconds=…)` | Armér ÉN one-shot for den hændelse ``event_id`` peger på. | [src](../../../core/services/gate_override.py#L107) |
| function | `consume_override` | `(tool_name, feeling)` | Forbrug en armeret one-shot for (tool_name, feeling). | [src](../../../core/services/gate_override.py#L202) |
| function | `_notify_owner` | `(tool_name, feeling, reason, event_id)` | Fortæl Bjørn at en gate blev overstyret. Kører i en daemon-tråd — en HTTP-request | [src](../../../core/services/gate_override.py#L260) |
| function | `override_state` | `()` | Observabilitet: hvad er armeret lige nu, og hvad er udløbet? Read-only, kaster aldrig. | [src](../../../core/services/gate_override.py#L281) |
| function | `_reset_for_tests` | `()` | Ryd al armeret tilstand. Kun til tests — den rigtige reset er en genstart. | [src](../../../core/services/gate_override.py#L308) |

## `core/services/gate_pattern_learning.py`
_Gate-mønster-læring — vane-bryder oven på gate-substratet (2026-07-13)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_hydrated` | `()` | Genindlæs den durable snapshot ÉN gang ved første brug (ikke ved import → tests offline-rene). | [src](../../../core/services/gate_pattern_learning.py#L40) |
| function | `_normalize_detected` | `(text)` | Normalisér den detekterede substring til en vane-FORM: lowercase, whitespace-kollaps, | [src](../../../core/services/gate_pattern_learning.py#L56) |
| function | `record_gate_pattern` | `(pattern, detected_text, *, session_id=…, now=…)` | Registrér én gate-fyring for (pattern, detected_text). Self-safe — kaster ALDRIG. | [src](../../../core/services/gate_pattern_learning.py#L67) |
| function | `repeated_patterns` | `(threshold=…, now=…)` | Overflade vane-kandidaterne: mønstre med count ≥ threshold indenfor alders-vinduet. | [src](../../../core/services/gate_pattern_learning.py#L121) |
| function | `_evict_oldest_locked` | `()` | Drop den ældste (mindst nyligt sete) nøgle. Kaldes under _LOCK. | [src](../../../core/services/gate_pattern_learning.py#L140) |
| function | `_emit_repeat_nudge` | `(pattern, sample, count, *, n_sessions)` | Nudge-substratet: fortæl Centralen at et gate-mønster er blevet en VANE. Self-safe. | [src](../../../core/services/gate_pattern_learning.py#L149) |
| function | `_persist_best_effort` | `(force=…)` | Bedste-indsats durabel snapshot til runtime_state (overlever genstart). Fire-and-forget, | [src](../../../core/services/gate_pattern_learning.py#L167) |
| function | `hydrate` | `()` | Genindlæs durabel snapshot fra runtime_state ind i in-memory-store. Kaldes eksplicit | [src](../../../core/services/gate_pattern_learning.py#L195) |
| function | `_reset` | `()` | Test-hook: ryd in-memory-store + durabel snapshot + hydrate-flag (ren slate, så | [src](../../../core/services/gate_pattern_learning.py#L227) |

## `core/services/gate_privacy.py`
_Privacy-cluster gate 🔒 — cross-user-deling, GRADERET + fail-CLOSED._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `privacy_gate` | `(ctx)` | ctx: {text, current_user_id}. Returnér ét SECURITY-Verdict for cross-user-deling. | [src](../../../core/services/gate_privacy.py#L26) |

## `core/services/gate_proactivity.py`
_Proactivity-cluster gate — verifikations-disciplin, GRADERET (R2 blød / R2.5 hård)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `proactivity_gate` | `(ctx)` | ctx: {reasoning_tier}. Returnér ét GRADERET Verdict for verifikations-disciplin. | [src](../../../core/services/gate_proactivity.py#L26) |

## `core/services/gate_review.py`
_Review-cluster gate — selv-review-vurdering, GRADERET._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `review_gate` | `(ctx)` | ctx: {review} hvor review har risk_level (low/med/high) + score. | [src](../../../core/services/gate_review.py#L23) |

## `core/services/gate_shadow.py`
_Track 2 — SHADOW-kørsel af de sovende post_output-gates._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_enforced` | `(nerve)` | True hvis gaten er graduated til enforce (i _ENFORCED) OG ikke kill-switchet fra. | [src](../../../core/services/gate_shadow.py#L61) |
| function | `_enforce_verdict` | `(nerve, cluster, klass, verdict)` | Håndhæv en enforced gates ikke-grønne verdict = gør det SYNLIGT som central-incident. | [src](../../../core/services/gate_shadow.py#L72) |
| function | `POST_OUTPUT_GATES_CLUSTERS` | `()` | (nerve, cluster) i kald-rækkefølge — til test/introspektion. | [src](../../../core/services/gate_shadow.py#L99) |
| function | `_shadow_enabled` | `()` | True medmindre gate_kernel.shadow er EKSPLICIT slået fra. Fail-open til ON | [src](../../../core/services/gate_shadow.py#L104) |
| function | `_resolve` | `(mod_path, fn_attr)` | — | [src](../../../core/services/gate_shadow.py#L114) |
| function | `run_post_output_shadow` | `(ctx)` | Kør de 5 sovende gates i SKYGGE via central().decide. | [src](../../../core/services/gate_shadow.py#L119) |

## `core/services/gate_skill.py`
_Skill-Safety-cluster gate 🔒 — graderet SECURITY-gate for skill-indholds-scanning_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `skill_gate` | `(ctx)` | Scan skill-indhold via skill_scanner; returnér graderet Verdict. | [src](../../../core/services/gate_skill.py#L29) |
| class | `SkillScanVerdict` | `` | ScanResult-lignende facade så call-sites er near-drop-in. | [src](../../../core/services/gate_skill.py#L48) |
| method | `SkillScanVerdict.as_dict` | `(self)` | — | [src](../../../core/services/gate_skill.py#L55) |
| function | `_decide` | `(ctx)` | Route gennem Centralen (SECURITY, fail-CLOSED). Central-katastrofe → kør gaten | [src](../../../core/services/gate_skill.py#L59) |
| function | `check_skill_scan` | `(content)` | Scan skill-indhold gennem Centralen. Returnér ScanResult-lignende facade. | [src](../../../core/services/gate_skill.py#L74) |

## `core/services/gate_truth.py`
_Unified TruthGate (cluster B). Smelter Truth-klyngens tre homogene Verdict-gates_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `truth_gate` | `(ctx)` | Kør de tre Truth-checks på samme ctx og kombinér til ét Verdict. | [src](../../../core/services/gate_truth.py#L17) |
| function | `register_truth_nerve` | `(central)` | Registrér den unified TruthGate som post_output-nerve i Centralen. | [src](../../../core/services/gate_truth.py#L33) |

## `core/services/gate_verdict_ledger.py`
_Gate-verdict-ledger — in-memory akkumulator + batchet flush til persistent tabel._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record` | `(nerve, cluster, decision, reason=…)` | Akkumulér ét verdict in-memory. Billig, låst, kaster ALDRIG. | [src](../../../core/services/gate_verdict_ledger.py#L27) |
| function | `_drain` | `()` | Snapshot + nulstil akkumulatoren under lås. Returnerer delta-liste til UPSERT. | [src](../../../core/services/gate_verdict_ledger.py#L53) |
| function | `_requeue` | `(deltas)` | Læg ubekræftede deltas TILBAGE i akkumulatoren (merge-forward), så en fejlet flush | [src](../../../core/services/gate_verdict_ledger.py#L67) |
| function | `flush` | `()` | Skriv akkumulerede deltas til den persistente tabel. Returnerer antal rækker rørt. | [src](../../../core/services/gate_verdict_ledger.py#L100) |
| function | `summary` | `()` | Aggregeret verdict-fordeling pr. nerve fra den persistente tabel (survives restart). | [src](../../../core/services/gate_verdict_ledger.py#L125) |

## `core/services/ghost_networks.py`
_Ghost Networks — spor af mønstre der holdt op med at være aktive._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kernen` | `(navn)` | Skaer kildens praefiks fra: «Private inner note: X» -> «X». | [src](../../../core/services/ghost_networks.py#L70) |
| function | `_load` | `()` | — | [src](../../../core/services/ghost_networks.py#L82) |
| function | `_save` | `(spoegelser)` | — | [src](../../../core/services/ghost_networks.py#L92) |
| function | `_henfald` | `(doede_ved)` | Alderen som henfald. Var 0.0 og blev aldrig opdateret. | [src](../../../core/services/ghost_networks.py#L96) |
| function | `archive_dead_nodes` | `(node_ids, slags=…, doede_ved=…)` | Arkiver doede moenstre. Giver antallet der var nye. | [src](../../../core/services/ghost_networks.py#L106) |
| function | `_med_henfald` | `()` | Spoegelserne med deres AKTUELLE henfald — beregnet, ikke gemt. | [src](../../../core/services/ghost_networks.py#L129) |
| function | `tick` | `(_seconds=…)` | Hjerteslags-krog: saml de moenstre der er doet siden sidst. | [src](../../../core/services/ghost_networks.py#L135) |
| function | `describe_ghost_network` | `()` | Det MINDST falmede spoegelse — ikke det aeldste. | [src](../../../core/services/ghost_networks.py#L162) |
| function | `format_ghost_for_prompt` | `()` | — | [src](../../../core/services/ghost_networks.py#L175) |
| function | `reset_ghost_networks` | `()` | — | [src](../../../core/services/ghost_networks.py#L180) |
| function | `build_ghost_networks_surface` | `()` | — | [src](../../../core/services/ghost_networks.py#L184) |

## `core/services/git_actions.py`
_Rolle-aware git-eksekvering for code mode._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_git_container` | `(repo, *a, timeout=…)` | — | [src](../../../core/services/git_actions.py#L38) |
| function | `_human_attribution` | `()` | — | [src](../../../core/services/git_actions.py#L42) |
| function | `_commit_container` | `(repo, message)` | — | [src](../../../core/services/git_actions.py#L53) |
| function | `commit_all_container` | `(repo, message)` | — | [src](../../../core/services/git_actions.py#L61) |
| function | `_agent_attribution` | `()` | Jarvis' egen attribution: actor=jarvis, origin=interactive. | [src](../../../core/services/git_actions.py#L77) |
| function | `_uddrag` | `(blob, graense=…)` | Behold HALEN af en fejlbesked: aarsagen staar sidst, ikke foerst. | [src](../../../core/services/git_actions.py#L97) |
| function | `_dirty_paths_preview` | `(root, limit=…)` | List up to ``limit`` currently dirty paths in ``root`` for error context. | [src](../../../core/services/git_actions.py#L117) |
| function | `commit_paths_as_jarvis` | `(repo, message, paths=…, *, session_touched_paths=…)` | Commit uden shell — eksplicitte stier hele vejen, aldrig implicit ``git add -A``. | [src](../../../core/services/git_actions.py#L140) |
| function | `_operator_exec` | `(name, args)` | — | [src](../../../core/services/git_actions.py#L290) |
| function | `_ws_git` | `(root, uid, gitargs, timeout=…)` | Kør `git -C <root> <gitargs>` på brugerens bro. Returnér (rc, stdout, stderr). | [src](../../../core/services/git_actions.py#L295) |
| function | `_ws_attributed_commit` | `(root, uid, message, *, timeout=…)` | — | [src](../../../core/services/git_actions.py#L305) |
| function | `commit_all_workstation` | `(root, uid, message)` | — | [src](../../../core/services/git_actions.py#L335) |
| function | `commit_all` | `(target, container_repo, uid, message)` | — | [src](../../../core/services/git_actions.py#L353) |
| function | `parse_owner_repo` | `(remote_url)` | — | [src](../../../core/services/git_actions.py#L365) |
| function | `_ws_git_raw` | `(root, uid, cmd, timeout=…)` | Kør vilkårlig kommando i `root` på brugerens bro (til gh). | [src](../../../core/services/git_actions.py#L376) |
| function | `create_pr` | `(target, container_repo, uid, title, body)` | Commit → branch hvis på default → push → PR (API, ellers gh-fallback). | [src](../../../core/services/git_actions.py#L386) |
| function | `_create_pr_gh` | `(ws, root, uid, base, branch, title, body)` | — | [src](../../../core/services/git_actions.py#L426) |
| function | `_split_gh` | `(args)` | — | [src](../../../core/services/git_actions.py#L440) |

## `core/services/git_workspace_actions.py`
_Git-handlinger for code-mode's workspace-vaelgere._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_koer_lokalt` | `(root, args)` | — | [src](../../../core/services/git_workspace_actions.py#L34) |
| function | `_koer_over_bro` | `(root, args, uid)` | — | [src](../../../core/services/git_workspace_actions.py#L52) |
| function | `_koer` | `(kind, root, args, uid)` | Koer git og faa ét output pr. argument-liste. False = kunne ikke. | [src](../../../core/services/git_workspace_actions.py#L72) |
| function | `_rens` | `(navne)` | Git-linjer → rene navne. Fjerner markoerer, HEAD-pilen og dubletter. | [src](../../../core/services/git_workspace_actions.py#L81) |
| function | `list_branches` | `(*, kind, root, uid=…)` | Alle branches plus den aktuelle. Tomt resultat = ikke et repo. | [src](../../../core/services/git_workspace_actions.py#L94) |
| function | `checkout_branch` | `(*, kind, root, navn, opret=…, uid=…)` | Skift til en branch, eller opret og skift til en ny. | [src](../../../core/services/git_workspace_actions.py#L122) |
| function | `create_worktree` | `(*, kind, root, navn, sti=…, uid=…)` | Opret en ny lokal worktree med sin egen branch. | [src](../../../core/services/git_workspace_actions.py#L150) |

## `core/services/github_connector.py`
_GitHub-connector — API-klient + tool-handlers (v1: issues + PRs)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_headers` | `(token)` | — | [src](../../../core/services/github_connector.py#L53) |
| function | `_get` | `(user_id, path, params=…)` | — | [src](../../../core/services/github_connector.py#L61) |
| function | `list_issues` | `(user_id, repo, *, state=…)` | Issues i `repo` (owner/name). state: open|closed|all. | [src](../../../core/services/github_connector.py#L77) |
| function | `list_prs` | `(user_id, repo, *, state=…)` | Pull requests i `repo` (owner/name). state: open|closed|all. | [src](../../../core/services/github_connector.py#L92) |
| function | `_post` | `(user_id, path, payload)` | — | [src](../../../core/services/github_connector.py#L107) |
| function | `create_pr` | `(user_id, repo, *, head, base, title, body=…)` | Opret PR i `repo` (owner/name). head/base = branch-navne. | [src](../../../core/services/github_connector.py#L123) |

## `core/services/global_workspace.py`
_Global Workspace — shared broadcast buffer (Experiment 3: Global Workspace Theory)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `publish_to_workspace` | `(source, topic, signal_type, payload_summary)` | Add an entry to the shared workspace buffer. | [src](../../../core/services/global_workspace.py#L45) |
| function | `get_workspace_snapshot` | `()` | Return current workspace buffer as a list (newest last). | [src](../../../core/services/global_workspace.py#L63) |
| function | `_extract_topic` | `(event_kind, payload)` | Extract a short topic string from an event payload. | [src](../../../core/services/global_workspace.py#L69) |
| function | `_topic_jaccard` | `(topic_a, topic_b)` | Jaccard similarity between two topic strings (word-level). | [src](../../../core/services/global_workspace.py#L80) |
| function | `_handle_event` | `(kind, payload)` | Map eventbus event to workspace entry. | [src](../../../core/services/global_workspace.py#L91) |
| function | `_listener_loop` | `(q)` | — | [src](../../../core/services/global_workspace.py#L104) |
| function | `register_event_listeners` | `()` | Start background eventbus listener thread. | [src](../../../core/services/global_workspace.py#L120) |
| function | `stop_event_listeners` | `()` | Stop the background listener thread. | [src](../../../core/services/global_workspace.py#L141) |

## `core/services/gmail_connector.py`
_Gmail-connector — API-klient + tool-handlers (vertical: search + list)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_token` | `(user_id)` | — | [src](../../../core/services/gmail_connector.py#L226) |
| function | `_headers` | `(token)` | — | [src](../../../core/services/gmail_connector.py#L233) |
| function | `_clamp` | `(n, lo, hi, default)` | — | [src](../../../core/services/gmail_connector.py#L237) |
| function | `_fetch_messages` | `(user_id, query, max_results)` | Fælles kerne for search/list: hent id-liste → berig med headers/snippet. | [src](../../../core/services/gmail_connector.py#L245) |
| function | `search` | `(user_id, query, *, max_results=…)` | — | [src](../../../core/services/gmail_connector.py#L290) |
| function | `list_inbox` | `(user_id, *, max_results=…)` | — | [src](../../../core/services/gmail_connector.py#L296) |
| function | `_extract_body` | `(payload)` | Fold payload-træet ud og returnér (ren_tekst, html). | [src](../../../core/services/gmail_connector.py#L300) |
| function | `get_message` | `(user_id, message_id)` | Hent ÉN mail med fuld brødtekst (format=full). | [src](../../../core/services/gmail_connector.py#L333) |
| function | `modify_messages` | `(user_id, message_ids, *, action=…, dry_run=…)` | Flyt/arkivér/fortryd på EKSPLICITTE message-id'er. | [src](../../../core/services/gmail_connector.py#L396) |
| function | `_filter_fejl` | `(r)` | Fælles HTTP-fejlmapping for filter-endpoints. | [src](../../../core/services/gmail_connector.py#L479) |
| function | `list_filters` | `(user_id)` | List alle filtre på brugerens konto. | [src](../../../core/services/gmail_connector.py#L489) |
| function | `_kriterie_sat` | `(v)` | Er dette kriterie reelt sat? Booleaner tæller kun når de er sande. | [src](../../../core/services/gmail_connector.py#L522) |
| function | `create_filter` | `(user_id, criteria, action, *, dry_run=…)` | Opret et varigt filter. `dry_run` er default — et kald ændrer intet. | [src](../../../core/services/gmail_connector.py#L534) |
| function | `delete_filter` | `(user_id, filter_id, *, dry_run=…)` | Slet et filter. Påvirker kun fremtidige mails — ikke dem det alt har flyttet. | [src](../../../core/services/gmail_connector.py#L599) |
| function | `send_message` | `(user_id, to, subject, body)` | Send en mail på brugerens vegne. KRÆVER approval-flow før den eksponeres som tool. | [src](../../../core/services/gmail_connector.py#L629) |

## `core/services/goal_pursuit.py`
_Active Pursuit — kæden fra langsigtet mål til arbejdsskridt, evaluering og næste skridt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parse_iso` | `(ts)` | — | [src](../../../core/services/goal_pursuit.py#L47) |
| function | `_age_hours` | `(created_at, *, now=…)` | — | [src](../../../core/services/goal_pursuit.py#L60) |
| function | `_clip` | `(text, limit)` | — | [src](../../../core/services/goal_pursuit.py#L68) |
| function | `_map_priority` | `(goal_priority)` | — | [src](../../../core/services/goal_pursuit.py#L76) |
| function | `_extract_weakest_criterion` | `(*texts)` | Find et navngivet svageste/fejlende kriterium (fx fra goal_reporter-noter). | [src](../../../core/services/goal_pursuit.py#L88) |
| function | `_publish_event` | `(kind, payload)` | — | [src](../../../core/services/goal_pursuit.py#L103) |
| function | `select_active_goal` | `()` | Vælg ét aktivt mål fra ``long_horizon_goals``. | [src](../../../core/services/goal_pursuit.py#L110) |
| function | `derive_next_step` | `(goal, *, recent_updates=…, previous_steps=…, attempt_total=…)` | Udled ét konkret, afgrænset og handlingsorienteret arbejdsskridt for målet. | [src](../../../core/services/goal_pursuit.py#L141) |
| function | `register_pursuit_step` | `(goal, *, step_title, rationale=…)` | Opret skridtet i ``goal_pursuit_steps`` og læg det i ``initiative_queue``. | [src](../../../core/services/goal_pursuit.py#L269) |
| function | `evaluate_pursuit_step` | `(step_id, *, stale_after_hours=…, force=…, now=…)` | Mål mod DB om et åbent pursuit-skridt flyttede målet, og gem evalueringen. | [src](../../../core/services/goal_pursuit.py#L342) |
| function | `run_goal_pursuit_cycle` | `(*, goal_id=…, stale_after_hours=…, force_evaluate=…, now=…)` | Kør én fuld Active Pursuit-cyklus. | [src](../../../core/services/goal_pursuit.py#L561) |
| function | `format_pursuit_for_heartbeat` | `(*, max_goals=…)` | Kompakt én-linjes oversigt til heartbeat-prompten, så næste tur ser både | [src](../../../core/services/goal_pursuit.py#L651) |

## `core/services/goal_reporter.py`
_Goal reporter — fører systemets egne målinger tilbage til målet der bad om dem._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `scoring_axes_fingerprint` | `()` | Stabil streng over (kriterium, akse, tærskel) — ændres ved akseskift. | [src](../../../core/services/goal_reporter.py#L87) |
| function | `description_drift` | `(description)` | Pensionerede akse-begreber som beskrivelsen stadig kræver. Tom = ingen drift. | [src](../../../core/services/goal_reporter.py#L92) |
| function | `_criterion_fulfilment` | `(measured, target)` | Hvor stor en del af kriteriet er opfyldt — kappet ved 1.0. | [src](../../../core/services/goal_reporter.py#L98) |
| function | `measure_hollow_promise_axis` | `(*, days=…)` | Andel tvungne løfte-runder (forced=1) der endte uløst med tool_calls=0. | [src](../../../core/services/goal_reporter.py#L113) |
| function | `_find_goal` | `(*, title_fragment)` | Slå det aktive mål op hvis titel indeholder fragmentet. | [src](../../../core/services/goal_reporter.py#L151) |
| function | `collect_metrics` | `(*, days=…)` | Læs tallene. Et manglende tal bliver None. | [src](../../../core/services/goal_reporter.py#L161) |
| function | `compute_progress` | `(*, tick_score, coverage_rate, hollow_rate=…, adherence=…, prediction_accuracy=…, prediction_n=…, window_days=…)` | progress_pct + de enkelte kriterier. Svageste MÅLTE led bestemmer. | [src](../../../core/services/goal_reporter.py#L279) |
| function | `_format_note` | `(metrics, progress)` | Én kort note til update-loggen — tallene, ikke fortællingen om dem. | [src](../../../core/services/goal_reporter.py#L382) |
| function | `report_goal_metrics` | `(*, days=…, dry_run=…, goal_title_fragment=…)` | Mål, skriv til målet, returnér hvad der skete. Aldrig stille. | [src](../../../core/services/goal_reporter.py#L493) |

