# `core.services.16` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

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
| function | `enabled` | `()` | The pilot is off unless explicitly enabled; read errors fail closed. | [src](../../../core/services/flade_render_ack_state.py#L31) |
| function | `_identifier` | `(value)` | — | [src](../../../core/services/flade_render_ack_state.py#L40) |
| function | `canonical_principal` | `(raw)` | Kanonisk ``users.user_id`` for et eksternt identitetstoken (fx Discord-id). | [src](../../../core/services/flade_render_ack_state.py#L46) |
| class | `RunScope` | `` | — | [src](../../../core/services/flade_render_ack_state.py#L67) |
| method | `RunScope.__post_init__` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L73) |
| class | `Ticket` | `` | — | [src](../../../core/services/flade_render_ack_state.py#L79) |
| class | `CapacityExceeded` | `` | A per-run memory bound would be exceeded. | [src](../../../core/services/flade_render_ack_state.py#L85) |
| class | `RenderAckRun` | `` | Run-owned evidence; closing a run permanently rejects further reports. | [src](../../../core/services/flade_render_ack_state.py#L89) |
| method | `RenderAckRun.__init__` | `(self, scope, *, enabled, clock=…, max_surfaces=…, max_connections=…)` | — | [src](../../../core/services/flade_render_ack_state.py#L96) |
| method | `RenderAckRun.create_surface` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L111) |
| method | `RenderAckRun.bind_surface` | `(self, surface_id, revision)` | Bind a server-verified release, never an id from a client report. | [src](../../../core/services/flade_render_ack_state.py#L121) |
| method | `RenderAckRun.revise` | `(self, surface_id)` | — | [src](../../../core/services/flade_render_ack_state.py#L139) |
| method | `RenderAckRun.offer` | `(self, surface_id, connection_id, *, deadline_seconds)` | — | [src](../../../core/services/flade_render_ack_state.py#L148) |
| method | `RenderAckRun._find` | `(self, scope, connection_id, ticket)` | — | [src](../../../core/services/flade_render_ack_state.py#L171) |
| method | `RenderAckRun.record` | `(self, scope, connection_id, ticket, outcome, *, defer_failure=…, before_publish=…)` | — | [src](../../../core/services/flade_render_ack_state.py#L186) |
| method | `RenderAckRun.status` | `(self, scope, connection_id, ticket)` | Return closed for an authenticated ticket once terminal; no reopening. | [src](../../../core/services/flade_render_ack_state.py#L213) |
| method | `RenderAckRun.failed_offer` | `(self, scope, connection_id, surface_ids)` | Read explicit failure evidence WITHOUT consuming it. | [src](../../../core/services/flade_render_ack_state.py#L225) |
| method | `RenderAckRun.confirmed_offer` | `(self, scope, connection_id, surface_ids)` | Read explicit positive render evidence WITHOUT consuming anything. | [src](../../../core/services/flade_render_ack_state.py#L247) |
| method | `RenderAckRun.observed_outcomes` | `(self, scope, connection_id, surface_ids)` | Per-flade udfald uden at forbruge noget. Kun eksplicit klient-evidens. | [src](../../../core/services/flade_render_ack_state.py#L267) |
| method | `RenderAckRun.failed_surface` | `(self, scope, connection_id, surface_ids)` | Evidence only for a live connection and producer-owned identities. | [src](../../../core/services/flade_render_ack_state.py#L283) |
| method | `RenderAckRun.close` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L288) |
| method | `RenderAckRun.disconnect` | `(self, connection_id)` | Revoke a known connection without allowing its identity to be reused. | [src](../../../core/services/flade_render_ack_state.py#L292) |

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

## `core/services/flade_surface_release_binding.py`
_One authority for binding producer surface identity to public wire placement._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `remember_release` | `(producer_run, source, raw, *, registry=…)` | Remember exact producer spans before any projection can bind them. | [src](../../../core/services/flade_surface_release_binding.py#L8) |
| function | `bind_release` | `(producer_run, wire_run, source, raw, *, block_index, start, text, registry=…)` | Map and bind a gate-issued identity; return nothing on uncertain proof. | [src](../../../core/services/flade_surface_release_binding.py#L25) |
| function | `bind_release_med_aarsag` | `(producer_run, wire_run, source, raw, *, block_index, start, text, registry=…)` | Som ``bind_release``, men siger HVILKET trin der afviste: ``''`` (ok), ``mapping_tom`` eller ``provenance_bind_afvist``. | [src](../../../core/services/flade_surface_release_binding.py#L41) |
| function | `correction_target` | `(wire_run, surface_id, revision, *, registry=…)` | Resolve correction placement only through the provenance registry. | [src](../../../core/services/flade_surface_release_binding.py#L65) |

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

## `core/services/flade_ui_kill_switch.py`
_Samlet master kill-switch for Intelligent UI-feature-piloter (acceptrække 85)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `parse_value` | `(value, *, strict=…)` | Fortolk en dekodet kill-switch-værdi. | [src](../../../core/services/flade_ui_kill_switch.py#L39) |
| function | `parse_row` | `(row, *, strict=…)` | Fortolk en rå SQL-række ``(value_json,)`` fra ``runtime_state_kv``. | [src](../../../core/services/flade_ui_kill_switch.py#L70) |
| function | `_read_row` | `(conn=…)` | — | [src](../../../core/services/flade_ui_kill_switch.py#L83) |
| function | `is_active` | `(conn=…)` | Returnér True når master kill-switchen er aktiv (eller ulæselig/ugyldig). | [src](../../../core/services/flade_ui_kill_switch.py#L98) |
| function | `is_active_strict` | `(conn=…)` | Som ``is_active``, men kaster ved korrupt værdi eller læsefejl. | [src](../../../core/services/flade_ui_kill_switch.py#L110) |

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

