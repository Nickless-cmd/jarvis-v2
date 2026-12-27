# `core.services.16` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/finitude_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_context_budget_tokens` | `()` | Resolve the active context-budget token limit. | [src](../../../core/services/finitude_runtime.py#L29) |
| function | `_appraisal_record` | `(*, kind, label, evidence, confidence, expires_at, allowed_effects, rendering, created_at=…)` | Structured finitude state; prose is rendering, not source truth. | [src](../../../core/services/finitude_runtime.py#L58) |
| function | `record_visible_model_transition` | `(*, previous_provider, previous_model, new_provider, new_model, trigger=…)` | — | [src](../../../core/services/finitude_runtime.py#L82) |
| function | `note_context_compaction` | `(*, session_id, freed_tokens, summary_text=…)` | — | [src](../../../core/services/finitude_runtime.py#L155) |
| function | `run_finitude_ritual` | `(*, trigger=…, last_visible_at=…)` | — | [src](../../../core/services/finitude_runtime.py#L213) |
| function | `_estimate_session_tokens` | `()` | Thin wrapper so tests can monkeypatch in this module's namespace. | [src](../../../core/services/finitude_runtime.py#L275) |
| function | `_token_utilization_pct` | `()` | Return integer pct of context budget used. 0 on any failure. | [src](../../../core/services/finitude_runtime.py#L284) |
| function | `_session_age_hours` | `()` | Return hours since the first message in the most-recently-touched session. | [src](../../../core/services/finitude_runtime.py#L303) |
| function | `_format_looming_end_section` | `()` | Render the two-line looming-end block, or '' if neither trigger active. | [src](../../../core/services/finitude_runtime.py#L343) |
| function | `_age_appraisal` | `(now)` | — | [src](../../../core/services/finitude_runtime.py#L370) |
| function | `_looming_end_appraisal` | `()` | — | [src](../../../core/services/finitude_runtime.py#L398) |
| function | `get_finitude_context_for_prompt` | `(*, max_chars=…)` | — | [src](../../../core/services/finitude_runtime.py#L429) |
| function | `build_finitude_surface` | `()` | — | [src](../../../core/services/finitude_runtime.py#L491) |
| function | `_build_annual_ritual_narrative` | `(*, year, recent_entries, transitions)` | — | [src](../../../core/services/finitude_runtime.py#L527) |
| function | `_monthly_quality_lane_enabled` | `()` | Single flag covers both annual and monthly finitude rituals. | [src](../../../core/services/finitude_runtime.py#L588) |
| function | `_is_due_for_monthly` | `(state, *, now)` | True iff no monthly reflection has been written for `now`'s YYYY-MM. | [src](../../../core/services/finitude_runtime.py#L596) |
| function | `_fetch_recent_broken_decisions_for_monthly` | `(*, days_back=…, limit=…)` | Pull broken-decision summaries from the events table for the last 30 days. | [src](../../../core/services/finitude_runtime.py#L603) |
| function | `_build_monthly_reflection_narrative` | `(*, year_month, chronicle_entries, transitions, broken_decisions)` | Build the 3-paragraph monthly reflection. Quality-lane LLM if enabled. | [src](../../../core/services/finitude_runtime.py#L650) |
| function | `run_monthly_finitude_reflection` | `(*, trigger=…, last_visible_at=…)` | Write one chronicle entry per calendar month. Skip-gate on empty months. | [src](../../../core/services/finitude_runtime.py#L736) |
| function | `_format_age_line` | `(now)` | Return a quiet 'du er N dage gammel' line. No LLM, no DB. | [src](../../../core/services/finitude_runtime.py#L822) |
| function | `_finitude_enabled` | `()` | — | [src](../../../core/services/finitude_runtime.py#L837) |
| function | `_is_birth_anniversary` | `(now)` | — | [src](../../../core/services/finitude_runtime.py#L842) |
| function | `_state` | `()` | — | [src](../../../core/services/finitude_runtime.py#L846) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/finitude_runtime.py#L851) |
| function | `_now` | `()` | — | [src](../../../core/services/finitude_runtime.py#L864) |

## `core/services/first_pass_recovery.py`
_Hvad gør vi når FØRSTE pas kom tilbage ubrugelig?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resend_target` | `(provider, model)` | (provider, model, thinking_mode) til ét gen-spørg efter et TOMT første pas. | [src](../../../core/services/first_pass_recovery.py#L35) |
| function | `first_pass_is_hollow` | `(text, tool_calls)` | Lovede første pas en handling uden at kalde ét eneste værktøj? | [src](../../../core/services/first_pass_recovery.py#L57) |
| function | `nudge_for_tool_calls` | `(*, message, provider, model, session_id, thinking_mode, tool_scope=…, local_exec=…)` | Spoerg ÉN gang mere, med nudget, ad en vej der ANNONCERER vaerktoejer. | [src](../../../core/services/first_pass_recovery.py#L79) |

## `core/services/flade_ack_authority.py`
_Atomic, conservative authorization for connection-bound render reports._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_scoped` | `(authorization, scope, connection, ticket, outcome, broker)` | Som `_record_scoped_inner`, men tæller afvist/ukendt status særskilt (række 78/81). | [src](../../../core/services/flade_ack_authority.py#L16) |
| function | `_record_scoped_inner` | `(authorization, scope, connection, ticket, outcome, broker)` | Linearize fresh SQLite authority checks and the bounded in-memory record. | [src](../../../core/services/flade_ack_authority.py#L33) |

## `core/services/flade_ack_connections.py`
_Bounded process-local evidence for authenticated live stream connections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_same_producer_scope` | `(wire, producer)` | — | [src](../../../core/services/flade_ack_connections.py#L17) |
| class | `AckConnections` | `` | — | [src](../../../core/services/flade_ack_connections.py#L34) |
| method | `AckConnections.__init__` | `(self, *, clock=…, max_connections=…)` | — | [src](../../../core/services/flade_ack_connections.py#L35) |
| method | `AckConnections._prune` | `(self)` | — | [src](../../../core/services/flade_ack_connections.py#L46) |
| method | `AckConnections.open` | `(self, scope)` | — | [src](../../../core/services/flade_ack_connections.py#L63) |
| method | `AckConnections.offer` | `(self, connection, surface_id, revision)` | Only a verified server-release event may supply this identity. | [src](../../../core/services/flade_ack_connections.py#L75) |
| method | `AckConnections.record` | `(self, scope, connection, ticket, outcome, *, before_publish=…)` | — | [src](../../../core/services/flade_ack_connections.py#L89) |
| method | `AckConnections.close` | `(self, connection)` | — | [src](../../../core/services/flade_ack_connections.py#L113) |
| method | `AckConnections.was_recovered` | `(self, scope)` | Whether the active producer already consumed its one recovery. | [src](../../../core/services/flade_ack_connections.py#L123) |
| method | `AckConnections.observed_failure` | `(self, scope, surface_ids)` | Read explicit failure evidence WITHOUT consuming the one recovery. | [src](../../../core/services/flade_ack_connections.py#L129) |
| method | `AckConnections.confirmed_render` | `(self, scope, surface_ids)` | Read explicit positive render evidence without consuming anything. | [src](../../../core/services/flade_ack_connections.py#L149) |
| method | `AckConnections.observed_outcomes` | `(self, scope, surface_ids)` | Read per-surface outcomes without consuming anything. | [src](../../../core/services/flade_ack_connections.py#L166) |
| method | `AckConnections.consume_failure` | `(self, scope, surface_ids, *, final=…)` | Claim at most one authenticated failure for this active run. | [src](../../../core/services/flade_ack_connections.py#L194) |

## `core/services/flade_ack_observation.py`
_Partial observations of retained durable offers, never ACK authority._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `retained_cohort_locked` | `(conn, scope)` | Aggregate a previously authorized scope without returning identifiers. | [src](../../../core/services/flade_ack_observation.py#L20) |

## `core/services/flade_ack_proxy.py`
_Private loopback delivery of an ACK to the live stream owner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `forward_to_owner` | `(location, scope, authorization, body)` | — | [src](../../../core/services/flade_ack_proxy.py#L15) |

## `core/services/flade_action_manifest.py`
_Fail-closed, owner-only pilot for one registered, immutable surface action._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | — | [src](../../../core/services/flade_action_manifest.py#L21) |
| function | `_revalidate_authority` | `(request, principal, workspace, session_id)` | Re-read token, revocation, account and session; cached middleware is insufficient. | [src](../../../core/services/flade_action_manifest.py#L40) |
| function | `resolve` | `(request, workspace, session_id, message_id)` | — | [src](../../../core/services/flade_action_manifest.py#L66) |
| function | `project` | `(raw, *, principal)` | Registered side-task projection for a verified owner. | [src](../../../core/services/flade_action_manifest.py#L116) |

## `core/services/flade_action_receipt.py`
_Durable at-most-once admission for deferred surface tool calls._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_connect` | `()` | — | [src](../../../core/services/flade_action_receipt.py#L36) |
| function | `_schema` | `(conn)` | — | [src](../../../core/services/flade_action_receipt.py#L43) |
| function | `migrate` | `()` | Install the guard with all workers stopped, before serving traffic. | [src](../../../core/services/flade_action_receipt.py#L70) |
| function | `migration_verified` | `()` | True only once ``migrate()`` has recorded the guard in this database. | [src](../../../core/services/flade_action_receipt.py#L83) |
| function | `_secret` | `()` | — | [src](../../../core/services/flade_action_receipt.py#L94) |
| function | `_encode` | `(payload)` | — | [src](../../../core/services/flade_action_receipt.py#L105) |
| function | `_digest` | `(secret, principal, workspace, conversation, action_id, encoded)` | — | [src](../../../core/services/flade_action_receipt.py#L110) |
| function | `_admit` | `(conn, principal, workspace, conversation, action_id, encoded, digest)` | ``claim`` inside the caller's write transaction. | [src](../../../core/services/flade_action_receipt.py#L119) |
| function | `claim` | `(principal, workspace, conversation, action_id, payload)` | Atomically reserve a scoped id, or return its existing result/conflict. | [src](../../../core/services/flade_action_receipt.py#L158) |
| function | `_rows` | `(conn, principal, workspace, conversation, prefix)` | — | [src](../../../core/services/flade_action_receipt.py#L169) |
| function | `_unbound_pilot_rows` | `(conn, principal, conversation)` | Pilot rows without an effect binding. Not filtered by workspace: wider is safer. | [src](../../../core/services/flade_action_receipt.py#L178) |
| function | `_state` | `(conn, principal, workspace, conversation, node, legacy, pilot_effect)` | — | [src](../../../core/services/flade_action_receipt.py#L189) |
| function | `node_state` | `(principal, workspace, conversation, node, legacy, *, pilot_effect=…)` | ``(revision, unresolved action id or None)`` for one node's action. | [src](../../../core/services/flade_action_receipt.py#L206) |
| function | `claim_node` | `(principal, workspace, conversation, node, legacy, content_revision, payload, *, pilot_effect=…)` | Claim ``node<revision>`` and mirror it into the legacy slot, atomically. | [src](../../../core/services/flade_action_receipt.py#L220) |
| function | `claim_effect` | `(principal, workspace, conversation, action_id, effect, content_revision, payload)` | Reserve a pilot transport id together with the effect slot, atomically. | [src](../../../core/services/flade_action_receipt.py#L256) |
| function | `finish_effect` | `(principal, workspace, conversation, action_id, effect, outcome)` | Settle the transport row and its effect slot in one transaction. | [src](../../../core/services/flade_action_receipt.py#L297) |
| function | `_settle_mirror` | `(conn, principal, workspace, conversation, action_id, outcome)` | Settle this member; settle its legacy slot once no member is unresolved. | [src](../../../core/services/flade_action_receipt.py#L316) |
| function | `revision` | `(principal, workspace, conversation, prefix)` | Number of settled dispatches for one server-derived action. | [src](../../../core/services/flade_action_receipt.py#L343) |
| function | `finish` | `(principal, workspace, conversation, action_id, outcome)` | — | [src](../../../core/services/flade_action_receipt.py#L361) |

## `core/services/flade_active_recovery.py`
_One bounded, client-reported degradation at an active run checkpoint._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RenderFeedback` | `` | De tre tilstande, holdt adskilt for ét aktivt run. | [src](../../../core/services/flade_active_recovery.py#L40) |
| function | `_feedback` | `(turn)` | — | [src](../../../core/services/flade_active_recovery.py#L51) |
| function | `_scope` | `(run)` | — | [src](../../../core/services/flade_active_recovery.py#L63) |
| function | `observed_render_failure` | `(run, turn)` | Læs eksplicit fejlevidens UDEN at forbruge den ene genopretning. | [src](../../../core/services/flade_active_recovery.py#L72) |
| function | `_feedback_text` | `(surface_id, revision)` | — | [src](../../../core/services/flade_active_recovery.py#L93) |
| function | `begin_render_correction` | `(run, turn)` | Læs evidensen og byg den ENE begrænsede korrektionsrundes feedback. | [src](../../../core/services/flade_active_recovery.py#L108) |
| function | `observed_render_confirmation` | `(run, turn, *, surface_ids=…)` | Læs positiv renderkvittering (rendered/interactive_ready), ikke-destruktivt. | [src](../../../core/services/flade_active_recovery.py#L128) |
| function | `observed_render_outcomes` | `(run, turn)` | Læs per-flade udfald (positiv/fejl) uden at forbruge noget. | [src](../../../core/services/flade_active_recovery.py#L144) |
| function | `_tekst_uden_flader` | `(round_text)` | Det modellen skrev uden om fladeblokke — kun dét er et tekstalternativ. | [src](../../../core/services/flade_active_recovery.py#L163) |
| function | `note_render_correction_outcome` | `(run, turn, *, round_text, released)` | Afgør håndteret vs fortsat uafklaret efter korrektionsrunden; én gang. | [src](../../../core/services/flade_active_recovery.py#L170) |
| function | `settle_render_correction_outcome` | `(run, turn, *, round_text, released)` | Keep the active run alive for the corrected surface's short ACK window. | [src](../../../core/services/flade_active_recovery.py#L195) |
| function | `note_render_correction_failed` | `(run, turn)` | Korrektionsrundens modelkald faldt (kastede/afbrød) → udfaldet er ukendt. | [src](../../../core/services/flade_active_recovery.py#L218) |
| function | `_marker_aktiv_fejl` | `(run, turn, surface_ids)` | Uafklaret fejl i den AKTIVE tur → samme ticket-evidens som en sen fejl (`failure_context`), så den også kan nå næste turs første request. | [src](../../../core/services/flade_active_recovery.py#L233) |
| function | `active_render_notice` | `(run, turn)` | — | [src](../../../core/services/flade_active_recovery.py#L244) |
| function | `note_released_surfaces` | `(run_id, turn, text, surfaces)` | Keep only bounded, deterministic fallback derived from the exact gate span. | [src](../../../core/services/flade_active_recovery.py#L272) |

## `core/services/flade_adoption.py`
_Adoption og ekspressivitet for ``jarvis-ui``-flader (B-skiven, 4/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikre_flader` | `(flader)` | — | [src](../../../core/services/flade_adoption.py#L62) |
| function | `_i_dag` | `()` | — | [src](../../../core/services/flade_adoption.py#L72) |
| function | `_tael_i_dag` | `()` | Tæl dagens linjer. Filen er kronologisk; dagens linjer ligger i halen. | [src](../../../core/services/flade_adoption.py#L76) |
| function | `_rotér_hvis_stor` | `()` | — | [src](../../../core/services/flade_adoption.py#L101) |
| function | `_skriv` | `(post)` | — | [src](../../../core/services/flade_adoption.py#L117) |
| function | `_gennemgaa` | `(node, ud, dybde=…)` | Saml type -> felter for en blok og alle dens børn (rekursivt, maks 6). | [src](../../../core/services/flade_adoption.py#L134) |
| function | `udtraek_flader` | `(tekst)` | Bladtype -> felter brugt, for alle parsebare ``jarvis-ui``-blokke. | [src](../../../core/services/flade_adoption.py#L155) |
| function | `noter_svar` | `(tekst, *, run_id=…)` | Ét assistent-svar ved udgangen: bar det en flade, og hvilke typer/felter. | [src](../../../core/services/flade_adoption.py#L166) |
| function | `noter_valg` | `(*, opgave, valg, bygget, flade=…, uafklaret=…)` | ``vaelg_flade`` afgjorde noget. ``kvalificerer`` = valget var en flade; ``uafklaret`` = opgaven kunne ikke læses (hverken flade eller prosa). | [src](../../../core/services/flade_adoption.py#L185) |
| function | `noter_widget` | `(*, titel=…)` | — | [src](../../../core/services/flade_adoption.py#L197) |
| function | `maal` | `(dage=…, kendte_typer=…)` | Aggregér adoption og ekspressivitet over de seneste ``dage`` dage. | [src](../../../core/services/flade_adoption.py#L201) |

## `core/services/flade_chart.py`
_Bounded chart validation, called by the existing surface guard._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_number` | `(v)` | — | [src](../../../core/services/flade_chart.py#L7) |
| function | `validate_chart` | `(data)` | Validate the renderer's chart contract; do not rewrite or invent data. | [src](../../../core/services/flade_chart.py#L11) |

## `core/services/flade_deferred_turn.py`
_Kontrakt for handlende chat-flader og deres indholdsrevision._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DeferredTurnAddress` | `` | — | [src](../../../core/services/flade_deferred_turn.py#L21) |
| method | `DeferredTurnAddress.public` | `(self)` | — | [src](../../../core/services/flade_deferred_turn.py#L28) |
| function | `_fejl` | `(adresse, code, message, *, retryable)` | — | [src](../../../core/services/flade_deferred_turn.py#L38) |
| function | `afslut_tool_resultat` | `(adresse, raw)` | Gør et ægte tool-resultat til en revision af den samme flade. | [src](../../../core/services/flade_deferred_turn.py#L54) |
| function | `kør_deferred_tool` | `(adresse, *, tool_name, arguments, allowed_tools, execute, register_approval=…)` | Kør gennem en allerede afgjort gate og behold fladens returadresse. | [src](../../../core/services/flade_deferred_turn.py#L83) |
| function | `aflæs_approval_resultat` | `(adresse, state, *, approval_id=…)` | Projicér approval-runtimens delte state tilbage i den oprindelige flade. | [src](../../../core/services/flade_deferred_turn.py#L124) |
| function | `_ui_blokke` | `(content)` | Indholdet af beskedens ``jarvis-ui``-hegn, læst linjevis som klienten gør. | [src](../../../core/services/flade_deferred_turn.py#L165) |
| function | `_objekter` | `(vaerdier, loft)` | De første ``loft`` objekter med deres rå indeks (klientens ``list``). | [src](../../../core/services/flade_deferred_turn.py#L196) |
| function | `_node_handlinger` | `(node, *, source_message_id, blok_indeks, sti, dybde=…)` | Find kun tool-noder som den native renderer faktisk kan nå. | [src](../../../core/services/flade_deferred_turn.py#L201) |
| function | `erklaerede_handlinger` | `(content, source_message_id)` | Server-afledte, persistente identiteter for renderbare tool-noder. | [src](../../../core/services/flade_deferred_turn.py#L276) |
| function | `erklaerede_nodeidentiteter` | `(content, source_message_id, tool, arguments)` | Server-id for HVER vist node med denne handling (tom liste: ingen). | [src](../../../core/services/flade_deferred_turn.py#L300) |
| function | `erklaeret_handling` | `(content, tool, arguments)` | Står præcis denne handling som en renderbar ``tool``-node? | [src](../../../core/services/flade_deferred_turn.py#L312) |
| function | `_ens_tal` | `(value)` | ``1.0`` og ``1`` er samme tal: JavaScript sender det første som ``1``. | [src](../../../core/services/flade_deferred_turn.py#L317) |
| function | `_kanonisk` | `(value)` | — | [src](../../../core/services/flade_deferred_turn.py#L328) |
| function | `handlings_noegle` | `(source_message_id, node_id)` | Idempotensnøgle for én erklæret node i én besked (uden revision). | [src](../../../core/services/flade_deferred_turn.py#L332) |
| function | `gammel_handlings_noegle` | `(source_message_id, tool, arguments)` | Nøgleformatet fra før nodeidentiteten, delt af alle noder med samme kald. | [src](../../../core/services/flade_deferred_turn.py#L345) |

## `core/services/flade_delivery_projection.py`
_Leveranceprojektion mellem modelrunder (P2, 23/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | Kill-switch har ALTID højeste prioritet; ellers env; ellers runtime-state. | [src](../../../core/services/flade_delivery_projection.py#L84) |
| function | `_rens` | `(tekst, maks)` | Én linje, uden kontroltegn, højst ``maks`` tegn. | [src](../../../core/services/flade_delivery_projection.py#L113) |
| function | `_raa_blokke` | `(turn)` | De rå tekstblokke fra content-projektionen. Tom liste uden protokollen. | [src](../../../core/services/flade_delivery_projection.py#L122) |
| function | `_blokke` | `(raa)` | De udsendte tekstblokke, kompakte. | [src](../../../core/services/flade_delivery_projection.py#L131) |
| function | `_fence_meta` | `(tekst)` | Type og titel pr. ``jarvis-ui``-fence i blokteksten, i rækkefølge. | [src](../../../core/services/flade_delivery_projection.py#L148) |
| function | `_bindinger` | `(turn, raa)` | surface_id → autoritativ binding: revision, blok, rækkefølge, type/titel. | [src](../../../core/services/flade_delivery_projection.py#L168) |
| function | `_flader` | `(turn, run, raa=…)` | Frigivne flader med autoritativ revision, relationer og faktisk ACK-status. | [src](../../../core/services/flade_delivery_projection.py#L217) |
| function | `_begræns` | `(entries, prioritet, maks)` | Vælg højst ``maks`` poster (vigtigst først) og returnér dem i kildens orden. | [src](../../../core/services/flade_delivery_projection.py#L264) |
| function | `byg` | `(turn, run=…, *, round_index=…)` | Den kompakte projektion af turens hidtidige leverance. Kaster aldrig. | [src](../../../core/services/flade_delivery_projection.py#L272) |
| function | `_flade_tekst` | `(f)` | — | [src](../../../core/services/flade_delivery_projection.py#L309) |
| function | `render_text` | `(proj)` | Kompakt tekstform til modellen, altid ≤ ``_MAX_TEGN``. Tom når intet er leveret. | [src](../../../core/services/flade_delivery_projection.py#L334) |
| function | `opdater_hale` | `(tur_hale, turn, run=…, *, round_index=…)` | Byg projektionen og læg den på turens hale som vedvarende RAADGIVNING. | [src](../../../core/services/flade_delivery_projection.py#L399) |

## `core/services/flade_guard_incidents.py`
_Incident registration for UI guard changes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_registrér` | `(aendringer, *, run_id)` | — | [src](../../../core/services/flade_guard_incidents.py#L9) |

## `core/services/flade_html_authority.py`
_Conservative native-surface policy for unavailable executable HTML._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `contains_dynamic_type` | `(value)` | Kun type-udtryk med skabelon-placeholdere (`{kind}`) — ikke `html`. | [src](../../../core/services/flade_html_authority.py#L8) |
| function | `contains_html_or_dynamic_type` | `(value)` | — | [src](../../../core/services/flade_html_authority.py#L35) |

## `core/services/flade_korrektion.py`
_Ret en ødelagt ``jarvis-ui``-blok FØR svaret vises — ikke efter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_mekanisk_reparation` | `(tekst)` | Ret det der kan rettes uden at spørge en model. | [src](../../../core/services/flade_korrektion.py#L72) |
| function | `_blok_vinduer` | `(tekst)` | Uddrag af teksten omkring hver ``jarvis-ui``-blok. | [src](../../../core/services/flade_korrektion.py#L110) |
| function | `korriger_flader` | `(tekst, fejl, *, stream_followup, provider, model, base_messages, run_id=…, session_id=…, skema=…)` | Bed modellen rette defekte ``jarvis-ui``-blokke. Returnerer ny tekst. | [src](../../../core/services/flade_korrektion.py#L129) |

## `core/services/flade_late_followup.py`
_Conservative atomic persistence for a scoped late render failure._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_projected_facts` | `(scope, wanted, producer_run)` | Find one exact, scoped persisted fence; no caller-provided facts. | [src](../../../core/services/flade_late_followup.py#L26) |
| function | `deliver` | `(authorization, scope, connection, ticket)` | Commit once or reject; caller must arrange an authorized visible delivery. | [src](../../../core/services/flade_late_followup.py#L102) |

## `core/services/flade_late_positive.py`
_Sen POSITIV render-kvittering efter runtime-terminal (Q, 24/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record` | `(authorization, scope, connection, ticket, outcome)` | ``accepted`` | ``duplicate`` | ``rejected``. Fejler altid lukket. | [src](../../../core/services/flade_late_positive.py#L34) |

## `core/services/flade_late_tickets.py`
_Bounded durable evidence for an offered surface after a normal terminal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AuthorityStamp` | `` | — | [src](../../../core/services/flade_late_tickets.py#L26) |
| function | `_connect` | `()` | — | [src](../../../core/services/flade_late_tickets.py#L31) |
| function | `initialize` | `()` | Install the bounded store and automatic session/account deletion hooks. | [src](../../../core/services/flade_late_tickets.py#L36) |
| function | `_nonce_hash` | `(value)` | — | [src](../../../core/services/flade_late_tickets.py#L86) |
| function | `surface_tag` | `(scope, surface_hash, *, producer_run=…)` | Domain-separated scoped MAC; auth-secret rotation invalidates old tags. | [src](../../../core/services/flade_late_tickets.py#L92) |
| function | `capture_generation` | `(scope)` | Capture the currently active canonical owner and session generation. | [src](../../../core/services/flade_late_tickets.py#L108) |
| function | `issue` | `(scope, connection, ticket, surface_hash, *, producer_run=…, expected_generation=…)` | Record an existing trusted offer; capacity or uncertainty fails closed. | [src](../../../core/services/flade_late_tickets.py#L126) |
| function | `finish` | `(scope, connection, *, terminal)` | Commit evidence only after normal delivery; disconnect drops it. | [src](../../../core/services/flade_late_tickets.py#L171) |
| function | `lookup_evidence_locked` | `(conn, scope, connection, ticket, *, now)` | Read exact terminal evidence; acceptance must hold a write lock. | [src](../../../core/services/flade_late_tickets.py#L201) |
| function | `active_offer_authorized_locked` | `(conn, scope, connection, ticket, *, now)` | Revalidate the issued offer and its captured session authority under lock. | [src](../../../core/services/flade_late_tickets.py#L225) |
| function | `lookup_locked` | `(conn, scope, connection, ticket, *, now)` | — | [src](../../../core/services/flade_late_tickets.py#L247) |
| function | `_prune_locked` | `(conn, now)` | — | [src](../../../core/services/flade_late_tickets.py#L252) |
| function | `prune_expired` | `()` | Remove expired records; safe before first initialization. | [src](../../../core/services/flade_late_tickets.py#L261) |
| function | `mark_active_failure` | `(scope, surfaces)` | Skriv `failure_context` (via='aktiv') paa tickets for flader hvis render_failed blev observeret i den AKTIVE tur og forblev uafklaret. | [src](../../../core/services/flade_late_tickets.py#L270) |

## `core/services/flade_layout.py`
_Optional box layout contract shared by the existing guard and native renderer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `layout_error` | `(data)` | — | [src](../../../core/services/flade_layout.py#L2) |
| function | `strict_descendants` | `(data, depth, diagnose)` | Explicit layouts must not hide rejected descendants inside legacy containers. | [src](../../../core/services/flade_layout.py#L21) |

## `core/services/flade_llm_probe.py`
_Live LLM-probe for acceptscenarie 82 (adoption negative controls)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_post` | `(model, user, base=…)` | — | [src](../../../core/services/flade_llm_probe.py#L52) |
| function | `_parse` | `(txt)` | — | [src](../../../core/services/flade_llm_probe.py#L64) |
| function | `klassificer` | `(model, holdout=…, batch=…, call=…)` | Returnerer ({id: svar}, antal_modelkald). Modellen ser kun id + tekst. | [src](../../../core/services/flade_llm_probe.py#L78) |
| function | `_int` | `(v)` | — | [src](../../../core/services/flade_llm_probe.py#L95) |
| function | `maal` | `(svar, holdout=…)` | Score direkte + pipeline. Manglende svar tæller som fejl (ikke udeladt). | [src](../../../core/services/flade_llm_probe.py#L102) |

## `core/services/flade_log_reader.py`
_Read the current and previous bounded JSONL telemetry files._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `log_lines` | `(path, *, on_error=…, on_absent=…)` | Read a stable pair of file identities, retrying concurrent rotations. | [src](../../../core/services/flade_log_reader.py#L13) |

## `core/services/flade_map.py`
_Validate declared provider geometry without contacting an external service._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `route_data_error` | `(data)` | — | [src](../../../core/services/flade_map.py#L5) |

## `core/services/flade_media.py`
_Bounded learning media validation on the existing native surface path._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `consent_gated_map_source` | `(src)` | — | [src](../../../core/services/flade_media.py#L5) |
| function | `validate_flashcard` | `(data)` | — | [src](../../../core/services/flade_media.py#L17) |

## `core/services/flade_negativ_kontrol.py`
_Negativ kontrol og holdout for flade-valget (acceptscenarie 82, 18/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Prompt` | `` | — | [src](../../../core/services/flade_negativ_kontrol.py#L27) |
| function | `_p` | `(id_, klasse, tekst, opgave, antal, akser, ja)` | — | [src](../../../core/services/flade_negativ_kontrol.py#L37) |
| function | `produktions_valg` | `(p)` | Samme beslutningsvej som ``vaelg_flade``: kommer der en flade/et værktøj? | [src](../../../core/services/flade_negativ_kontrol.py#L117) |
| function | `evaluer` | `(valg=…, holdout=…)` | Mål selektionspræcision og unødvendige visuelle svar. Ingen adoptionstal. | [src](../../../core/services/flade_negativ_kontrol.py#L131) |

## `core/services/flade_projektion.py`
_Read-only operatør-/headless-projektion af flade-telemetrien._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikkert` | `(navn, fn, *args)` | — | [src](../../../core/services/flade_projektion.py#L14) |
| function | `projektion` | `(dage=…)` | — | [src](../../../core/services/flade_projektion.py#L21) |

## `core/services/flade_release_trace.py`
_Første brudte invariant i release-kæden — målt LIVE pr. delta og pr. run (24/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_selvsikker` | `(fallback)` | Måling i streamens varme sti må aldrig kunne vælte et svar: enhver undtagelse bliver ``fallback``. | [src](../../../core/services/flade_release_trace.py#L36) |
| function | `kandidat` | `(kilde, payload)` | Er dette delta en mulig flade-leverance? (fence-markør eller gate-metadata). | [src](../../../core/services/flade_release_trace.py#L51) |
| function | `foerste_brudte` | `(*, flag, kilde, payload, marker_clean, emitted, bind_grund, mapped)` | Navnet på den første brudte invariant i kæden for ét kandidat-delta (se modulets docstring). Ren funktion; kaster aldrig. | [src](../../../core/services/flade_release_trace.py#L57) |
| function | `noter_kandidat` | `(*, run, producer_run=…, stadie, delta, **detalje)` | Journal + Centralen (samme observe-kanal som `flade_ack_stream._note_render_ack`). Self-safe. | [src](../../../core/services/flade_release_trace.py#L80) |
| function | `taell_delta` | `(run)` | Delta-indeks pr. run (1-baseret). Kaldes for HVERT tekst-delta, så indekset kan sammenholdes med kandidat-deltaer. | [src](../../../core/services/flade_release_trace.py#L97) |
| function | `afslut` | `(run)` | Opsummering ved run-slut: kandidater, om en release blev udsendt, og den første brudte invariant. Kun for runs med kandidater. | [src](../../../core/services/flade_release_trace.py#L105) |
| function | `_observe` | `(run, event, grund, **detalje)` | — | [src](../../../core/services/flade_release_trace.py#L117) |
| function | `noter_gate_ud` | `(run, text, surfaces, degradations)` | Hvad gaten FAKTISK afgav for et tekststykke (kun når stykket bærer markøren eller gaten afgav noget): ``surfaces``/``degradations`` pr. kald. | [src](../../../core/services/flade_release_trace.py#L129) |
| function | `noter_fjernet` | `(run, sted, *, pending_foer, pending_efter, dele, uaendret, detalje=…)` | Et nedstrøms lag fjernede ``flade_release`` fra et delta (proveniens kan ikke bevares). ``sted`` = lifecycle | wire. | [src](../../../core/services/flade_release_trace.py#L139) |

## `core/services/flade_render_ack_state.py`
_Bounded, process-local state for the default-off client render pilot._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_read_flag` | `()` | — | [src](../../../core/services/flade_render_ack_state.py#L22) |
| function | `enabled` | `()` | Offer ACK only when login can issue the generation claim ACK requires. | [src](../../../core/services/flade_render_ack_state.py#L31) |
| function | `_identifier` | `(value)` | — | [src](../../../core/services/flade_render_ack_state.py#L45) |
| function | `canonical_principal` | `(raw)` | Kanonisk ``users.user_id`` for et eksternt identitetstoken (fx Discord-id). | [src](../../../core/services/flade_render_ack_state.py#L51) |
| class | `RunScope` | `` | — | [src](../../../core/services/flade_render_ack_state.py#L72) |
| method | `RunScope.__post_init__` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L78) |
| class | `Ticket` | `` | — | [src](../../../core/services/flade_render_ack_state.py#L84) |
| class | `CapacityExceeded` | `` | A per-run memory bound would be exceeded. | [src](../../../core/services/flade_render_ack_state.py#L90) |
| class | `RenderAckRun` | `` | Run-owned evidence; closing a run permanently rejects further reports. | [src](../../../core/services/flade_render_ack_state.py#L94) |
| method | `RenderAckRun.__init__` | `(self, scope, *, enabled, clock=…, max_surfaces=…, max_connections=…)` | — | [src](../../../core/services/flade_render_ack_state.py#L101) |
| method | `RenderAckRun.create_surface` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L116) |
| method | `RenderAckRun.bind_surface` | `(self, surface_id, revision)` | Bind a server-verified release, never an id from a client report. | [src](../../../core/services/flade_render_ack_state.py#L126) |
| method | `RenderAckRun.revise` | `(self, surface_id)` | — | [src](../../../core/services/flade_render_ack_state.py#L144) |
| method | `RenderAckRun.offer` | `(self, surface_id, connection_id, *, deadline_seconds)` | — | [src](../../../core/services/flade_render_ack_state.py#L153) |
| method | `RenderAckRun._find` | `(self, scope, connection_id, ticket)` | — | [src](../../../core/services/flade_render_ack_state.py#L176) |
| method | `RenderAckRun.record` | `(self, scope, connection_id, ticket, outcome, *, defer_failure=…, before_publish=…)` | — | [src](../../../core/services/flade_render_ack_state.py#L191) |
| method | `RenderAckRun.status` | `(self, scope, connection_id, ticket)` | Return closed for an authenticated ticket once terminal; no reopening. | [src](../../../core/services/flade_render_ack_state.py#L218) |
| method | `RenderAckRun.failed_offer` | `(self, scope, connection_id, surface_ids)` | Read explicit failure evidence WITHOUT consuming it. | [src](../../../core/services/flade_render_ack_state.py#L230) |
| method | `RenderAckRun.confirmed_offer` | `(self, scope, connection_id, surface_ids)` | Read explicit positive render evidence WITHOUT consuming anything. | [src](../../../core/services/flade_render_ack_state.py#L252) |
| method | `RenderAckRun.observed_outcomes` | `(self, scope, connection_id, surface_ids)` | Per-flade udfald uden at forbruge noget. Kun eksplicit klient-evidens. | [src](../../../core/services/flade_render_ack_state.py#L272) |
| method | `RenderAckRun.failed_surface` | `(self, scope, connection_id, surface_ids)` | Evidence only for a live connection and producer-owned identities. | [src](../../../core/services/flade_render_ack_state.py#L288) |
| method | `RenderAckRun.close` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L293) |
| method | `RenderAckRun.disconnect` | `(self, connection_id)` | Revoke a known connection without allowing its identity to be reused. | [src](../../../core/services/flade_render_ack_state.py#L297) |

## `core/services/flade_render_login.py`
_Opt one account generation into render ACK on its next verified Google login._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `selection` | `()` | Read fresh, strict selection. Missing or invalid data disables the pilot. | [src](../../../core/services/flade_render_login.py#L17) |
| function | `same_account` | `(uid, external)` | An external workspace identity needs both directions, without a cache. | [src](../../../core/services/flade_render_login.py#L45) |
| function | `google_subject` | `(email, linked, role)` | Only the verified Google callback can request a new generation claim. | [src](../../../core/services/flade_render_login.py#L52) |
| function | `verified_render_account` | `(claims)` | Revalidate a reserved, render-only claim after normal bearer verification. | [src](../../../core/services/flade_render_login.py#L76) |
| function | `render_generation` | `(claims, principal)` | Only for ACK handlers. All ordinary token consumers keep the original sub. | [src](../../../core/services/flade_render_login.py#L111) |
| function | `request_matches` | `(request, uid, bound_user)` | Keep the original request/workspace equality and reject legacy offers. | [src](../../../core/services/flade_render_login.py#L119) |

## `core/services/flade_repair.py`
_Bounded flade-repair for Chat Mode (side-41673c3b7e)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tabel_flade` | `(text)` | — | [src](../../../core/services/flade_repair.py#L34) |
| function | `_stats_flade` | `(text)` | — | [src](../../../core/services/flade_repair.py#L60) |
| function | `reparer_flade` | `(text, *, scope=…)` | Returnér ``text`` + højst én flade-blok, ellers ``text`` uændret. | [src](../../../core/services/flade_repair.py#L75) |

## `core/services/flade_revision.py`
_G5 lag 1: durable flade-revisioner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RevisionFejl` | `` | Ugyldig revision — afvises før den når disken. | [src](../../../core/services/flade_revision.py#L72) |
| class | `RevisionKonflikt` | `` | Klientens forventede grundlag er ikke længere det nyeste. | [src](../../../core/services/flade_revision.py#L76) |
| class | `RevisionUtilgaengelig` | `` | The authoritative history could not be safely read or written. | [src](../../../core/services/flade_revision.py#L85) |
| class | `FladeRevision` | `` | Én nummereret tilstand af en flade, med sin oprindelse. | [src](../../../core/services/flade_revision.py#L90) |
| method | `FladeRevision.til_json` | `(self)` | — | [src](../../../core/services/flade_revision.py#L107) |
| method | `FladeRevision.fra_json` | `(cls, flade_id, typ, raa)` | — | [src](../../../core/services/flade_revision.py#L122) |
| function | `flade_identitet` | `(typ, binds, *, session_id, besked_id, instans=…)` | Stabil, host-genereret identitet for én konkret flade-instans. | [src](../../../core/services/flade_revision.py#L140) |
| function | `_valider_state` | `(state)` | — | [src](../../../core/services/flade_revision.py#L192) |
| function | `_valider_spec` | `(spec)` | Et helt flade-snapshot, eller ``None`` når formen ikke er ændret. | [src](../../../core/services/flade_revision.py#L226) |
| function | `_historik` | `(post)` | Reject damaged nested history rather than silently deleting or hiding it. | [src](../../../core/services/flade_revision.py#L265) |
| function | `_alle` | `(flade_id, *, owner, workspace)` | — | [src](../../../core/services/flade_revision.py#L287) |
| function | `gem_revision` | `(typ, state, *, owner, workspace, mandate, session_id, besked_id, instans=…, expected_base_revision=…, spec=…)` | Gem en ny revision af fladens state. Returnerer den gemte revision. | [src](../../../core/services/flade_revision.py#L309) |
| function | `hent_seneste` | `(flade_id, *, owner, workspace)` | Nyeste revision for denne ejer/workspace, eller ``None``. | [src](../../../core/services/flade_revision.py#L410) |
| function | `hent_revision` | `(flade_id, revision, *, owner, workspace)` | En bestemt revision — historikken kan læses tilbage, ikke kun seneste. | [src](../../../core/services/flade_revision.py#L418) |
| function | `liste_revisioner` | `(flade_id, *, owner, workspace, limit=…)` | Revisioner nyeste først, højst ``limit``. | [src](../../../core/services/flade_revision.py#L428) |

## `core/services/flade_revision_authority.py`
_Revision scope pilot: verify the current principal and assistant source._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | — | [src](../../../core/services/flade_revision_authority.py#L12) |
| function | `require_source` | `(session_id, message_id, workspace, owner)` | Require current verified principal, stamped session and assistant message. | [src](../../../core/services/flade_revision_authority.py#L28) |

## `core/services/flade_revision_db.py`
_Pilot revisions tied to a persisted assistant surface and live DB authority._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_unavailable` | `()` | — | [src](../../../core/services/flade_revision_db.py#L20) |
| function | `_source` | `(conn, session_id, message_id, owner, workspace)` | — | [src](../../../core/services/flade_revision_db.py#L26) |
| function | `_surface` | `(source, session_id, typ, instans)` | — | [src](../../../core/services/flade_revision_db.py#L39) |
| function | `_schema` | `(conn)` | — | [src](../../../core/services/flade_revision_db.py#L80) |
| function | `_authorized` | `(owner, workspace, session_id, message_id, typ, instans)` | — | [src](../../../core/services/flade_revision_db.py#L96) |
| function | `_history` | `(conn, scope, digest, key, typ)` | — | [src](../../../core/services/flade_revision_db.py#L132) |
| function | `read` | `(typ, flade_id, *, owner, workspace, session_id, message_id, instans)` | — | [src](../../../core/services/flade_revision_db.py#L162) |
| function | `save` | `(typ, flade_id, state, *, owner, workspace, session_id, message_id, instans, expected_base_revision, spec)` | — | [src](../../../core/services/flade_revision_db.py#L172) |

## `core/services/flade_runde_repair.py`
_Ét afgrænset reparationskald for flader degraderet i den agentiske gren._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_vaelg` | `(poster)` | De poster der har en hel blok og kan være i ét kald uden at blive klippet. | [src](../../../core/services/flade_runde_repair.py#L32) |
| function | `_flade_data` | `(blok)` | Parse one fenced surface without normalising or inventing values. | [src](../../../core/services/flade_runde_repair.py#L46) |
| function | `_bevarer_data` | `(original, rettet)` | Accept only structural repair; every original path and value stays put. | [src](../../../core/services/flade_runde_repair.py#L59) |
| function | `_deterministisk_reparation` | `(blok, run_id)` | Add only an unambiguous missing discriminator; never synthesize data. | [src](../../../core/services/flade_runde_repair.py#L82) |
| function | `_certificér` | `(tekst, originaler, run_id)` | Fresh fail-closed validation plus exact source-data conservation. | [src](../../../core/services/flade_runde_repair.py#L103) |
| function | `_indsaet` | `(tekst, bindinger, erstatninger, blok_id=…)` | Sæt hver reparation ind på den markør dens ``surface_id`` er bundet til. | [src](../../../core/services/flade_runde_repair.py#L118) |
| function | `_bundne` | `(bindinger)` | — | [src](../../../core/services/flade_runde_repair.py#L153) |
| function | `reparer_degraderede` | `(run, *, turn, controller, base_messages, provider, model)` | Reparér turens degraderede flader på stedet. Yielder SSE-frames; fail-open. | [src](../../../core/services/flade_runde_repair.py#L157) |

## `core/services/flade_semantic_fallback.py`
_Conservative, bounded textual projection of selected native surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_unique_object` | `(pairs)` | — | [src](../../../core/services/flade_semantic_fallback.py#L13) |
| function | `_text` | `(value, *, optional=…, limit=…)` | — | [src](../../../core/services/flade_semantic_fallback.py#L22) |
| function | `semantic_fallback` | `(fence, *, _depth=…)` | Return exact facts from a small recognized surface, else an empty string. | [src](../../../core/services/flade_semantic_fallback.py#L35) |
| function | `fence_meta` | `(fence)` | Fladens type og (hvis sikker) titel til metadata — aldrig til visning af indhold. Tom dict ved enhver tvivl (samme parser som ``semantic_fallback``). | [src](../../../core/services/flade_semantic_fallback.py#L325) |

## `core/services/flade_sene_kvitteringer.py`
_Sene klient-kvitteringer som kontekst for EFTERFØLGENDE ture (Q, 24/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `notice` | `(scope, *, aktuelt_run=…)` | Kompakt tekst, eller '' når der intet er. | [src](../../../core/services/flade_sene_kvitteringer.py#L24) |
| function | `opdater_hale` | `(tur_hale, run)` | Læg/fjern noten på turens hale (én vedvarende blok der opdateres, aldrig ophobes). | [src](../../../core/services/flade_sene_kvitteringer.py#L53) |

## `core/services/flade_server_taeller.py`
_Server-side tæller for degraderede ``jarvis-ui``-flader._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_i_dag` | `()` | — | [src](../../../core/services/flade_server_taeller.py#L66) |
| function | `_tael_i_dag` | `()` | Tæl dagens linjer bagfra — filen er kronologisk, så de ligger i halen. | [src](../../../core/services/flade_server_taeller.py#L70) |
| function | `_rotér_hvis_stor` | `()` | Rotér en fyldt fil væk — kun hvis dens sidste linje er fra i går. | [src](../../../core/services/flade_server_taeller.py#L106) |
| function | `noter` | `(udfald, *, fejl=…, run_id=…, blok=…)` | Gem kun kategorier; indhold, fejltekst og id kan indeholde private data. | [src](../../../core/services/flade_server_taeller.py#L124) |
| function | `noter_fra_guard` | `(*, foer, efter, aendringer, run_id=…)` | Omsæt guardens ændringsliste til tællerlinjer. | [src](../../../core/services/flade_server_taeller.py#L149) |
| function | `taelling` | `(dage=…)` | Aggregér de seneste ``dage`` dage: pr. dag og pr. udfald, plus top-fejl. | [src](../../../core/services/flade_server_taeller.py#L184) |
| function | `daekning` | `(dage=…)` | Andelen af Jarvis' svar der bærer en ``jarvis-ui``-flade. | [src](../../../core/services/flade_server_taeller.py#L239) |

## `core/services/flade_shared.py`
_Optional composition bindings, validated by the authoritative UI guard._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_finite` | `(value)` | — | [src](../../../core/services/flade_shared.py#L11) |
| function | `_name` | `(value)` | — | [src](../../../core/services/flade_shared.py#L15) |
| function | `_number` | `(expr, values)` | — | [src](../../../core/services/flade_shared.py#L19) |
| function | `shared_error` | `(data)` | — | [src](../../../core/services/flade_shared.py#L30) |
| function | `_validate` | `(data)` | — | [src](../../../core/services/flade_shared.py#L40) |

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
| method | `FladeReleaseGate._noter_fejl` | `(self, blok)` | — | [src](../../../core/services/flade_stream_gate.py#L850) |
| method | `FladeReleaseGate._frigiv_certified` | `(self, blok)` | Preserve legacy output while failing closed on uncertain validation. | [src](../../../core/services/flade_stream_gate.py#L863) |
| method | `FladeReleaseGate._noter_gate_fejl` | `(self)` | Tæl en gate-fejl (guarden kastede) uden at røre fejlsinken eller leveringen. | [src](../../../core/services/flade_stream_gate.py#L896) |
| method | `FladeReleaseGate._degrader` | `(self, *, rapportér=…)` | — | [src](../../../core/services/flade_stream_gate.py#L904) |

## `core/services/flade_surface_provenance.py`
_Bounded process-local proof from producer gate to exact public v2 release._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SurfaceProvenance` | `` | — | [src](../../../core/services/flade_surface_provenance.py#L18) |
| method | `SurfaceProvenance.__init__` | `(self, *, clock=…, capacity=…, ttl=…)` | — | [src](../../../core/services/flade_surface_provenance.py#L19) |
| method | `SurfaceProvenance._prune` | `(self)` | — | [src](../../../core/services/flade_surface_provenance.py#L29) |
| method | `SurfaceProvenance.remember` | `(self, run, surface, text)` | — | [src](../../../core/services/flade_surface_provenance.py#L39) |
| method | `SurfaceProvenance.bind` | `(self, producer_run, wire_run, source, raw, mapped)` | — | [src](../../../core/services/flade_surface_provenance.py#L58) |
| method | `SurfaceProvenance.verify` | `(self, wire_run, surfaces)` | — | [src](../../../core/services/flade_surface_provenance.py#L97) |
| method | `SurfaceProvenance.verified_digest` | `(self, wire_run, surface, *, producer_run=…)` | Return the digest for exact coordinates and, if supplied, producer. | [src](../../../core/services/flade_surface_provenance.py#L117) |
| method | `SurfaceProvenance.locate` | `(self, wire_run, surface_id, revision)` | Resolve one already-bound identity to its exact public coordinates. | [src](../../../core/services/flade_surface_provenance.py#L136) |
| method | `SurfaceProvenance.public_identities` | `(self, wire_run)` | Return only previously bound identities for an authorized run. | [src](../../../core/services/flade_surface_provenance.py#L150) |
| method | `SurfaceProvenance.verify_stream` | `(self, wire_run, surfaces, capability)` | — | [src](../../../core/services/flade_surface_provenance.py#L160) |

