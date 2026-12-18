# `core.services.22` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/nexus_attention.py`
_Broen mellem en indgående Nexus-besked og Jarvis' opmærksomhed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `importance_for` | `(priority)` | Indbakkens `importance` for en Nexus-prioritet — den gamle kontrakt. | [src](../../../core/services/nexus_attention.py#L112) |
| function | `er_til_jarvis` | `(record)` | Er Jarvis modtager — direkte ELLER som medlem af et rum beskeden gik til? | [src](../../../core/services/nexus_attention.py#L131) |
| function | `ulaeste_til_jarvis` | `(data, *, siden=…)` | Beskeder til Jarvis som han endnu ikke har læst, nyeste først. | [src](../../../core/services/nexus_attention.py#L149) |
| function | `er_opmaerksomhedskraevende` | `(record)` | Fortjener denne besked at vække et run når intet kører? | [src](../../../core/services/nexus_attention.py#L172) |
| function | `beskrivelse_for` | `(record, *, maks=…)` | Én linje der bærer afsender, type, prioritet og samtalerelation. | [src](../../../core/services/nexus_attention.py#L196) |
| function | `maa_vaekke` | `(kilde_id)` | Skal en nexus-inbox-post med dette `kilde_id` kunne vække? | [src](../../../core/services/nexus_attention.py#L230) |
| function | `noter_laest` | `(kilde_id)` | Skriv læsekvittering for en nexus-besked — uden om mandat-laget. | [src](../../../core/services/nexus_attention.py#L253) |
| function | `noter_behandlet` | `(kilde_id, *, bevis=…, response_ref=…)` | Sæt den TERMINALE behandlings-tilstand for en nexus-besked. | [src](../../../core/services/nexus_attention.py#L324) |
| function | `_saet_behandlet` | `(record, bevis, *, response_ref=…)` | Sæt felterne der udgør den terminale tilstand (inkl. valgfri `response_ref`). Mutér, gem ikke. | [src](../../../core/services/nexus_attention.py#L367) |
| function | `_publicer_behandlet` | `(kid, bevis, *, response_ref=…)` | Udgiv kvitteringen. En fejlet udgivelse må ikke vælte bogføringen. | [src](../../../core/services/nexus_attention.py#L383) |
| function | `_valider_batch_input` | `(kilde_ids, response_ref)` | Validér rå input til `noter_behandlet_batch` før låsen tages. | [src](../../../core/services/nexus_attention.py#L408) |
| function | `noter_behandlet_batch` | `(kilde_ids, *, response_ref, bevis=…, torr_koersel=…)` | Markér N Nexus-beskeder til Jarvis som `processed` med en fælles `response_ref` — atomisk. | [src](../../../core/services/nexus_attention.py#L476) |
| function | `luk_ved_jarvis_svar` | `(post_id, svar_id)` | Kvittér posten Jarvis lige har besvaret med `reply_to`. | [src](../../../core/services/nexus_attention.py#L592) |
| function | `_forpligtelsesfrie_kandidater` | `(data)` | De poster der er min, venter, og hvis type ikke åbner noget. | [src](../../../core/services/nexus_attention.py#L616) |
| function | `_haandterede_kandidater` | `(data, haandterede)` | Poster et run har BEVIST at have behandlet: mine, `pending`, bevis ikke tomt. | [src](../../../core/services/nexus_attention.py#L637) |
| function | `afslut_forpligtelsesfrie` | `(*, torr_koersel=…, haandterede=…)` | Luk de nexus-poster der per definition ikke kræver handling. | [src](../../../core/services/nexus_attention.py#L654) |

## `core/services/nexus_brain_readonly.py`
_Read-only low-level primitives for Nexus brain and canonical identity reads._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `new_trace_id` | `()` | — | [src](../../../core/services/nexus_brain_readonly.py#L67) |
| function | `utc_now_iso` | `()` | — | [src](../../../core/services/nexus_brain_readonly.py#L71) |
| function | `_safe_principal_label` | `(mandate)` | — | [src](../../../core/services/nexus_brain_readonly.py#L75) |
| function | `emit_audit` | `(event_name, *, mandate, operation, status, code, trace_id, result_count=…, visibility_scope=…, redacted=…)` | Publish a strictly content-free access audit event on the event bus. | [src](../../../core/services/nexus_brain_readonly.py#L83) |
| function | `require_principal` | `(mandate, capability, *, event_name, operation, trace_id, visibility_scope)` | Defence-in-depth principal + mandate + capability verification. | [src](../../../core/services/nexus_brain_readonly.py#L119) |
| function | `validate_params_dict` | `(params, allowed_keys)` | — | [src](../../../core/services/nexus_brain_readonly.py#L149) |
| function | `parse_int_param` | `(params, key, *, default, minimum, maximum)` | — | [src](../../../core/services/nexus_brain_readonly.py#L163) |
| function | `parse_bool_param` | `(params, key, *, default)` | — | [src](../../../core/services/nexus_brain_readonly.py#L176) |
| function | `parse_iso_bound` | `(raw, *, key, end_of_day)` | — | [src](../../../core/services/nexus_brain_readonly.py#L185) |
| function | `parse_stored_datetime` | `(value)` | — | [src](../../../core/services/nexus_brain_readonly.py#L210) |
| function | `iso_str` | `(value)` | — | [src](../../../core/services/nexus_brain_readonly.py#L225) |
| function | `parse_tags_value` | `(raw)` | — | [src](../../../core/services/nexus_brain_readonly.py#L230) |
| function | `_runtime_host_prefixes` | `()` | — | [src](../../../core/services/nexus_brain_readonly.py#L245) |
| function | `redact_text` | `(text)` | Apply secret_redaction.redact() plus private-key and host-path redaction. | [src](../../../core/services/nexus_brain_readonly.py#L260) |
| function | `sha256_text` | `(text)` | — | [src](../../../core/services/nexus_brain_readonly.py#L275) |
| function | `paginate_lines` | `(text, *, start_line, max_lines, max_chars)` | — | [src](../../../core/services/nexus_brain_readonly.py#L279) |
| function | `make_excerpt` | `(body, query=…, *, max_chars=…)` | — | [src](../../../core/services/nexus_brain_readonly.py#L306) |
| function | `open_index_readonly` | `()` | Open ``jarvis_brain_index.sqlite`` strictly read-only via SQLite URI. | [src](../../../core/services/nexus_brain_readonly.py#L333) |
| function | `safe_brain_entry_path` | `(rel_path)` | Resolve an index relative path strictly inside ``brain_dir()`` without symlinks. | [src](../../../core/services/nexus_brain_readonly.py#L348) |
| function | `load_verified_public_entry` | `(entry_id, rel_path, *, include_archived)` | Read and independently verify an entry's authoritative YAML frontmatter on disk. | [src](../../../core/services/nexus_brain_readonly.py#L381) |

## `core/services/nexus_central_gateway.py`
_Small, fail-closed Nexus gateway to existing Central projections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Area` | `` | — | [src](../../../core/services/nexus_central_gateway.py#L27) |
| function | `_call` | `(module, function, *, kwargs=…, wrap=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L32) |
| function | `_mcp_json` | `(function)` | — | [src](../../../core/services/nexus_central_gateway.py#L38) |
| class | `UnsafeProjection` | `` | — | [src](../../../core/services/nexus_central_gateway.py#L181) |
| function | `_safe_key` | `(key)` | — | [src](../../../core/services/nexus_central_gateway.py#L185) |
| function | `_reduce` | `(value, *, depth=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L194) |
| function | `_audit_denial` | `(code, area=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L218) |
| function | `_denied` | `(code, error, *, area=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L228) |
| function | `_require` | `(mandate, capability)` | — | [src](../../../core/services/nexus_central_gateway.py#L233) |
| function | `discover` | `(mandate)` | — | [src](../../../core/services/nexus_central_gateway.py#L240) |
| function | `read` | `(mandate, area)` | — | [src](../../../core/services/nexus_central_gateway.py#L249) |
| function | `message` | `(mandate, *, contribution_kind, summary, idempotency_key, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, correlation_id=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L273) |

## `core/services/nexus_collaboration.py`
_Nexus — the first bounded collaboration interface for an external principal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `peer_recipients` | `(principal_id)` | Everyone this peer may address: the owner plus every OTHER peer. | [src](../../../core/services/nexus_collaboration.py#L223) |
| function | `resolve_principal` | `(principal_id)` | The effective Nexus mandate for ANY principal — internal first, then external. | [src](../../../core/services/nexus_collaboration.py#L495) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L554) |
| function | `payload_hash` | `(payload)` | Stable hash of a proposal payload — the thing an approval binds to. | [src](../../../core/services/nexus_collaboration.py#L558) |
| function | `_indhold` | `(forslag)` | The canonical content an approval binds to. | [src](../../../core/services/nexus_collaboration.py#L568) |
| function | `_laas` | `()` | Serialise read-modify-write on the proposal store. | [src](../../../core/services/nexus_collaboration.py#L595) |
| function | `resolve_external` | `(principal_id)` | The effective mandate for an external principal — or ``None``. | [src](../../../core/services/nexus_collaboration.py#L629) |
| function | `may_address` | `(mandate, recipient_principal)` | May this principal address ``recipient_principal`` under its communication mandate? | [src](../../../core/services/nexus_collaboration.py#L709) |
| function | `may` | `(mandate, capability)` | Does this external mandate hold that capability? | [src](../../../core/services/nexus_collaboration.py#L757) |
| function | `er_verificeret_ejer` | `(role, principal_id)` | Owner = the role «owner» in a verified token AND a real identity. | [src](../../../core/services/nexus_collaboration.py#L777) |
| function | `_revocation_sti` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L788) |
| function | `_revocations` | `()` | Identities revoked at runtime — or ``None`` when the state is UNKNOWN. | [src](../../../core/services/nexus_collaboration.py#L794) |
| function | `_revocation_laas` | `()` | Serialise read-modify-write on the revocation list. | [src](../../../core/services/nexus_collaboration.py#L841) |
| function | `_skriv_tilbagekaldelser` | `(revoked, *, reason=…)` | Atomic write: a crash mid-write must not leave a half-written list. | [src](../../../core/services/nexus_collaboration.py#L859) |
| function | `revoke_principal` | `(principal_id, *, reason=…)` | Revoke an external identity's access — effective on the next request. | [src](../../../core/services/nexus_collaboration.py#L876) |
| function | `restore_principal` | `(principal_id)` | Lift a runtime revocation. The register entry still governs the mandate. | [src](../../../core/services/nexus_collaboration.py#L898) |
| function | `er_ekstern_principal` | `(principal_id)` | Is this identity judged by the EXTERNAL contract? | [src](../../../core/services/nexus_collaboration.py#L915) |
| function | `_er_beviselig_ejer` | `(uid)` | Is this uid the house's owner — provable without the revocation list? | [src](../../../core/services/nexus_collaboration.py#L938) |
| function | `eksterne_kapabiliteter` | `(principal_id)` | The capabilities an external identity holds RIGHT NOW — possibly none. | [src](../../../core/services/nexus_collaboration.py#L955) |
| function | `_lager` | `()` | The proposal store — a JSON file under the runtime home. | [src](../../../core/services/nexus_collaboration.py#L983) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L995) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_collaboration.py#L1009) |
| function | `submit_proposal` | `(mandate, *, title, prompt, rationale=…, kind=…, priority=…, room_id=…)` | An external principal files a proposal. It has NO operational effect. | [src](../../../core/services/nexus_collaboration.py#L1018) |
| function | `_auto_intake` | `(proposal_id, *, priority=…)` | Register a verified proposal as a side task. NEVER authorizes, activates or wakes. | [src](../../../core/services/nexus_collaboration.py#L1096) |
| function | `edit_proposal` | `(mandate, proposal_id, *, title=…, prompt=…)` | Edit an own proposal. An approved proposal is invalidated by an edit. | [src](../../../core/services/nexus_collaboration.py#L1159) |
| function | `_synkroniser_intake` | `(forslag)` | Før en redigeret proposal ind i sideopgaven som intake registrerede. | [src](../../../core/services/nexus_collaboration.py#L1207) |
| function | `reconcile_intake_versions` | `(*, apply=…)` | Find — og med `apply=True` ret — forslag hvis intake-sideopgave er skredet. | [src](../../../core/services/nexus_collaboration.py#L1242) |
| function | `approve_proposal` | `(proposal_id, *, approver, expected_hash=…)` | Owner approval of ONE exact version. | [src](../../../core/services/nexus_collaboration.py#L1279) |
| function | `hand_over` | `(proposal_id, *, actor)` | Turn an approved proposal into a real side task — the house's own register. | [src](../../../core/services/nexus_collaboration.py#L1328) |
| function | `read_proposal` | `(mandate, proposal_id, *, ejer=…)` | Read one proposal — OWN only, unless the verified principal is the owner. | [src](../../../core/services/nexus_collaboration.py#L1436) |
| function | `list_proposals` | `(mandate, *, limit=…, ejer=…)` | List proposals — the principal's own, or all of them for the owner. | [src](../../../core/services/nexus_collaboration.py#L1470) |
| function | `task_status` | `(mandate, proposal_id, *, ejer=…)` | Status, result and evidence for the task an OWN proposal became. | [src](../../../core/services/nexus_collaboration.py#L1487) |
| function | `_publish` | `(kind, forslag)` | Publish the step to the event bus — attribution comes from the actor context. | [src](../../../core/services/nexus_collaboration.py#L1604) |

## `core/services/nexus_contract_revisions.py`
_Stable revisions for comparing independently obtained Nexus self views._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_digest` | `(value)` | — | [src](../../../core/services/nexus_contract_revisions.py#L9) |
| function | `contract_revisions` | `(mandate, operations)` | Fingerprint effective own authority and the public registry, never credentials. | [src](../../../core/services/nexus_contract_revisions.py#L13) |

## `core/services/nexus_delegated_authority.py`
_Authoritative Nexus delegated authority service (multi-hop scoped grants)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DelegationError` | `` | Fail-closed authority refusal with stable machine-readable code. | [src](../../../core/services/nexus_delegated_authority.py#L51) |
| method | `DelegationError.__init__` | `(self, code, message)` | — | [src](../../../core/services/nexus_delegated_authority.py#L54) |
| function | `_audit` | `(event_name, payload)` | — | [src](../../../core/services/nexus_delegated_authority.py#L59) |
| function | `_parse_iso` | `(value, field_name)` | — | [src](../../../core/services/nexus_delegated_authority.py#L70) |
| function | `_path_inside_any` | `(path, roots)` | — | [src](../../../core/services/nexus_delegated_authority.py#L83) |
| function | `_roots_are_subset` | `(child_roots, parent_roots)` | — | [src](../../../core/services/nexus_delegated_authority.py#L95) |
| function | `_normalize_list` | `(values, field_name)` | — | [src](../../../core/services/nexus_delegated_authority.py#L104) |
| function | `_check_side_effect` | `(value)` | — | [src](../../../core/services/nexus_delegated_authority.py#L117) |
| function | `_validate_delegation_bounds` | `(*, can_delegate, max_depth, max_fanout)` | — | [src](../../../core/services/nexus_delegated_authority.py#L124) |
| function | `_walk_and_validate_chain_in_tx` | `(conn, grant_id, *, now, require_can_delegate_on_all=…)` | Walk leaf -> root and return ``[root, ..., leaf]`` after full validation. | [src](../../../core/services/nexus_delegated_authority.py#L149) |
| function | `_intersect_chain_scope` | `(chain)` | — | [src](../../../core/services/nexus_delegated_authority.py#L254) |
| function | `issue_root_grant` | `(*, issuer_principal, issuer_role, subject_principal, allowed_operations=…, allowed_tools=…, workspace_roots=…, max_side_effect=…, can_delegate=…, max_depth=…, max_fanout=…, permitted_delegates=…, budget_tokens=…, expires_at, not_before=…, tenant=…, audience=…, policy_version=…, approval_ref=…, payload_hash=…)` | Issue a root ``owner_direct`` grant. Strictly owner-only. | [src](../../../core/services/nexus_delegated_authority.py#L284) |
| function | `delegate_grant` | `(*, caller_principal, params, now=…)` | Issue a strictly narrowed child grant (``authority_kind='delegated'``). | [src](../../../core/services/nexus_delegated_authority.py#L384) |
| function | `verify_grant` | `(*, grant_id, subject_principal=…, operation=…, tool_name=…, side_effect=…, workspace_path=…, tenant=…, audience=…, recipient_capabilities=…, operation_capability=…, now=…)` | Verify complete ancestor chain and return effective provenance envelope. | [src](../../../core/services/nexus_delegated_authority.py#L603) |
| function | `revoke_grant` | `(*, grant_id, actor_principal, actor_role=…, reason=…)` | Revoke ``grant_id`` and cascade to all descendants + active reservations atomically. | [src](../../../core/services/nexus_delegated_authority.py#L697) |
| function | `reserve_root_budget` | `(*, grant_id, subject_principal, effect_key, budget_tokens, operation=…, payload_hash=…, now=…)` | Atomically reserve shared root budget, serialized with revocation and idempotent by effect_key. | [src](../../../core/services/nexus_delegated_authority.py#L769) |
| function | `settle_root_budget` | `(*, effect_key, actual_tokens)` | Settle an active reservation to actual usage (idempotent once settled). | [src](../../../core/services/nexus_delegated_authority.py#L841) |
| function | `list_grants_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L873) |
| function | `read_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L879) |
| function | `verify_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L890) |
| function | `delegate_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L909) |
| function | `revoke_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L914) |
| function | `_caller_principal` | `(mandate)` | — | [src](../../../core/services/nexus_delegated_authority.py#L926) |

## `core/services/nexus_human_mandate.py`
_Read-only Nexus admission for the house's registered human owner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_registered_owner` | `(principal_id)` | Resolve only the existing registered owner, preserving that exact principal. | [src](../../../core/services/nexus_human_mandate.py#L21) |

## `core/services/nexus_inbox.py`
_Nexus inbox: an external principal (ChatGPT) posts a message into Jarvis' existing inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InboxError` | `` | A refusal with a stable ``code``. Never carries the message body. | [src](../../../core/services/nexus_inbox.py#L85) |
| method | `InboxError.__init__` | `(self, code, message)` | — | [src](../../../core/services/nexus_inbox.py#L88) |
| method | `InboxError.as_dict` | `(self)` | — | [src](../../../core/services/nexus_inbox.py#L92) |
| function | `_root` | `()` | Body-filerne. ``JARVIS_NEXUS_DIR`` flytter hele nexus-roden — samme grund | [src](../../../core/services/nexus_inbox.py#L96) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_inbox.py#L105) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_inbox.py#L110) |
| function | `is_principal_id` | `(uid)` | True only for a Nexus principal form: ``jarvis`` or ``external:<name>``. | [src](../../../core/services/nexus_inbox.py#L114) |
| function | `_require` | `(mandate, capability)` | — | [src](../../../core/services/nexus_inbox.py#L138) |
| function | `_clean` | `(name, value, limit, *, required=…)` | — | [src](../../../core/services/nexus_inbox.py#L150) |
| function | `_validate` | `(*, message_type, summary, body, priority, thread_id, reply_to, task_id, run_id, assignment_id, evidence_refs, idempotency_key, correlation_id, allow_system_type=…)` | — | [src](../../../core/services/nexus_inbox.py#L164) |
| function | `_content_hash` | `(fields)` | — | [src](../../../core/services/nexus_inbox.py#L188) |
| function | `_description` | `(principal, fields)` | — | [src](../../../core/services/nexus_inbox.py#L193) |
| function | `_register_in_inbox` | `(record, fields)` | — | [src](../../../core/services/nexus_inbox.py#L200) |
| function | `_write_body` | `(message_id, principal, fields, *, recipient=…, room_id=…, automatic=…)` | Create the private body file (0600 from the first byte). Idempotent: a retry after a crash replaces an old copy. | [src](../../../core/services/nexus_inbox.py#L221) |
| function | `_publish` | `(kind, payload)` | — | [src](../../../core/services/nexus_inbox.py#L256) |
| function | `post_to_jarvis` | `(mandate, *, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, now=…)` | Post one message from the authenticated external principal into Jarvis' inbox. | [src](../../../core/services/nexus_inbox.py#L265) |
| function | `_default_delivery_status` | `(record)` | — | [src](../../../core/services/nexus_inbox.py#L395) |
| function | `post_to_principal` | `(*, recipient, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, now=…)` | Post one message FROM Jarvis INTO an external principal's inbox. | [src](../../../core/services/nexus_inbox.py#L403) |
| function | `status` | `(mandate, message_id)` | What became of one of the caller's OWN messages. A foreign id answers exactly like an unknown one. | [src](../../../core/services/nexus_inbox.py#L508) |
| function | `list_for` | `(principal, *, message_type=…)` | Return inbox index rows sent by ``principal``, optionally filtered by ``message_type``. | [src](../../../core/services/nexus_inbox.py#L528) |

## `core/services/nexus_inbox_changes.py`
_Bounded read-only hints from durable events, authorized by current inbox ACLs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_cursor` | `(row)` | — | [src](../../../core/services/nexus_inbox_changes.py#L32) |
| function | `_error` | `(code, message)` | — | [src](../../../core/services/nexus_inbox_changes.py#L40) |
| function | `read_changes` | `(mandate, params)` | — | [src](../../../core/services/nexus_inbox_changes.py#L44) |

## `core/services/nexus_inbox_routine.py`
_Owner-only Nexus inbox routine with idle wakeup (side-7b1253fb8d)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_config` | `()` | Configuration; unreadable/odd values fall back to the defaults. | [src](../../../core/services/nexus_inbox_routine.py#L60) |
| function | `_state` | `()` | — | [src](../../../core/services/nexus_inbox_routine.py#L85) |
| function | `_save_state` | `(state)` | — | [src](../../../core/services/nexus_inbox_routine.py#L96) |
| function | `_dag` | `(nu)` | — | [src](../../../core/services/nexus_inbox_routine.py#L102) |
| function | `_trace` | `(kind, payload)` | Full traceability in Mission Control (eventbus family `nexus`). Self-safe. | [src](../../../core/services/nexus_inbox_routine.py#L106) |
| function | `_ejer_bruger` | `()` | The owner's inbox user. Empty = unknown ownership (fails closed). | [src](../../../core/services/nexus_inbox_routine.py#L119) |
| function | `_ejer_session` | `()` | An EXISTING session positively proven to be the owner's app session. | [src](../../../core/services/nexus_inbox_routine.py#L130) |
| function | `_inaktiv_i` | `(minutter)` | Has the owner been silent for at least `minutter`? Unknown -> False. | [src](../../../core/services/nexus_inbox_routine.py#L152) |
| function | `registrer_ventende` | `(bruger_id, *, alle)` | Waiting nexus messages. Pure reads — activates nothing. | [src](../../../core/services/nexus_inbox_routine.py#L167) |
| function | `_direktiv` | `(poster)` | ONE combined directive. Descriptions only (already labelled DATA). | [src](../../../core/services/nexus_inbox_routine.py#L206) |
| function | `_afregn_faktory` | `(bruger_id, poster, kilde)` | — | [src](../../../core/services/nexus_inbox_routine.py#L229) |
| function | `behandl_ventende` | `(*, bruger_id, kilde=…, alle=…, start=…)` | Process waiting nexus messages in ONE run — or leave them queued. | [src](../../../core/services/nexus_inbox_routine.py#L277) |
| function | `_behandl` | `(*, bruger_id, kilde, alle, start)` | — | [src](../../../core/services/nexus_inbox_routine.py#L292) |
| function | `_aktuel_slot` | `(nu)` | The most recent slot that has passed today ("YYYY-MM-DD@HH:MM"), or "". | [src](../../../core/services/nexus_inbox_routine.py#L383) |
| function | `periodisk_kontrol` | `(*, nu=…, bruger_id=…, start=…)` | Four-a-day fallback. Registers waiting messages (no model), then — only if | [src](../../../core/services/nexus_inbox_routine.py#L392) |

## `core/services/nexus_jit.py`
_Kortlivede JIT-tokens til Jarvis' EGEN vej ind i Nexus — serverside._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mint` | `(principal_id=…, *, ttl_seconds=…)` | Mint et kortlivet Nexus-JIT-token for en INTERN principal. | [src](../../../core/services/nexus_jit.py#L46) |
| function | `is_jit_claims` | `(claims)` | Baerer de verificerede claims JIT-markoeret? | [src](../../../core/services/nexus_jit.py#L96) |

## `core/services/nexus_observability.py`
_Read-only Nexus observability projection across existing durable stores._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SourceResult` | `` | Outcome of reading one existing authoritative store without side effects. | [src](../../../core/services/nexus_observability.py#L54) |
| method | `SourceResult.ok` | `(self)` | — | [src](../../../core/services/nexus_observability.py#L62) |
| function | `_iso_utc` | `(ts=…)` | — | [src](../../../core/services/nexus_observability.py#L69) |
| function | `_parse_iso_ts` | `(value)` | — | [src](../../../core/services/nexus_observability.py#L74) |
| function | `_callback_host` | `(url)` | Hostname only; never exposes callback path, query or credentials. | [src](../../../core/services/nexus_observability.py#L86) |
| function | `_sanitize_text` | `(value, *, limit=…)` | Strip secrets, bearer tokens and URL paths from any diagnostic string. | [src](../../../core/services/nexus_observability.py#L94) |
| function | `_safe_float` | `(value)` | — | [src](../../../core/services/nexus_observability.py#L107) |
| function | `_lag` | `(later, earlier)` | — | [src](../../../core/services/nexus_observability.py#L116) |
| function | `_latency_stats` | `(values)` | — | [src](../../../core/services/nexus_observability.py#L120) |
| function | `_stage` | `(reached, basis, at, source, meaning, **extra)` | — | [src](../../../core/services/nexus_observability.py#L129) |
| function | `_read_json_file` | `(path, *, expected_type, absent_default=…)` | Read one JSON file strictly read-only. Never creates dirs, locks or chmods. | [src](../../../core/services/nexus_observability.py#L136) |
| function | `_read_revocations` | `()` | — | [src](../../../core/services/nexus_observability.py#L157) |
| function | `_read_lifecycle` | `()` | — | [src](../../../core/services/nexus_observability.py#L178) |
| function | `_open_ro_sqlite` | `(path)` | — | [src](../../../core/services/nexus_observability.py#L188) |
| function | `_read_eventbus` | `(db_path, *, limit=…)` | — | [src](../../../core/services/nexus_observability.py#L195) |
| function | `_read_inbox_items` | `(db_path, *, limit=…)` | — | [src](../../../core/services/nexus_observability.py#L239) |
| function | `_read_reviews` | `(db_path, *, limit=…)` | Rows of ``nexus_review_store`` (table nexus_reviews), strictly read-only. | [src](../../../core/services/nexus_observability.py#L277) |
| function | `_load_all_sources` | `(*, db_path=…)` | — | [src](../../../core/services/nexus_observability.py#L309) |
| function | `_row_correlation_id` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L330) |
| function | `_row_log` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L339) |
| function | `_row_http_statuses` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L344) |
| function | `_row_has_2xx` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L352) |
| function | `_sanitize_outbox_row` | `(row)` | Projection of one outbox row. Never includes body text, signing keys or callback URLs. | [src](../../../core/services/nexus_observability.py#L362) |
| function | `_sanitize_inbox_msg` | `(msg, inbox_items)` | — | [src](../../../core/services/nexus_observability.py#L382) |
| function | `_build_correlation_trace` | `(correlation_id, sources, *, now)` | — | [src](../../../core/services/nexus_observability.py#L400) |
| function | `trace_correlation` | `(correlation_id, *, now=…, db_path=…)` | Trace one correlation_id across all 7 explicit stages, strictly read-only. | [src](../../../core/services/nexus_observability.py#L571) |
| function | `_effective_mandate_state` | `(principal_id, sources)` | — | [src](../../../core/services/nexus_observability.py#L583) |
| function | `_build_subscriptions_view` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L595) |
| function | `_collect_all_principals` | `(sources, principal_filter)` | — | [src](../../../core/services/nexus_observability.py#L640) |
| function | `_is_nexus_denial` | `(ev, known_principals)` | — | [src](../../../core/services/nexus_observability.py#L653) |
| function | `_build_mandate_denials` | `(sources, known_principals, *, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L672) |
| function | `_build_events_and_errors` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L690) |
| function | `_build_correlations_summary` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L829) |
| function | `_build_participants_and_activity` | `(sources, principal_ids, *, now, known_principals)` | — | [src](../../../core/services/nexus_observability.py#L886) |
| function | `_review_bucket` | `(rows)` | — | [src](../../../core/services/nexus_observability.py#L1015) |
| function | `_build_reviews_view` | `(sources, *, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L1033) |
| function | `_build_quota_view` | `(*, include)` | Plan quota per external AI backend, reusing ``dispatch_quota.quota_advisory``. | [src](../../../core/services/nexus_observability.py#L1049) |
| function | `snapshot` | `(*, correlation_id=…, principal_id=…, limit=…, now=…, db_path=…, include_quota=…)` | Build the complete read-only Nexus observability projection from existing stores. | [src](../../../core/services/nexus_observability.py#L1097) |

## `core/services/nexus_operation_contract.py`
_The Nexus operation contract — one type, no registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Operation` | `` | One explicitly allowlisted operation behind the Nexus gateway. | [src](../../../core/services/nexus_operation_contract.py#L20) |
| method | `Operation.applies_to` | `(self, principal_id)` | Known principal boundary for discovery; service authorization still applies. | [src](../../../core/services/nexus_operation_contract.py#L43) |
| method | `Operation.public` | `(self)` | The contract as an external principal may see it — never the handler. | [src](../../../core/services/nexus_operation_contract.py#L52) |

## `core/services/nexus_operations.py`
_The authoritative Nexus operation registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_central_operations` | `()` | One operation per named Central area, built from the gateway's own catalog. | [src](../../../core/services/nexus_operations.py#L52) |
| function | `_implemented_operations` | `()` | Operations whose authoritative service already exists today. | [src](../../../core/services/nexus_operations.py#L82) |
| function | `_declared` | `(operation_id, domain, summary, capability, *, mutation=…, approval=…, boundary, service, evidence, params=…)` | A registered-but-not-yet-built operation. The functional scope stays visible. | [src](../../../core/services/nexus_operations.py#L157) |
| function | `_declared_operations` | `()` | The rest of the agreed functional scope, declared with contracts. | [src](../../../core/services/nexus_operations.py#L171) |
| function | `_repo_operations` | `()` | The repository/git/runtime operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L209) |
| function | `_inbox_operations` | `()` | The inbox/thread/task operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L226) |
| function | `_artifact_operations` | `()` | The agent-pool and artifact reads, built by their own module. | [src](../../../core/services/nexus_operations.py#L238) |
| function | `_test_operations` | `()` | The §13 test-execution operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L250) |
| function | `_read_operations` | `()` | The detail read operations (evidence, workforce, decisions, outbox). | [src](../../../core/services/nexus_operations.py#L262) |
| function | `_workspace_operations` | `()` | The §14 isolated-workspace operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L274) |
| function | `_context_operations` | `()` | The collaboration-context and workforce reads, built by their own module. | [src](../../../core/services/nexus_operations.py#L287) |
| function | `_evidence_review_operations` | `()` | The evidence, review and proposal operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L300) |
| function | `_review_operations` | `()` | The external review operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L312) |
| function | `_task_shared_operations` | `()` | The shared-queue read and the task comment, built by their own module. | [src](../../../core/services/nexus_operations.py#L326) |
| function | `_peer_operations` | `()` | Direct principal-to-principal messaging and shared rooms (Phase 1). | [src](../../../core/services/nexus_operations.py#L340) |
| function | `_agent_pool_operations` | `()` | External Agent Pool fase 1, built by its own module. | [src](../../../core/services/nexus_operations.py#L350) |
| function | `_shared_workspace_operations` | `()` | Nexus Shared Workspace & share-link operations (side-018223b90f). | [src](../../../core/services/nexus_operations.py#L362) |
| function | `_brain_operations` | `()` | Read-only Jarvis Brain and canonical identity operations (side-18033ef0d1). | [src](../../../core/services/nexus_operations.py#L373) |
| function | `_inbox_change_operations` | `()` | — | [src](../../../core/services/nexus_operations.py#L385) |
| function | `_event_operations` | `()` | — | [src](../../../core/services/nexus_operations.py#L390) |
| function | `_grant_operations` | `()` | Versioned delegated authority grant operations (2026-12-08 spec). | [src](../../../core/services/nexus_operations.py#L395) |
| function | `_build` | `()` | — | [src](../../../core/services/nexus_operations.py#L402) |
| function | `_audit` | `(code, operation_id=…)` | — | [src](../../../core/services/nexus_operations.py#L425) |
| function | `_denied` | `(code, error, *, operation_id=…)` | — | [src](../../../core/services/nexus_operations.py#L435) |
| function | `_capabilities_for` | `(mandate)` | — | [src](../../../core/services/nexus_operations.py#L440) |
| function | `_holds` | `(capabilities, capability)` | Does the principal hold this capability? | [src](../../../core/services/nexus_operations.py#L446) |
| function | `_visible` | `(operation_id, capabilities, principal_id=…)` | An operation is visible only if the principal holds its capability. | [src](../../../core/services/nexus_operations.py#L458) |
| function | `domains` | `(capabilities, *, principal_id=…)` | Domain overview — counts of what THIS principal can actually reach. | [src](../../../core/services/nexus_operations.py#L467) |
| function | `search` | `(query, capabilities, *, principal_id=…)` | Free-text match on id, summary and domain — filtered by capability. | [src](../../../core/services/nexus_operations.py#L482) |
| function | `describe` | `(operation_id, capabilities, *, principal_id=…)` | The full contract for one operation the principal may reach. | [src](../../../core/services/nexus_operations.py#L497) |
| function | `catalogue` | `(capabilities, *, principal_id=…)` | Every operation this principal may reach, contract included. | [src](../../../core/services/nexus_operations.py#L506) |
| function | `_execute` | `(op, mandate, params)` | — | [src](../../../core/services/nexus_operations.py#L515) |
| function | `_verify_delegated_grant_if_present` | `(op, mandate, principal_uid)` | Intersect any server-bound ``delegated_grant_id`` on the mandate fail-closed. | [src](../../../core/services/nexus_operations.py#L540) |
| function | `read` | `(mandate, role, principal_uid, operation_id, params=…)` | Authorised read through the closed operation table. | [src](../../../core/services/nexus_operations.py#L565) |
| function | `act` | `(mandate, role, principal_uid, operation_id, params=…)` | Authorised mutation through the closed operation table. | [src](../../../core/services/nexus_operations.py#L590) |
| function | `self_view` | `(mandate)` | Principal, mandate, capabilities and what the gateway can reach for them. | [src](../../../core/services/nexus_operations.py#L618) |

## `core/services/nexus_ops_agent_pool.py`
_External Agent Pool fase 1 as Nexus operations — a door, not a second engine._

_(no top-level classes or functions)_

## `core/services/nexus_ops_artifacts.py`
_Agent-pool and artifact reads for Nexus — §7 and §12 of the contract._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_run_dirs` | `()` | Every (agent_id, run_id, path) under the artifact root, newest first. | [src](../../../core/services/nexus_ops_artifacts.py#L54) |
| function | `_read_result` | `(run_dir)` | The safe subset of `result.json`, or a stated reason there is none. | [src](../../../core/services/nexus_ops_artifacts.py#L73) |
| function | `_assignment_list` | `(mandate, params)` | Assignments across the pool, newest first, with their terminal state. | [src](../../../core/services/nexus_ops_artifacts.py#L90) |
| function | `_assignment_read` | `(mandate, params)` | One run's metadata plus the names of the artifacts it left behind. | [src](../../../core/services/nexus_ops_artifacts.py#L101) |
| function | `_artifact_list` | `(mandate, params)` | Artifact inventory, optionally narrowed to one run. | [src](../../../core/services/nexus_ops_artifacts.py#L127) |

## `core/services/nexus_ops_brain.py`
_Read-only Nexus operations for Jarvis Brain and canonical identity files._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_text_match_score` | `(query, title, tags, body)` | — | [src](../../../core/services/nexus_ops_brain.py#L75) |
| function | `_cosine_similarity` | `(qv, qn, blob, dim)` | — | [src](../../../core/services/nexus_ops_brain.py#L98) |
| function | `_parse_search_params` | `(params)` | — | [src](../../../core/services/nexus_ops_brain.py#L120) |
| function | `brain_search` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_brain.py#L204) |
| function | `_refuse_brain_unavailable` | `(mandate, trace_id)` | Generic anti-oracle refusal for any missing, private, or unauthorised entry. | [src](../../../core/services/nexus_ops_brain.py#L429) |
| function | `brain_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_brain.py#L438) |
| function | `_read_canonical_identity_file` | `(base, filename, *, start_line, max_lines)` | — | [src](../../../core/services/nexus_ops_brain.py#L535) |
| function | `identity_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_brain.py#L587) |

## `core/services/nexus_ops_context.py`
_Collaboration-context and workforce reads for Nexus — §7 of the contract._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `NotAuthorized` | `` | The principal's mandate does not hold the capability. | [src](../../../core/services/nexus_ops_context.py#L44) |
| function | `_require` | `(mandate, capability)` | Fail closed. Returns the authenticated principal id. | [src](../../../core/services/nexus_ops_context.py#L48) |
| function | `_own_proposals` | `(mandate, principal, limit)` | — | [src](../../../core/services/nexus_ops_context.py#L59) |
| function | `_own_messages` | `(principal)` | — | [src](../../../core/services/nexus_ops_context.py#L65) |
| function | `_proposal_view` | `(p)` | — | [src](../../../core/services/nexus_ops_context.py#L71) |
| function | `_message_view` | `(m)` | — | [src](../../../core/services/nexus_ops_context.py#L77) |
| function | `_context_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_context.py#L84) |
| function | `_parse_ts` | `(value)` | ISO-8601 or epoch seconds -> epoch, or None if unparseable. | [src](../../../core/services/nexus_ops_context.py#L97) |
| function | `_changes_since` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_context.py#L121) |
| function | `_workforce_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_context.py#L150) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_context.py#L172) |

## `core/services/nexus_ops_events.py`
_Registry access to the existing external MCP Events protocol, without a second store._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_call` | `(method, mandate, params)` | — | [src](../../../core/services/nexus_ops_events.py#L9) |
| function | `_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_events.py#L19) |
| function | `_subscribe` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_events.py#L23) |
| function | `_unsubscribe` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_events.py#L27) |
| function | `_operation` | `(name, summary, loader, schema, mutation)` | — | [src](../../../core/services/nexus_ops_events.py#L46) |

## `core/services/nexus_ops_evidence_review.py`
_Evidence and proposal handlers for Nexus — §7 evidence/proposal domains._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller refused by the contract; ``code`` becomes the structured error code. | [src](../../../core/services/nexus_ops_evidence_review.py#L46) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_evidence_review.py#L49) |
| function | `_require` | `(mandate, capability)` | Fail closed: active mandate, verified principal and the exact capability. | [src](../../../core/services/nexus_ops_evidence_review.py#L54) |
| function | `_evidence_list` | `(mandate, params)` | The caller's OWN submitted evidence, optionally for one correlation id. | [src](../../../core/services/nexus_ops_evidence_review.py#L69) |
| function | `_evidence_submit` | `(mandate, params)` | Submit evidence as external data via the inbox (which re-checks its own gate). | [src](../../../core/services/nexus_ops_evidence_review.py#L90) |
| function | `_proposal_submit` | `(mandate, params)` | File a proposal. No operational effect; hand-over needs owner approval. | [src](../../../core/services/nexus_ops_evidence_review.py#L103) |
| function | `_build_operations` | `()` | Contracts copied verbatim from `nexus_operations._declared_operations`. | [src](../../../core/services/nexus_ops_evidence_review.py#L112) |

## `core/services/nexus_ops_grants.py`
_Nexus delegated authority grant operations in the closed operation registry._

_(no top-level classes or functions)_

## `core/services/nexus_ops_inbox.py`
_Nexus gateway operations for inbox, outbox, threads and side tasks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require` | `(mandate, capability)` | Verify mandate identity, active state and required capability fail-closed. | [src](../../../core/services/nexus_ops_inbox.py#L57) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_inbox.py#L72) |
| function | `_parse_limit` | `(params, *, default=…)` | — | [src](../../../core/services/nexus_ops_inbox.py#L80) |
| function | `_parse_id` | `(params, key)` | — | [src](../../../core/services/nexus_ops_inbox.py#L91) |
| function | `_parse_optional_str` | `(params, key, *, max_len=…)` | — | [src](../../../core/services/nexus_ops_inbox.py#L103) |
| function | `_format_cursor` | `(key)` | — | [src](../../../core/services/nexus_ops_inbox.py#L117) |
| function | `_parse_cursor` | `(raw)` | Cursor = ``<created_at>|<message_id>``. ``0|`` starts from the beginning. Opaque to callers. | [src](../../../core/services/nexus_ops_inbox.py#L121) |
| function | `_is_own_message` | `(record, principal)` | True only if the calling principal is sender or recipient of this message. | [src](../../../core/services/nexus_ops_inbox.py#L134) |
| function | `_message_summary_row` | `(record)` | Safe metadata projection of a nexus_messages row — never exposes paths or idempotency keys. | [src](../../../core/services/nexus_ops_inbox.py#L147) |
| function | `_read_message_body` | `(message_id)` | Read a message body strictly from ``nexus_inbox._root()`` — never from caller input. | [src](../../../core/services/nexus_ops_inbox.py#L189) |
| function | `_publish_event` | `(kind, payload)` | — | [src](../../../core/services/nexus_ops_inbox.py#L210) |
| function | `_outbox_correlation_id` | `(row)` | — | [src](../../../core/services/nexus_ops_inbox.py#L221) |
| function | `_outbox_row_projection` | `(row)` | Safe projection of a durable outbox row with its per-attempt log. | [src](../../../core/services/nexus_ops_inbox.py#L237) |
| function | `list_messages` | `(mandate, params)` | List the calling principal's own messages (metadata only, no bodies). | [src](../../../core/services/nexus_ops_inbox.py#L272) |
| function | `read_message` | `(mandate, params)` | Read one of the calling principal's own messages together with its body. | [src](../../../core/services/nexus_ops_inbox.py#L339) |
| function | `acknowledge` | `(mandate, params)` | Record an idempotent acknowledgement on the calling principal's own message. | [src](../../../core/services/nexus_ops_inbox.py#L364) |
| function | `list_outbox` | `(mandate, params)` | List the calling principal's own durable outbox rows with per-attempt delivery logs. | [src](../../../core/services/nexus_ops_inbox.py#L418) |
| function | `list_threads` | `(mandate, params)` | List collaboration threads the calling principal participates in. | [src](../../../core/services/nexus_ops_inbox.py#L454) |
| function | `read_thread` | `(mandate, params)` | Read one collaboration thread's ordered messages belonging to the calling principal. | [src](../../../core/services/nexus_ops_inbox.py#L497) |
| function | `_own_proposals_by_task` | `(principal)` | Map ``side_task_id -> proposal`` for handed-over proposals filed by ``principal``. | [src](../../../core/services/nexus_ops_inbox.py#L558) |
| function | `_is_authorised_task` | `(record, principal, own_proposals)` | True only if ``principal`` owns the task or filed the handed-over proposal behind it. | [src](../../../core/services/nexus_ops_inbox.py#L573) |
| function | `_task_row_projection` | `(record, proposal)` | Safe list-row projection of one side task — never exposes local storage paths. | [src](../../../core/services/nexus_ops_inbox.py#L586) |
| function | `_load_authorised_task` | `(principal, side_task_id)` | Verify and load one authorised side task, distinguishing unreadable store from not_found. | [src](../../../core/services/nexus_ops_inbox.py#L602) |
| function | `search_tasks` | `(mandate, params)` | Search side tasks authorised for the calling principal. | [src](../../../core/services/nexus_ops_inbox.py#L629) |
| function | `read_task` | `(mandate, params)` | Read one authorised side task with its full mandate (never exposing local paths). | [src](../../../core/services/nexus_ops_inbox.py#L687) |
| function | `task_history` | `(mandate, params)` | Read the lifecycle journal, edits and evidence for one authorised side task. | [src](../../../core/services/nexus_ops_inbox.py#L738) |
| function | `_lift_task_relations` | `()` | — | [src](../../../core/services/nexus_ops_inbox.py#L1098) |

## `core/services/nexus_ops_peer.py`
_Nexus gateway operations for direct principal-to-principal messaging and shared rooms (Phase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_op_peer_discover` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L20) |
| function | `_op_peer_send` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L27) |
| function | `_op_peer_status` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L54) |
| function | `_op_peer_mark_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L66) |
| function | `_op_room_create` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L78) |
| function | `_op_room_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L91) |
| function | `_op_room_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L103) |
| function | `_op_room_post` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L125) |

## `core/services/nexus_ops_reads.py`
_Nexus read operations for evidence, workforce, decisions and outbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_principal` | `(mandate, capability)` | Verify principal identity, active mandate state and capability fail-closed. | [src](../../../core/services/nexus_ops_reads.py#L59) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_reads.py#L80) |
| function | `_require_id` | `(params, key)` | — | [src](../../../core/services/nexus_ops_reads.py#L88) |
| function | `_optional_id` | `(params, key)` | — | [src](../../../core/services/nexus_ops_reads.py#L100) |
| function | `_parse_int` | `(params, key, *, default, minimum, maximum)` | — | [src](../../../core/services/nexus_ops_reads.py#L106) |
| function | `_safe_text` | `(value, *, max_chars=…)` | Redact credentials, URLs, emails, IPs and host paths from one text field. | [src](../../../core/services/nexus_ops_reads.py#L119) |
| function | `_is_own_message` | `(record, principal)` | — | [src](../../../core/services/nexus_ops_reads.py#L126) |
| function | `_read_evidence_body` | `(message_id)` | Read an evidence body strictly inside ``nexus_inbox._root()`` and redact it. | [src](../../../core/services/nexus_ops_reads.py#L134) |
| function | `_evidence_read` | `(mandate, params)` | Read one evidence record owned by or addressed to the calling principal. | [src](../../../core/services/nexus_ops_reads.py#L155) |
| function | `_project_run` | `(run)` | — | [src](../../../core/services/nexus_ops_reads.py#L197) |
| function | `_project_schedule` | `(schedule)` | — | [src](../../../core/services/nexus_ops_reads.py#L216) |
| function | `_workforce_read` | `(mandate, params)` | Read one agent's reduced workforce detail without prompts, messages or paths. | [src](../../../core/services/nexus_ops_reads.py#L226) |
| function | `_project_review` | `(review)` | — | [src](../../../core/services/nexus_ops_reads.py#L287) |
| function | `_project_decision` | `(record, *, include_reviews)` | — | [src](../../../core/services/nexus_ops_reads.py#L298) |
| function | `_decisions_read` | `(mandate, params)` | Read one behavioral decision with reviews, or list decisions via ``behavioral_decisions``. | [src](../../../core/services/nexus_ops_reads.py#L333) |
| function | `_outbox_body_fields` | `(raw)` | Extract correlation_id and reduced payload from an outbox body string. | [src](../../../core/services/nexus_ops_reads.py#L381) |
| function | `_project_outbox_row` | `(row)` | — | [src](../../../core/services/nexus_ops_reads.py#L401) |
| function | `_outbox_read` | `(mandate, params)` | Read one durable outbox event's delivery rows and attempt logs for the calling principal. | [src](../../../core/services/nexus_ops_reads.py#L436) |
| function | `_op` | `(operation_id, domain, summary, capability, *, boundary, service, evidence, params, required=…, limits=…, load)` | — | [src](../../../core/services/nexus_ops_reads.py#L462) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_reads.py#L502) |
| function | `build_operations` | `()` | — | [src](../../../core/services/nexus_ops_reads.py#L567) |

## `core/services/nexus_ops_repo.py`
_Credential-aware Nexus operations for repository, Git and runtime reads._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | The caller asked for something the contract does not allow. | [src](../../../core/services/nexus_ops_repo.py#L25) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_repo.py#L32) |
| function | `_is_refused` | `(relative)` | Return whether a repo-relative path is credential or runtime material. | [src](../../../core/services/nexus_ops_repo.py#L48) |
| function | `_authorised_path` | `(raw_path, *, file_required=…)` | Resolve one caller path inside the single explicit repository allowlist. | [src](../../../core/services/nexus_ops_repo.py#L57) |
| function | `_redact_text` | `(text, *, max_chars)` | Reduce text line-by-line, including env assignments and key blocks. | [src](../../../core/services/nexus_ops_repo.py#L75) |
| function | `_relative` | `(path)` | — | [src](../../../core/services/nexus_ops_repo.py#L104) |
| function | `_repo_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L108) |
| function | `_walk_entries` | `(base, depth)` | — | [src](../../../core/services/nexus_ops_repo.py#L132) |
| function | `_repo_tree` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L161) |
| function | `_stream_command` | `(arguments, *, max_chars=…, allowed_returncodes=…, error_label=…)` | Run one fixed local executable and bound its captured stdout. | [src](../../../core/services/nexus_ops_repo.py#L175) |
| function | `_repo_search` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L217) |
| function | `_git_log` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L237) |
| function | `_git_diff` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L246) |
| function | `_area_loader` | `(area_name)` | — | [src](../../../core/services/nexus_ops_repo.py#L260) |
| function | `_contracts` | `()` | The §6 contracts, owned here. | [src](../../../core/services/nexus_ops_repo.py#L280) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_repo.py#L345) |
| function | `build_operations` | `()` | Build the table on demand. | [src](../../../core/services/nexus_ops_repo.py#L370) |

## `core/services/nexus_ops_review.py`
_Review handlers for Nexus: review.list, review.read, review.submit._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_delivery` | `(row)` | The concrete delivery a review points at, with its actual outcome. | [src](../../../core/services/nexus_ops_review.py#L28) |
| function | `_review_list` | `(mandate, params)` | Reviews addressed to the caller, newest first; optional status filter. | [src](../../../core/services/nexus_ops_review.py#L73) |
| function | `_review_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_review.py#L86) |
| function | `_review_submit` | `(mandate, params)` | Decide one of the caller's own reviews. Verdict + rationale are required. | [src](../../../core/services/nexus_ops_review.py#L98) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_review.py#L113) |

## `core/services/nexus_ops_shared_workspace.py`
_Closed Nexus gateway operation table for Shared Workspaces and Share Links._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_params` | `(raw)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L24) |
| function | `_decode_content` | `(p, *, max_bytes)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L32) |
| function | `_op_workspace_create` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L54) |
| function | `_op_workspace_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L66) |
| function | `_op_workspace_members` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L71) |
| function | `_op_file_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L81) |
| function | `_op_file_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L92) |
| function | `_op_file_write` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L104) |
| function | `_op_file_move` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L119) |
| function | `_op_file_delete` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L135) |
| function | `_op_file_history` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L150) |
| function | `_op_file_version` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L160) |
| function | `_op_file_restore` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L173) |
| function | `_op_file_ref` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L186) |
| function | `_op_file_stage_input` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L191) |
| function | `_op_upload_init` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L205) |
| function | `_op_upload_chunk` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L219) |
| function | `_op_upload_commit` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L241) |
| function | `_op_link_create_private` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L246) |
| function | `_op_link_create_public` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L261) |
| function | `_op_link_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L274) |
| function | `_op_link_revoke` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L283) |
| function | `_schema` | `(props, *, required=…)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L288) |
| function | `_op` | `(op_id, summary, capability, *, mutation, boundary, service, evidence, input_schema, limits=…, load)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L295) |

## `core/services/nexus_ops_task_relations.py`
_`task.relations` for Nexus — parent and children of one side task._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller refused by the contract; ``code`` becomes the structured error code. | [src](../../../core/services/nexus_ops_task_relations.py#L29) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_task_relations.py#L32) |
| function | `_require` | `(mandate, capability)` | Fail closed: active mandate, verified principal and the exact capability. | [src](../../../core/services/nexus_ops_task_relations.py#L37) |
| function | `_task_relations` | `(mandate, params)` | Parent + children of one side task the principal is authorised for. | [src](../../../core/services/nexus_ops_task_relations.py#L52) |
| function | `_task_relations_checked` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_task_relations.py#L66) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_task_relations.py#L98) |

## `core/services/nexus_ops_task_shared.py`
_Shared side-task reads and comments for Nexus — the shared work queue._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_visible_task` | `(principal, side_task_id)` | Load a task the principal may SEE — owned by it, or open and not hidden. | [src](../../../core/services/nexus_ops_task_shared.py#L68) |
| function | `_shared_row` | `(record, principal, own_proposals)` | One row of the shared queue — metadata only, never another principal's content. | [src](../../../core/services/nexus_ops_task_shared.py#L91) |
| function | `list_shared_tasks` | `(mandate, params)` | List the shared queue of open side tasks (metadata only). | [src](../../../core/services/nexus_ops_task_shared.py#L105) |
| function | `submit_comment` | `(mandate, params)` | Attach one durable comment to an existing side task. | [src](../../../core/services/nexus_ops_task_shared.py#L169) |
| function | `_comment_projection` | `(row)` | One comment as the shared discussion shows it — never a task field. | [src](../../../core/services/nexus_ops_task_shared.py#L243) |
| function | `read_comments` | `(mandate, params)` | Read the comment thread on a task the caller may SEE. | [src](../../../core/services/nexus_ops_task_shared.py#L257) |
| function | `_schema` | `(props, required=…)` | — | [src](../../../core/services/nexus_ops_task_shared.py#L333) |

## `core/services/nexus_ops_tests.py`
_Nexus §13 Test Execution — asynchronous, allowlisted pytest jobs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_principal` | `(mandate, capability)` | Verified principal, and defence in depth on the capability. | [src](../../../core/services/nexus_ops_tests.py#L94) |
| function | `_authorised_target` | `(raw)` | Return (repo-relative file, optional ::node selector) or refuse. | [src](../../../core/services/nexus_ops_tests.py#L110) |
| function | `_job_dir` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L135) |
| function | `_read_meta` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L141) |
| function | `_write_meta` | `(job_id, meta)` | — | [src](../../../core/services/nexus_ops_tests.py#L149) |
| function | `_own_job` | `(mandate, capability, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L156) |
| function | `_pid_alive` | `(pid)` | — | [src](../../../core/services/nexus_ops_tests.py#L166) |
| function | `_refresh` | `(job_id, meta)` | A 'running' job whose process is gone and never recorded an exit is 'lost'. | [src](../../../core/services/nexus_ops_tests.py#L176) |
| function | `_public` | `(meta)` | — | [src](../../../core/services/nexus_ops_tests.py#L186) |
| function | `_git` | `(*args)` | — | [src](../../../core/services/nexus_ops_tests.py#L193) |
| function | `_revision` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L199) |
| function | `_argv` | `(target, node, junit)` | — | [src](../../../core/services/nexus_ops_tests.py#L209) |
| function | `_spawn` | `(argv, job_dir, out, err)` | Start jobbet i bwrap-sandboxen (genbrug af ``agent_sandbox``, samme moenster som ``workspace.run``). | [src](../../../core/services/nexus_ops_tests.py#L220) |
| function | `_watch` | `(job_id, proc, timeout_s)` | — | [src](../../../core/services/nexus_ops_tests.py#L240) |
| function | `_kill_group` | `(proc)` | — | [src](../../../core/services/nexus_ops_tests.py#L258) |
| function | `_test_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L268) |
| function | `_test_run` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L281) |
| function | `_safe_principal` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L318) |
| function | `_test_status` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L325) |
| function | `_tail` | `(path)` | — | [src](../../../core/services/nexus_ops_tests.py#L330) |
| function | `_test_output` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L340) |
| function | `_test_artifact` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L348) |
| function | `_test_history` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L361) |
| function | `_test_cancel` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L381) |
| function | `_op` | `(operation_id, summary, capability, mutation, *, boundary, service, evidence, params, load)` | — | [src](../../../core/services/nexus_ops_tests.py#L403) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L417) |
| function | `build_operations` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L454) |

## `core/services/nexus_ops_workspace.py`
_Isolated Nexus workspace operations (§14 Isoleret ChatGPT Workspace)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller request refused by the workspace contract. | [src](../../../core/services/nexus_ops_workspace.py#L90) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L98) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/nexus_ops_workspace.py#L155) |
| function | `_is_secret_key` | `(name)` | — | [src](../../../core/services/nexus_ops_workspace.py#L159) |
| function | `_redact_secrets` | `(text, *, max_chars)` | Redact credential patterns and private-key blocks without corrupting normal code. | [src](../../../core/services/nexus_ops_workspace.py#L168) |
| function | `_canonical_hash` | `(payload)` | — | [src](../../../core/services/nexus_ops_workspace.py#L191) |
| function | `_require` | `(mandate, capability)` | Verify active mandate, principal identity and exact capability fail-closed. | [src](../../../core/services/nexus_ops_workspace.py#L197) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_workspace.py#L212) |
| function | `_parse_workspace_id` | `(params, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L220) |
| function | `_parse_artifact_id` | `(raw, *, field, prefix)` | — | [src](../../../core/services/nexus_ops_workspace.py#L234) |
| function | `_parse_optional_text` | `(params, key, *, max_len)` | — | [src](../../../core/services/nexus_ops_workspace.py#L245) |
| function | `_parse_revision` | `(params, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L259) |
| function | `_parse_int` | `(params, key, *, default, minimum, maximum)` | — | [src](../../../core/services/nexus_ops_workspace.py#L273) |
| function | `_principal_dirname` | `(principal)` | Collision-free directory name for one verified principal. | [src](../../../core/services/nexus_ops_workspace.py#L285) |
| function | `_workspaces_base_root` | `()` | Return resolved WORKSPACES_ROOT after verifying it never overlaps REPOSITORY_ROOT. | [src](../../../core/services/nexus_ops_workspace.py#L292) |
| function | `_principal_root` | `(principal, *, create=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L301) |
| function | `_workspace_dir` | `(principal, workspace_id, *, must_exist=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L315) |
| function | `_is_refused_filename` | `(name)` | Refuse credential-style filenames inside the workspace. | [src](../../../core/services/nexus_ops_workspace.py#L332) |
| function | `_resolve_workspace_path` | `(ws_root, raw_path, *, must_exist=…, allow_root=…, allow_dir=…, refuse_metadata=…)` | Resolve one caller-supplied relative path strictly inside ``ws_root``. | [src](../../../core/services/nexus_ops_workspace.py#L338) |
| function | `_workspace_stats` | `(ws_root, *, include_snapshots=…)` | Return ``(file_count, total_bytes)`` inside ``ws_root`` without following symlinks. | [src](../../../core/services/nexus_ops_workspace.py#L434) |
| function | `_ensure_parent_dirs` | `(ws_root, target)` | Create missing parent directories inside ``ws_root`` mode 0700 without traversing symlinks. | [src](../../../core/services/nexus_ops_workspace.py#L464) |
| function | `_open_nofollow` | `(target, flags, mode=…)` | Open a file descriptor with ``O_NOFOLLOW``, turning ``ELOOP`` into ``OperationRefused``. | [src](../../../core/services/nexus_ops_workspace.py#L480) |
| function | `_write_file_secure` | `(ws_root, target, data, *, overwrite=…, enforce_quota=…)` | Write ``data`` to ``target`` mode 0600 with ``O_NOFOLLOW`` and read-back verification. | [src](../../../core/services/nexus_ops_workspace.py#L490) |
| function | `_read_metadata` | `(ws_root)` | — | [src](../../../core/services/nexus_ops_workspace.py#L555) |
| function | `workspace_create` | `(mandate, params)` | Create a dedicated, isolated workspace directory for the verified principal. | [src](../../../core/services/nexus_ops_workspace.py#L569) |
| function | `workspace_list` | `(mandate, params)` | List the principal's own workspaces, or the entries inside one workspace. | [src](../../../core/services/nexus_ops_workspace.py#L620) |
| function | `workspace_read` | `(mandate, params)` | Read one regular file (or line range) from the principal's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L710) |
| function | `workspace_write` | `(mandate, params)` | Create or edit a working file strictly inside the principal's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L757) |
| function | `workspace_delete` | `(mandate, params)` | Delete ONE regular file owned by the calling principal inside its own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L778) |
| function | `workspace_remove` | `(mandate, params)` | Remove a directory tree inside the principal's OWN workspace, with a receipt. | [src](../../../core/services/nexus_ops_workspace.py#L796) |
| function | `workspace_run` | `(mandate, params)` | Run authorised test code in an isolated bubblewrap sandbox (fail-closed). | [src](../../../core/services/nexus_ops_workspace.py#L860) |
| function | `workspace_report` | `(mandate, params)` | Produce and preserve a structured report artifact inside the principal's workspace. | [src](../../../core/services/nexus_ops_workspace.py#L971) |
| function | `workspace_patch_proposal` | `(mandate, params)` | Produce a version-bound patch proposal artifact inside the principal's workspace. | [src](../../../core/services/nexus_ops_workspace.py#L1037) |
| function | `_is_snapshot_refused_path` | `(rel_posix)` | Credential-bearing filenames never enter a snapshot, whatever their content. | [src](../../../core/services/nexus_ops_workspace.py#L1134) |
| function | `_snapshot_member_path` | `(name)` | Validate one ``git archive`` member name; refuse anything that could escape the root. | [src](../../../core/services/nexus_ops_workspace.py#L1143) |
| function | `_resolve_repository_commit` | `(revision)` | Resolve ``revision`` to a full commit SHA in the authoritative repo (read-only). | [src](../../../core/services/nexus_ops_workspace.py#L1163) |
| function | `_export_snapshot_into` | `(ws_root, staging_root, *, commit)` | Stream ``git archive`` for ``commit`` into ``staging_root``, filtered and redacted. | [src](../../../core/services/nexus_ops_workspace.py#L1186) |
| function | `_publish_snapshot` | `(staging_root, snap_root)` | Move a fully written snapshot into place; restore the previous one if the move fails. | [src](../../../core/services/nexus_ops_workspace.py#L1288) |
| function | `_export_snapshot` | `(ws_root, *, commit)` | Export ``commit`` into a staging directory and publish it atomically. | [src](../../../core/services/nexus_ops_workspace.py#L1304) |
| function | `workspace_snapshot` | `(mandate, params)` | Attach a redacted, version-bound repository snapshot to the caller's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L1338) |
| function | `_schema` | `(props, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L1369) |
| function | `_op` | `(operation_id, summary, capability, *, mutation, approval=…, boundary, service, evidence, input_schema, limits, status, load)` | — | [src](../../../core/services/nexus_ops_workspace.py#L1376) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_workspace.py#L1388) |
| function | `build_operations` | `()` | Build the workspace operation table on demand. | [src](../../../core/services/nexus_ops_workspace.py#L1503) |

## `core/services/nexus_peer_messaging.py`
_Direct principal-to-principal messaging and shared discussion rooms for Nexus (Phase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_mandate` | `(mandate, capability)` | Fail-closed mandate and capability check. | [src](../../../core/services/nexus_peer_messaging.py#L69) |
| function | `_iso_utc` | `(ts)` | — | [src](../../../core/services/nexus_peer_messaging.py#L90) |
| function | `_recipients_of` | `(record)` | — | [src](../../../core/services/nexus_peer_messaging.py#L94) |
| function | `_is_participant` | `(record, principal)` | — | [src](../../../core/services/nexus_peer_messaging.py#L104) |
| function | `_is_recipient` | `(record, principal)` | — | [src](../../../core/services/nexus_peer_messaging.py#L121) |
| function | `_reconcile_status` | `(record, outbox_rows=…)` | Compute honest three-field status without ever conflating delivery with read or model activation. | [src](../../../core/services/nexus_peer_messaging.py#L129) |
| function | `_peer_info` | `(principal_id)` | — | [src](../../../core/services/nexus_peer_messaging.py#L174) |
| function | `discover_peers` | `(mandate)` | List the active principals this caller's individual mandate allows it to address. | [src](../../../core/services/nexus_peer_messaging.py#L195) |
| function | `_check_reply_loop` | `(data, sender, thread_id, parent, *, auto_reply, now)` | Enforce reply-loop protection. Returns ``(reply_depth, auto_reply_hops, error_dict)``. | [src](../../../core/services/nexus_peer_messaging.py#L228) |
| function | `_emit_notifications` | `(record, recipients, *, auto_reply, now)` | Emit ``nexus.message.created`` for non-Jarvis recipients unless suppressed by loop guard. | [src](../../../core/services/nexus_peer_messaging.py#L358) |
| function | `_deliver_message` | `(mandate, *, recipient_label, recipients, room_id, default_thread_id, message_type, summary, body, priority, thread_id, reply_to, task_id, run_id, assignment_id, evidence_refs, idempotency_key, correlation_id, auto_reply, now, automatic=…, suppress_notifications=…, _origin_token=…)` | — | [src](../../../core/services/nexus_peer_messaging.py#L404) |
| function | `post_system_message` | `(*, recipient_principal, summary, body, idempotency_key, room_id=…, thread_id=…, task_id=…, correlation_id=…, evidence_refs=…, now=…)` | Internal-only system notification authored by Centralen (``system:central``). | [src](../../../core/services/nexus_peer_messaging.py#L732) |
| function | `send_message` | `(mandate, *, recipient_principal, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, auto_reply=…, now=…)` | Send a direct message from the verified calling principal to another allowed principal. | [src](../../../core/services/nexus_peer_messaging.py#L796) |
| function | `message_status` | `(mandate, message_id)` | Return separate delivery, read, and model-activation status for a message the caller participates in. | [src](../../../core/services/nexus_peer_messaging.py#L852) |
| function | `mark_read` | `(mandate, message_id, *, now=…)` | Record an explicit read receipt by a recipient. Never changes delivery or model activation status. | [src](../../../core/services/nexus_peer_messaging.py#L894) |

## `core/services/nexus_peer_rooms.py`
_Shared discussion rooms with explicit membership for Nexus (Phase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_rooms` | `()` | — | [src](../../../core/services/nexus_peer_rooms.py#L33) |
| function | `_save_rooms` | `(data)` | — | [src](../../../core/services/nexus_peer_rooms.py#L38) |
| function | `_clean_text` | `(name, value, limit, *, required=…)` | — | [src](../../../core/services/nexus_peer_rooms.py#L42) |
| function | `create_room` | `(mandate, *, title, members, topic=…, now=…)` | Create a shared discussion room with explicit membership bounded by the creator's mandate. | [src](../../../core/services/nexus_peer_rooms.py#L56) |
| function | `add_room_member` | `(mandate, *, room_id, member_principal)` | Explicitly add a member to a room (creator or owner only; bounded by caller's mandate). | [src](../../../core/services/nexus_peer_rooms.py#L135) |
| function | `remove_room_member` | `(mandate, *, room_id, member_principal)` | Explicitly remove a member from a room (creator, owner, or the member leaving voluntarily). | [src](../../../core/services/nexus_peer_rooms.py#L178) |
| function | `list_rooms` | `(mandate, *, limit=…)` | List shared discussion rooms the calling principal is an explicit member of. | [src](../../../core/services/nexus_peer_rooms.py#L212) |
| function | `read_room` | `(mandate, *, room_id, limit=…, include_bodies=…, offset=…, order=…)` | Read a shared discussion room and its ordered messages. Non-members get ``not_found``. | [src](../../../core/services/nexus_peer_rooms.py#L259) |
| function | `post_to_room` | `(mandate, *, room_id, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, auto_reply=…, now=…)` | Post a message into a shared room. Caller must be a member and authorised to address all other members. | [src](../../../core/services/nexus_peer_rooms.py#L328) |

## `core/services/nexus_response_gate.py`
_Nexus External Response Completion Gate._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/nexus_response_gate.py#L77) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_response_gate.py#L82) |
| function | `_ts` | `(now)` | — | [src](../../../core/services/nexus_response_gate.py#L86) |
| function | `_audit` | `(rec, event, now, **detail)` | — | [src](../../../core/services/nexus_response_gate.py#L90) |
| function | `_message` | `(message_id)` | — | [src](../../../core/services/nexus_response_gate.py#L94) |
| function | `classify_inbound` | `(record)` | ``task_request`` | ``relevant_finding`` | ``ordinary``. Pure: reads only the message's own fields (plus a | [src](../../../core/services/nexus_response_gate.py#L103) |
| function | `_is_our_reply` | `(message_id)` | — | [src](../../../core/services/nexus_response_gate.py#L127) |
| function | `intake` | `(message_id, *, now=…)` | Called after a message is stored in the inbox. Idempotent: the same message is one gate item. | [src](../../../core/services/nexus_response_gate.py#L134) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/nexus_response_gate.py#L167) |
| function | `_owner_activity` | `()` | Per proven owner app session: when the OWNER last wrote a message himself (default: real chat tables). | [src](../../../core/services/nexus_response_gate.py#L177) |
| function | `resolve_owner_session` | `(*, now=…, window_s=…, activity=…)` | The ONE session where the owner was last active himself, or ``valid=False`` (fail closed). | [src](../../../core/services/nexus_response_gate.py#L209) |
| function | `_default_task_creator` | `(rec)` | — | [src](../../../core/services/nexus_response_gate.py#L236) |
| function | `_default_notifier` | `(rec, notice)` | Orient the owner through his existing inbox (kind ``nexus_owner_notice``): informs, never asks. | [src](../../../core/services/nexus_response_gate.py#L270) |
| function | `_notify_owner` | `(rec, decision, now, notifier)` | — | [src](../../../core/services/nexus_response_gate.py#L284) |
| function | `decide` | `(message_id, decision, *, reason, consequences=…, acting_session=…, priority=…, delegate_to=…, assignment_id=…, now=…, activity=…, task_creator=…, notifier=…, sender=…)` | Jarvis' own decision on a gated request. No approval is requested for any of them. | [src](../../../core/services/nexus_response_gate.py#L296) |
| function | `_compose` | `(outcome, *, summary, evidence, reason, next_step, condition)` | — | [src](../../../core/services/nexus_response_gate.py#L371) |
| function | `_queue_reply` | `(rec, outcome, ts, *, summary=…, evidence=…, reason=…, next_step=…, condition=…)` | — | [src](../../../core/services/nexus_response_gate.py#L382) |
| function | `_send_pending` | `(rec, ts, sender)` | Send the queued reply. Touches ONLY the communication fields — never ``work_status``. | [src](../../../core/services/nexus_response_gate.py#L393) |
| function | `report_outcome` | `(message_id, outcome, *, summary=…, evidence=…, reason=…, next_step=…, condition=…, actor=…, now=…, sender=…)` | Record the WORK outcome and send the matching reply. Idempotent; works for a delegate too (the | [src](../../../core/services/nexus_response_gate.py#L426) |
| function | `_last_transition_reason` | `(task, target_status)` | — | [src](../../../core/services/nexus_response_gate.py#L474) |
| function | `_last_failure_reason` | `(task)` | — | [src](../../../core/services/nexus_response_gate.py#L481) |
| function | `_last_blocked_reason` | `(task)` | — | [src](../../../core/services/nexus_response_gate.py#L485) |
| function | `_compose_accept_notice` | `(proposal)` | — | [src](../../../core/services/nexus_response_gate.py#L489) |
| function | `_compose_outcome_notice` | `(proposal, task)` | — | [src](../../../core/services/nexus_response_gate.py#L505) |
| function | `dispatch_proposal_notifications` | `(*, proposal_id=…, side_task_id=…, now=…, sender=…)` | Deliver pending accept and terminal-outcome system notices for handed-over Nexus proposals. | [src](../../../core/services/nexus_response_gate.py#L529) |
| function | `reconcile` | `(*, now=…, sender=…, notifier=…, activity=…)` | Retry unsent replies and owner notices, confirm reads, promote queued items. Never re-runs work. | [src](../../../core/services/nexus_response_gate.py#L615) |
| function | `_phases` | `(rec)` | — | [src](../../../core/services/nexus_response_gate.py#L660) |
| function | `open_assessments` | `(*, now=…)` | Gate items still in awaiting_assessment: an open, visible commitment (nothing decides them automatically). | [src](../../../core/services/nexus_response_gate.py#L687) |
| function | `mission_control_surface` | `()` | — | [src](../../../core/services/nexus_response_gate.py#L701) |

## `core/services/nexus_review_store.py`
_Authoritative review store for Nexus (table `nexus_reviews` in jarvis.db)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ReviewStoreError` | `` | Invalid input or illegal lifecycle transition. | [src](../../../core/services/nexus_review_store.py#L35) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_review_store.py#L39) |
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/nexus_review_store.py#L43) |
| function | `_row` | `(row)` | — | [src](../../../core/services/nexus_review_store.py#L62) |
| function | `create_review` | `(*, principal_id, requested_by, target_kind, target_ref, base_commit=…)` | — | [src](../../../core/services/nexus_review_store.py#L66) |
| function | `list_reviews` | `(principal_id, status=…, limit=…)` | — | [src](../../../core/services/nexus_review_store.py#L85) |
| function | `get_review` | `(principal_id, review_id)` | — | [src](../../../core/services/nexus_review_store.py#L100) |
| function | `claim_review` | `(principal_id, review_id)` | requested -> claimed. Unknown/foreign -> ReviewStoreError('not found'). | [src](../../../core/services/nexus_review_store.py#L111) |
| function | `decide_review` | `(principal_id, review_id, decision, rationale)` | requested|claimed -> decided (a requested review is claimed implicitly). | [src](../../../core/services/nexus_review_store.py#L127) |

## `core/services/nexus_sender_proof.py`
_Afsender-bevis: en signatur der binder en besked til den principal der skrev den._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_master_key` | `()` | Husets master-secret. Samme vej som recall-ownership bruger. | [src](../../../core/services/nexus_sender_proof.py#L53) |
| function | `_signing_key` | `(principal_id)` | Én nøgle pr. principal, afledt — aldrig delt mellem principaler. | [src](../../../core/services/nexus_sender_proof.py#L63) |
| function | `key_id` | `(principal_id)` | Et offentligt, ikke-hemmeligt id for nøglen, så en post kan siges at | [src](../../../core/services/nexus_sender_proof.py#L69) |
| function | `_canonical` | `(record)` | — | [src](../../../core/services/nexus_sender_proof.py#L75) |
| function | `sign_record` | `(record)` | Tilføj `sender_signature` og `sender_key_id` til en post. Muterer og returnerer den. | [src](../../../core/services/nexus_sender_proof.py#L80) |
| function | `verify_record` | `(record)` | Genberegn signaturen og sig hvad posten faktisk er. | [src](../../../core/services/nexus_sender_proof.py#L98) |

## `core/services/nexus_shared_links.py`
_Private and public share links + owner standing public-share mandate for Nexus Shared Workspaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `reset_rate_limits` | `()` | Clear in-memory public link rate-limit buckets (for isolated tests). | [src](../../../core/services/nexus_shared_links.py#L75) |
| function | `_check_public_rate_limit` | `(key, *, now=…, limit=…)` | — | [src](../../../core/services/nexus_shared_links.py#L81) |
| function | `_links_path` | `(root)` | — | [src](../../../core/services/nexus_shared_links.py#L96) |
| function | `_policy_path` | `(root)` | — | [src](../../../core/services/nexus_shared_links.py#L100) |
| function | `_load_links` | `(root)` | — | [src](../../../core/services/nexus_shared_links.py#L104) |
| function | `_save_links` | `(root, links)` | — | [src](../../../core/services/nexus_shared_links.py#L111) |
| function | `_load_policy` | `(root)` | — | [src](../../../core/services/nexus_shared_links.py#L115) |
| function | `_save_policy` | `(root, policy)` | — | [src](../../../core/services/nexus_shared_links.py#L125) |
| function | `_parse_iso_ts` | `(value)` | — | [src](../../../core/services/nexus_shared_links.py#L129) |
| function | `_require_human_owner` | `(mandate)` | — | [src](../../../core/services/nexus_shared_links.py#L142) |
| function | `get_public_policy` | `(mandate, *, root=…)` | Read the standing public-share mandate policy (owner only). | [src](../../../core/services/nexus_shared_links.py#L153) |
| function | `set_public_policy` | `(mandate, *, enabled=…, principal_id=…, allowed_workspaces=…, allow_live_links=…, max_ttl_seconds=…, expires_at=…, root=…)` | Configure the owner's standing public-share mandate (owner only). | [src](../../../core/services/nexus_shared_links.py#L160) |
| function | `revoke_public_policy` | `(mandate, *, principal_id, root=…)` | Revoke one principal's standing public-share mandate immediately (owner only). | [src](../../../core/services/nexus_shared_links.py#L223) |
| function | `_check_standing_public_mandate` | `(sroot, mandate, principal, workspace_id, *, target_mode, ttl_seconds, now_ts=…)` | Enforce owner's standing public-share mandate for non-human-owner principals. | [src](../../../core/services/nexus_shared_links.py#L248) |
| function | `_public_link_projection` | `(rec)` | Safe metadata projection for list/create responses. NEVER carries raw token or hash. | [src](../../../core/services/nexus_shared_links.py#L310) |
| function | `_resolve_target_file_and_revision` | `(sroot, mandate, principal, workspace_id, *, file_id, path, target_mode, revision)` | — | [src](../../../core/services/nexus_shared_links.py#L334) |
| function | `create_private_link` | `(mandate, *, workspace_id, file_id=…, path=…, allowed_principals=…, allowed_room_id=…, target_mode=…, revision=…, expires_in_seconds=…, now_ts=…, root=…)` | Create a private/closed share link requiring explicit authenticated recipients or room. | [src](../../../core/services/nexus_shared_links.py#L370) |
| function | `create_public_link` | `(mandate, *, workspace_id, file_id=…, path=…, target_mode=…, revision=…, expires_in_seconds=…, now_ts=…, root=…)` | Create an explicit public read-only link (requires share_public capability + standing mandate). | [src](../../../core/services/nexus_shared_links.py#L487) |
| function | `list_links` | `(mandate, *, workspace_id, include_revoked=…, root=…)` | List share links for a shared workspace (metadata only; never raw tokens). | [src](../../../core/services/nexus_shared_links.py#L592) |
| function | `revoke_link` | `(mandate, *, link_id, root=…)` | Revoke a private or public share link immediately. | [src](../../../core/services/nexus_shared_links.py#L618) |
| function | `_fetch_link_payload` | `(sroot, rec, *, public)` | — | [src](../../../core/services/nexus_shared_links.py#L664) |
| function | `resolve_private_link` | `(mandate, *, link_id, now_ts=…, root=…)` | Resolve a closed/private share link with live ongoing authorization checks. | [src](../../../core/services/nexus_shared_links.py#L708) |
| function | `resolve_public_link` | `(token, *, client_ip=…, now_ts=…, rate_limit_max=…, root=…)` | Resolve an unauthenticated public share link by raw token (NEVER logged!). | [src](../../../core/services/nexus_shared_links.py#L794) |

## `core/services/nexus_shared_security.py`
_Security primitives for the Nexus Shared Workspace._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SharedWorkspaceError` | `` | Structured refusal error carrying a stable machine-readable code. | [src](../../../core/services/nexus_shared_security.py#L133) |
| method | `SharedWorkspaceError.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_shared_security.py#L136) |
| function | `now_iso` | `()` | — | [src](../../../core/services/nexus_shared_security.py#L141) |
| function | `sha256_bytes` | `(data)` | — | [src](../../../core/services/nexus_shared_security.py#L145) |
| function | `sha256_file` | `(path)` | — | [src](../../../core/services/nexus_shared_security.py#L149) |
| function | `generate_share_token` | `()` | Generate a cryptographically unpredictable 256-bit URL-safe share token. | [src](../../../core/services/nexus_shared_security.py#L157) |
| function | `hash_share_token` | `(token)` | Hash a raw share token with SHA-256; only the hash is ever persisted. | [src](../../../core/services/nexus_shared_security.py#L162) |
| function | `constant_time_equal` | `(a, b)` | — | [src](../../../core/services/nexus_shared_security.py#L167) |
| function | `validate_workspace_id` | `(raw)` | — | [src](../../../core/services/nexus_shared_security.py#L171) |
| function | `validate_file_id` | `(raw)` | — | [src](../../../core/services/nexus_shared_security.py#L183) |
| function | `validate_link_id` | `(raw)` | — | [src](../../../core/services/nexus_shared_security.py#L192) |
| function | `validate_upload_id` | `(raw)` | — | [src](../../../core/services/nexus_shared_security.py#L201) |
| function | `is_credential_filename` | `(name)` | — | [src](../../../core/services/nexus_shared_security.py#L210) |
| function | `validate_rel_path` | `(raw, *, allow_root=…)` | Validate and normalize a logical POSIX path inside a shared workspace. | [src](../../../core/services/nexus_shared_security.py#L223) |
| function | `ensure_no_symlink_chain` | `(root, target)` | Verify neither ``root`` nor any component between ``root`` and ``target`` is a symlink. | [src](../../../core/services/nexus_shared_security.py#L273) |
| function | `is_binary_bytes` | `(data)` | Heuristic check: NUL byte or invalid UTF-8 indicates binary data. | [src](../../../core/services/nexus_shared_security.py#L301) |
| function | `guess_mime_type` | `(rel_path, data, supplied_mime=…)` | Resolve a normalized MIME type without blindly trusting active web types. | [src](../../../core/services/nexus_shared_security.py#L314) |
| function | `detect_secrets_in_bytes` | `(data, rel_path=…)` | Return a non-empty reason if ``data`` or ``rel_path`` appears to carry secrets/credentials. | [src](../../../core/services/nexus_shared_security.py#L325) |
| function | `is_unsafe_executable` | `(rel_path, mime_type, data=…)` | — | [src](../../../core/services/nexus_shared_security.py#L356) |
| function | `is_active_web_content` | `(rel_path, mime_type, data=…)` | — | [src](../../../core/services/nexus_shared_security.py#L367) |
| function | `check_public_content_safety` | `(rel_path, mime_type, data)` | Refuse secrets, executables, and active web content before public publication. | [src](../../../core/services/nexus_shared_security.py#L379) |
| function | `scan_blob_for_malware` | `(path, *, fail_closed=…)` | Run existing malware scanner contract when available; infected ALWAYS refused. | [src](../../../core/services/nexus_shared_security.py#L399) |
| function | `safe_download_headers` | `(filename, mime_type, *, sha256, revision, file_id, public=…)` | Build safe download MIME type and security headers preventing XSS / active execution. | [src](../../../core/services/nexus_shared_security.py#L419) |
| function | `sanitize_audit_payload` | `(payload)` | Strip any forbidden token/secret keys before emitting to EventBus or audit log. | [src](../../../core/services/nexus_shared_security.py#L460) |
| function | `write_private_atomic` | `(path, data)` | Atomically write bytes with mode 0600 and fsync so crashes never leave half-files. | [src](../../../core/services/nexus_shared_security.py#L478) |
| function | `audit_shared_event` | `(event_type, payload, *, audit_log_path=…)` | Publish a sanitized, token-free audit event to EventBus and optional private JSONL log. | [src](../../../core/services/nexus_shared_security.py#L498) |

## `core/services/nexus_shared_store.py`
_Authoritative persistent storage and versioning engine for Nexus Shared Workspaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `shared_root` | `(override=…)` | Resolve the authoritative shared workspace storage root (never repo or private workspaces). | [src](../../../core/services/nexus_shared_store.py#L104) |
| function | `audit_log_path` | `(root=…)` | — | [src](../../../core/services/nexus_shared_store.py#L121) |
| function | `_audit` | `(event_type, payload, *, root=…)` | — | [src](../../../core/services/nexus_shared_store.py#L125) |
| function | `_file_lock` | `(lock_path)` | Re-entrant cross-process exclusive flock keyed by lock_path. | [src](../../../core/services/nexus_shared_store.py#L130) |
| function | `_index_path` | `(root)` | — | [src](../../../core/services/nexus_shared_store.py#L153) |
| function | `_workspace_dir` | `(root, workspace_id)` | — | [src](../../../core/services/nexus_shared_store.py#L157) |
| function | `_manifest_path` | `(root, workspace_id)` | — | [src](../../../core/services/nexus_shared_store.py#L161) |
| function | `_blob_path` | `(root, sha256)` | — | [src](../../../core/services/nexus_shared_store.py#L165) |
| function | `_upload_dir` | `(root, upload_id)` | — | [src](../../../core/services/nexus_shared_store.py#L171) |
| function | `_load_json` | `(path, default)` | — | [src](../../../core/services/nexus_shared_store.py#L175) |
| function | `_save_json` | `(path, data)` | — | [src](../../../core/services/nexus_shared_store.py#L184) |
| function | `is_owner_mandate` | `(mandate)` | True for owner-level internal mandates (human owner or jarvis with '*'). | [src](../../../core/services/nexus_shared_store.py#L190) |
| function | `is_human_owner` | `(mandate)` | True ONLY for the verified human owner (never external peers, never jarvis). | [src](../../../core/services/nexus_shared_store.py#L201) |
| function | `require_mandate` | `(mandate, capability)` | Verify active mandate, principal identity, and exact capability fail-closed. | [src](../../../core/services/nexus_shared_store.py#L212) |
| function | `_normalize_members_input` | `(mandate, principal, raw_members, *, creator_role=…)` | Parse explicit membership map or list. Wildcards are forbidden. | [src](../../../core/services/nexus_shared_store.py#L227) |
| function | `_member_role` | `(manifest, mandate, principal)` | — | [src](../../../core/services/nexus_shared_store.py#L275) |
| function | `_require_workspace_access` | `(root, workspace_id, mandate, principal, *, require_write=…, require_admin=…)` | Load manifest and enforce explicit workspace membership (anti-probing NOT_FOUND for non-members). | [src](../../../core/services/nexus_shared_store.py#L285) |
| function | `_workspace_unique_bytes` | `(manifest)` | — | [src](../../../core/services/nexus_shared_store.py#L320) |
| function | `_total_archive_blob_bytes` | `(root)` | — | [src](../../../core/services/nexus_shared_store.py#L330) |
| function | `_store_blob` | `(root, data, *, scan=…, fail_closed_scan=…)` | Store immutable bytes in CAS with atomic write (0600, fsync, replace). | [src](../../../core/services/nexus_shared_store.py#L349) |
| function | `read_blob_verified` | `(root, sha256)` | Read a CAS blob and verify its SHA-256 digest before returning. | [src](../../../core/services/nexus_shared_store.py#L385) |
| function | `_check_quotas` | `(root, manifest, new_bytes, new_sha)` | — | [src](../../../core/services/nexus_shared_store.py#L396) |
| function | `format_file_ref` | `(workspace_id, file_id, revision, sha256)` | — | [src](../../../core/services/nexus_shared_store.py#L423) |
| function | `parse_file_ref` | `(ref)` | — | [src](../../../core/services/nexus_shared_store.py#L427) |
| function | `_find_file` | `(manifest, *, file_id=…, path=…)` | — | [src](../../../core/services/nexus_shared_store.py#L439) |
| function | `_file_summary` | `(workspace_id, entry)` | — | [src](../../../core/services/nexus_shared_store.py#L461) |
| function | `create_workspace` | `(mandate, *, workspace_id, members, description=…, room_id=…, quota_bytes=…, root=…)` | Create a persistent shared workspace with explicit membership. | [src](../../../core/services/nexus_shared_store.py#L486) |
| function | `list_workspaces` | `(mandate, *, root=…)` | List shared workspaces the caller is an explicit member of (or all for human owner). | [src](../../../core/services/nexus_shared_store.py#L575) |
| function | `update_members` | `(mandate, *, workspace_id, add=…, remove=…, root=…)` | Add, update, or remove explicit members in a shared workspace (admin/owner only). | [src](../../../core/services/nexus_shared_store.py#L610) |
| function | `list_files` | `(mandate, *, workspace_id, prefix=…, include_deleted=…, limit=…, root=…)` | List files and virtual folder prefixes in a shared workspace. | [src](../../../core/services/nexus_shared_store.py#L660) |
| function | `_commit_bytes_locked` | `(sroot, ws_id, manifest, *, principal, rel_path, data, mime_type, expected_revision, message, origin_ref=…)` | Internal helper executed while holding the workspace flock. | [src](../../../core/services/nexus_shared_store.py#L704) |
| function | `write_file` | `(mandate, *, workspace_id, path, data, mime_type=…, expected_revision=…, message=…, origin_ref=…, root=…)` | Write (create or update) a text or binary file with optimistic concurrency. | [src](../../../core/services/nexus_shared_store.py#L825) |
| function | `read_file` | `(mandate, *, workspace_id, file_id=…, path=…, revision=…, inline_limit=…, root=…)` | Read a file's metadata and bytes/text (current or specific revision). | [src](../../../core/services/nexus_shared_store.py#L866) |
| function | `read_file_bytes` | `(mandate, *, workspace_id, file_id=…, path=…, revision=…, root=…)` | Read raw verified bytes for HTTP binary download (no inline size cap). | [src](../../../core/services/nexus_shared_store.py#L947) |
| function | `move_file` | `(mandate, *, workspace_id, file_id=…, path=…, new_path, expected_revision, message=…, root=…)` | Move or rename a file while preserving its file_id and full revision history. | [src](../../../core/services/nexus_shared_store.py#L978) |
| function | `delete_file` | `(mandate, *, workspace_id, file_id=…, path=…, expected_revision, message=…, root=…)` | Soft-delete a file (recoverable via restore_file; preserves full history). | [src](../../../core/services/nexus_shared_store.py#L1043) |

## `core/services/nexus_shared_transfer.py`
_History/restore, chunked uploads, sandbox input staging, and backup/recovery for Nexus Shared Workspaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_st` | `()` | — | [src](../../../core/services/nexus_shared_transfer.py#L35) |
| function | `file_history` | `(mandate, *, workspace_id, file_id=…, path=…, root=…)` | Return full ordered revision history of a file (including soft-deleted files). | [src](../../../core/services/nexus_shared_transfer.py#L42) |
| function | `lookup_version` | `(mandate, *, workspace_id, file_id=…, path=…, revision=…, sha256=…, include_content=…, root=…)` | Look up a specific file version by revision number or SHA-256 hash. | [src](../../../core/services/nexus_shared_transfer.py#L67) |
| function | `restore_file` | `(mandate, *, workspace_id, file_id=…, path=…, target_revision=…, expected_revision=…, message=…, root=…)` | Restore a prior revision (or undelete) as a NEW revision preserving history & authorship. | [src](../../../core/services/nexus_shared_transfer.py#L112) |
| function | `init_chunked_upload` | `(mandate, *, workspace_id, path, total_size, expected_sha256=…, expected_revision=…, mime_type=…, message=…, root=…)` | Initialize a resumable chunked upload session for binary or large files. | [src](../../../core/services/nexus_shared_transfer.py#L204) |
| function | `append_upload_chunk` | `(mandate, *, upload_id, offset, chunk, root=…)` | Append one verified sequential chunk to an active upload session. | [src](../../../core/services/nexus_shared_transfer.py#L264) |
| function | `commit_chunked_upload` | `(mandate, *, upload_id, root=…)` | Verify completed upload session and atomically commit it as a file revision. | [src](../../../core/services/nexus_shared_transfer.py#L318) |
| function | `resolve_file_ref` | `(mandate, *, ref, root=…)` | Verify and resolve a canonical ``nexus-file://...`` collaboration reference. | [src](../../../core/services/nexus_shared_transfer.py#L370) |
| function | `stage_versioned_input` | `(mandate, *, workspace_id, file_id, revision, target_private_workspace_id, root=…)` | Copy ONE explicit immutable file revision into the caller's OWN isolated workspace. | [src](../../../core/services/nexus_shared_transfer.py#L402) |
| function | `verify_integrity_and_recover` | `(root=…)` | Clean stale ``.tmp`` crash debris and verify SHA-256 of every referenced blob. | [src](../../../core/services/nexus_shared_transfer.py#L461) |
| function | `backup_archive` | `(backup_path, *, root=…)` | Create a verified, atomic 0600 tar.gz snapshot of the shared workspace archive. | [src](../../../core/services/nexus_shared_transfer.py#L509) |
| function | `restore_archive` | `(backup_path, *, target_root)` | Safely restore a backup archive into ``target_root`` and verify all checksums. | [src](../../../core/services/nexus_shared_transfer.py#L560) |

